"""Run replenishment once and checkpoint its recommendation result for PO retries."""

from datetime import date, datetime, timedelta
from typing import Any, Dict, Optional
import contextlib
from app.core.logging import logger
from app.services.forecasting.snapshot import restore
from app.services.replenishment.engine import ReorderForecastEngine
from app.services.replenishment.recommendation_service import RecommendationService


class ReorderStage:
    def __init__(
        self,
        db,
        restaurant_id,
        subscription_tier,
        *,
        ledger_repo,
        forecasts,
        suggestions,
    ):
        self.db = db
        self.ledger_repo = ledger_repo
        self.forecasts = forecasts
        self.suggestions = suggestions
        self.forecast_run_ledger_repo = forecasts.forecast_run_ledger_repo
        self.reorder_engine = ReorderForecastEngine(
            db, restaurant_id, subscription_tier
        )
        self.recommendations = RecommendationService(db, restaurant_id)

    async def _bootstrap_reorder_policy_config(
        self,
        run_date: date,
        ledger,
        ingredient_forecast: Dict[int, dict],
    ) -> Dict[str, Any]:
        empty_summary = {
            "updated_count": 0,
            "skipped_count": 0,
            "failed_count": 0,
            "updated_ingredient_ids": [],
            "failed_items": [],
        }
        try:
            async with self.db.begin_nested():
                summary = await self.reorder_engine.policy_bootstrap.bootstrap_missing_policy_config(
                    ingredient_forecast=ingredient_forecast,
                    as_of_date=run_date,
                )
        except Exception as exc:
            logger.warning(
                "[EOD] Policy bootstrap failed unexpectedly date=%s error=%s",
                run_date,
                exc,
                exc_info=True,
            )
            with contextlib.suppress(Exception):
                await self.ledger_repo.append_error(
                    ledger,
                    "policy_bootstrap",
                    f"unexpected bootstrap failure: {exc}",
                )
            return empty_summary

        logger.info(
            "[EOD] Policy bootstrap summary date=%s updated=%s skipped=%s failed=%s",
            run_date,
            summary["updated_count"],
            summary["skipped_count"],
            summary["failed_count"],
        )
        for failed_item in summary["failed_items"]:
            ingredient_id = failed_item.get("ingredient_id")
            reason = failed_item.get("reason") or "unknown bootstrap failure"
            logger.warning(
                "[EOD] Policy bootstrap could not assign ingredient=%s reason=%s",
                ingredient_id,
                reason,
            )
            with contextlib.suppress(Exception):
                await self.ledger_repo.append_error(
                    ledger,
                    "policy_bootstrap",
                    f"ingredient {ingredient_id}: {reason}",
                )
        return summary

    async def generate_suggested_purchase_orders(
        self, ingredient_forecast, run_date: Optional[date] = None
    ) -> list:
        """Assemble recommendations once and checkpoint them for retry-safe EOD."""
        review_required = False
        if run_date is not None:
            forecast_ledger = await self.forecast_run_ledger_repo.get_one_by(
                {"run_date": run_date}
            )
            snapshot = getattr(forecast_ledger, "result_snapshot", None)
            saved = restore(snapshot) if isinstance(snapshot, dict) else {}
            quality = saved.get("history_quality", {})
            plan_review = saved.get("material_plan", {}).get("review_required", False)
            review_required = bool(quality.get("review_required") or plan_review)
        purchase_orders = await self.recommendations.assemble(
            ingredient_forecast,
            engine=self.reorder_engine,
            planning_date=run_date + timedelta(days=1) if run_date else date.today(),
            horizon_days=0,
            require_supplier=True,
            review_required=review_required,
        )
        if run_date is not None:
            await self.suggestions.persist(run_date, purchase_orders)
        return purchase_orders

    async def run(
        self,
        run_date: date,
        ledger,
        ingredient_forecast,
    ) -> int:
        if ledger.reorder_completed:
            logger.debug("[EOD] Skip reorder already complete")
            return 0
        if not ingredient_forecast and ledger.forecast_completed:
            ingredient_forecast = await self.forecasts.recover_materials(
                run_date,
            )
        if not ingredient_forecast:
            logger.info("[EOD] No ingredient forecast; skip reorder stage")
            await self.suggestions.persist(run_date, [])
            await self.ledger_repo.mark_stage_complete(ledger, "reorder_completed", 0)
            return 0
        t0 = datetime.utcnow()
        await self._bootstrap_reorder_policy_config(
            run_date,
            ledger,
            ingredient_forecast,
        )
        await self.reorder_engine.classify_all_ingredients()
        suggestions = await self.generate_suggested_purchase_orders(
            ingredient_forecast,
            run_date=run_date,
        )
        await self.ledger_repo.mark_stage_complete(
            ledger,
            "reorder_completed",
            int((datetime.utcnow() - t0).total_seconds() * 1000),
        )
        return len(suggestions or [])
