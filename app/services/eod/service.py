"""EOD coordinator: serialize planning, run stages and commit durable checkpoints."""

import contextlib
from datetime import date

from app.core.logging import logger
from app.repositories.eod_run_ledger_repo import EODRunLedgerRepository
from app.services.eod.forecast_stage import ForecastStage
from app.services.eod.purchase_order_stage import PurchaseOrderStage
from app.services.eod.reorder_stage import ReorderStage
from app.services.eod.sales_stage import SalesDeductionStage
from app.services.eod.suggestions import SuggestionStore
from app.services.inventory.expiry_service import InventoryExpiryService
from app.services.utils.subscription_tiers import normalize_subscription_tier
from app.utils.job_lock import serialized_job
from app.utils.logger_helpers import log_method


class EODService:
    def __init__(self, db, restaurant_id, subscription_tier=None, employee_id=None):
        self.db = db
        self.restaurant_id = restaurant_id
        self.subscription_tier = subscription_tier
        self.ledger_repo = EODRunLedgerRepository(db, restaurant_id)
        self.sales = SalesDeductionStage(
            db,
            restaurant_id,
            subscription_tier,
            employee_id,
            ledger_repo=self.ledger_repo,
        )
        self.expiry = InventoryExpiryService(db, restaurant_id)
        self.forecasts = ForecastStage(
            db, restaurant_id, subscription_tier, ledger_repo=self.ledger_repo
        )
        suggestions = SuggestionStore(db, restaurant_id)
        self.reorder = ReorderStage(
            db,
            restaurant_id,
            subscription_tier,
            ledger_repo=self.ledger_repo,
            forecasts=self.forecasts,
            suggestions=suggestions,
        )
        self.orders = PurchaseOrderStage(
            db,
            restaurant_id,
            subscription_tier,
            employee_id,
            ledger_repo=self.ledger_repo,
            suggestions=suggestions,
        )

    @log_method("Finalize End Of Day Summary")
    @serialized_job("eod")
    async def finalize_end_of_day_summary(
        self,
        date: date,
        commit: bool = True,
        force: bool = False,
        trigger_source: str = "system",
        forecast_horizon_days: int = 30,
        reorder_horizon_days: int = 30,
    ) -> dict[str, int]:
        # Invalid launch inputs must not alter a previously successful run.
        if force and (trigger_source or "system").lower() != "manual":
            raise ValueError("Force reruns are only allowed for manual EOD triggers.")
        tier = normalize_subscription_tier(self.subscription_tier)
        if tier not in {"basic", "full"}:
            raise ValueError(f"Unknown subscription tier: {self.subscription_tier}")

        if not commit:
            # Leave caller work intact and roll back this attempt if any stage fails.
            async with self.db.begin_nested():
                return await self._run(
                    date,
                    tier,
                    force,
                    False,
                    forecast_horizon_days,
                    reorder_horizon_days,
                )
        return await self._run(
            date, tier, force, True, forecast_horizon_days, reorder_horizon_days
        )

    async def _checkpoint(self, commit: bool) -> None:
        if commit:
            await self.db.commit()

    async def _run(
        self, run_date, tier, force, commit, forecast_horizon_days, reorder_horizon_days
    ) -> dict[str, int]:
        stage = "start"
        try:
            ledger = await self.ledger_repo.get_or_create(run_date=run_date)
            if ledger.finalized and not force:
                return {
                    "usage_summary_count": 0,
                    "forecasted_ingredients": 0,
                    "purchase_orders_created": 0,
                }
            if force:
                await self.ledger_repo.reset(ledger)
            # Retain warnings attached to completed work, while retrying blocking failures.
            ledger.errors = [
                error
                for error in (ledger.errors or [])
                if error.get("stage") in {"policy_bootstrap", "forecast_accuracy"}
            ]
            await self.ledger_repo.mark_running(ledger)
            await self._checkpoint(commit)
            usage_count = forecast_count = po_count = 0

            if tier == "basic":
                stage = "forecast_completed"
                forecast = await self.forecasts.run_basic(run_date, ledger)
                forecast_count = len(forecast or {})
                await self._checkpoint(commit)
            else:
                stage = "sales_deducted"
                usage_count = await self.sales.run(run_date, ledger)
                # Per-item successes and discrepancy repairs survive a shortfall retry.
                await self._checkpoint(commit)
                if not ledger.sales_deducted:
                    raise ValueError(
                        "Sales deduction is incomplete; resolve inventory shortfalls and retry"
                    )

                stage = "spoilage"
                await self.expiry.write_off_expired_lots(run_date)
                await self._checkpoint(commit)

                stage = "forecast_completed"
                materials = await self.forecasts.run(
                    run_date, ledger, forecast_horizon_days, reorder_horizon_days
                )
                forecast_count = len(materials or {})
                self.reorder.reorder_engine.stats_service.observations = (
                    self.forecasts.forecasting_engine.observations
                )
                await self._checkpoint(commit)

                stage = "reorder_completed"
                await self.reorder.run(run_date, ledger, materials)
                await self._checkpoint(commit)

                stage = "po_written"
                po_count = await self.orders.run(ledger, run_date)
                await self._checkpoint(commit)

            stage = "finalized"
            await self.ledger_repo.finalize(ledger)
            await self._checkpoint(commit)
            return {
                "usage_summary_count": usage_count,
                "forecasted_ingredients": forecast_count,
                "purchase_orders_created": po_count,
            }
        except Exception as exc:
            logger.exception("[EOD] Failed date=%s stage=%s", run_date, stage)
            if commit:
                await self.db.rollback()
                # Reload after rollback; never reuse expired ORM attributes from a failed stage.
                with contextlib.suppress(Exception):
                    failed = await self.ledger_repo.get_or_create(run_date=run_date)
                    # A lost commit acknowledgement can leave an already finalized
                    # run durable. Preserve that outcome instead of downgrading it.
                    if not failed.finalized:
                        failed.running = False
                        await self.ledger_repo.append_error(failed, stage, str(exc))
                        await self.db.commit()
            raise
