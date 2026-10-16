"""Select forecast provenance and present supplier-grouped replenishment previews."""

from app.utils.logger_helpers import log_method
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, Optional, Union
from app.services.forecasting.contract import build_forecast_contract
from app.services.replenishment.material_forecast import (
    MaterialForecastReader,
    forecast_requires_review,
)
from app.services.replenishment.recommendation_service import RecommendationService


class ReplenishmentPreviewService:
    def __init__(self, db, restaurant_id, subscription_tier=None, employee_id=None):
        self.db = db
        self.restaurant_id = restaurant_id
        self.subscription_tier = subscription_tier
        self.forecasts = MaterialForecastReader(db, restaurant_id)
        self.recommendations = RecommendationService(db, restaurant_id)

    @log_method("Generate Purchase Order Suggestions")
    async def generate_purchase_order_suggestions(
        self, horizon_days: int = 7, use_cached_forecast: bool = True
    ) -> dict:
        """
        Generate PO suggestions based on forecast data.

        Args:
            horizon_days: Number of days to forecast for ordering
            use_cached_forecast: If True, use cached forecast from last EOD run.
                                If False, run fresh forecast (slower but more accurate).

        Returns:
            dict with 'suggestions' grouped by supplier, 'last_eod_run_date', and 'forecast_source'
        """
        from app.repositories.restaurant.restaurants_repo import RestaurantRepository
        from app.services.replenishment.engine import ReorderForecastEngine
        from app.services.forecasting.pipeline import ForecastingEngine
        from app.core.logging import logger

        restaurant_repo = RestaurantRepository(self.db, self.restaurant_id)
        reorder_engine = ReorderForecastEngine(
            self.db, self.restaurant_id, self.subscription_tier
        )

        restaurant = await restaurant_repo.get_by_id(self.restaurant_id)
        from app.utils.business_date import trading_date

        self.planning_date = trading_date(datetime.now(timezone.utc), restaurant)
        last_eod_run_date = getattr(restaurant, "last_eod_run_date", None)
        resolved_cached_run_date = await self.forecasts.latest_run_date(
            last_eod_run_date
        )

        forecast_review_required = False
        ingredient_forecast: Dict[int, Dict[str, Any]] = {}
        recent_eod_metadata = await self.forecasts.metadata(resolved_cached_run_date)
        forecast_state = build_forecast_contract(
            forecast_source="cached" if use_cached_forecast else "fresh",
            forecast_source_type="eod" if use_cached_forecast else "on_demand",
            forecast_run_date=resolved_cached_run_date if use_cached_forecast else None,
            forecast_generated_at=None,
            forecast_reused=use_cached_forecast,
            forecast_stale=False,
            forecast_status="ready",
            forecast_status_message=(
                "Using the latest finalized EOD forecast for reorder suggestions."
                if use_cached_forecast
                else "Using a fresh on-demand forecast preview for reorder suggestions."
            ),
            **(
                recent_eod_metadata
                if use_cached_forecast
                else {"forecast_confidence_score": None, "forecast_version": None}
            ),
        )

        async def load_recent_eod_forecast() -> (
            tuple[Dict[int, Dict[str, Any]], Optional[Any], Optional[date]]
        ):
            nonlocal forecast_review_required
            effective_run_date = await self.forecasts.latest_run_date(last_eod_run_date)
            if effective_run_date is None:
                return {}, None, None

            ledger = await self.forecasts.ledger(effective_run_date)
            if not ledger or not getattr(ledger, "finalized", False):
                return {}, ledger, effective_run_date
            cached_forecast = await self.forecasts.materials(
                horizon_days=horizon_days,
                ledger_finished_at=getattr(ledger, "finished_at", None),
                forecast_run_date=effective_run_date,
                planning_date=self.planning_date,
            )
            forecast_review_required = forecast_requires_review(
                getattr(ledger, "result_snapshot", None)
            )
            return cached_forecast, ledger, effective_run_date

        if use_cached_forecast:
            cached_forecast, ledger, effective_run_date = (
                await load_recent_eod_forecast()
            )
            ingredient_forecast = cached_forecast
            forecast_state["forecast_generated_at"] = (
                self._serialize_forecast_timestamp(
                    getattr(ledger, "finished_at", None) or effective_run_date
                )
            )
            forecast_state["forecast_stale"] = self._is_forecast_stale(
                preferred_run_date=last_eod_run_date,
                authoritative_run_date=effective_run_date,
            )

            if ingredient_forecast:
                if forecast_state["forecast_stale"]:
                    forecast_state["forecast_status"] = "stale"
                    forecast_state["forecast_status_message"] = (
                        f"Using the most recent finalized EOD forecast from {effective_run_date.isoformat()}. "
                        "A newer EOD cycle still needs to finalize before this forecast becomes current."
                    )
                else:
                    forecast_state["forecast_status"] = "ready"
                    forecast_state["forecast_status_message"] = (
                        "Using the latest finalized EOD forecast for reorder suggestions."
                    )
            else:
                forecast_state["forecast_status"] = "failed"
                forecast_state["forecast_status_message"] = (
                    "The latest finalized EOD forecast did not include reusable ingredient breakdowns."
                    if effective_run_date is not None
                    and ledger
                    and getattr(ledger, "finalized", False)
                    else "No finalized EOD forecast was available to reuse."
                )
        else:
            forecasting_engine = ForecastingEngine(
                self.db, self.restaurant_id, self.subscription_tier
            )
            try:
                async with self.db.begin_nested():
                    ingredient_forecast = (
                        await forecasting_engine.run_forecasting_pipeline(
                            horizon_days=horizon_days,
                            reorder_horizon_days=horizon_days,
                            commit=False,
                            forecast_date=self.planning_date - timedelta(days=1),
                        )
                    )
                forecast_review_required = bool(
                    getattr(forecasting_engine, "latest_material_plan", {}).get(
                        "review_required", False
                    )
                ) or any(
                    (menu.get("forecast_strategy") or {})
                    .get("history_quality", {})
                    .get("review_required", False)
                    for menu in forecasting_engine.latest_menu_item_forecasts.values()
                )
                forecast_state["forecast_generated_at"] = (
                    self._serialize_forecast_timestamp(
                        datetime.now(timezone.utc).replace(tzinfo=None)
                    )
                )
                forecast_state["forecast_reused"] = False
                forecast_state.update(
                    await self.forecasts.metadata(
                        self.planning_date - timedelta(days=1)
                    )
                )
                forecast_state["forecast_status_message"] = (
                    "Using a fresh on-demand forecast preview for reorder suggestions."
                )

                if not ingredient_forecast:
                    cached_forecast, ledger, effective_run_date = (
                        await load_recent_eod_forecast()
                    )
                    if cached_forecast:
                        cached_forecast_stale = self._is_forecast_stale(
                            preferred_run_date=last_eod_run_date,
                            authoritative_run_date=effective_run_date,
                        )
                        ingredient_forecast = cached_forecast
                        forecast_state.update(
                            build_forecast_contract(
                                forecast_source="cached",
                                forecast_source_type="eod",
                                forecast_run_date=effective_run_date,
                                forecast_generated_at=self._serialize_forecast_timestamp(
                                    getattr(ledger, "finished_at", None)
                                    or effective_run_date
                                ),
                                forecast_reused=True,
                                forecast_stale=cached_forecast_stale,
                                forecast_status="degraded",
                                forecast_status_message=(
                                    "Fresh forecast returned no usable output. Using the latest finalized EOD forecast instead."
                                    if not cached_forecast_stale
                                    else (
                                        f"Fresh forecast returned no usable output. Using the most recent finalized EOD forecast from {effective_run_date.isoformat()} until the newer cycle finalizes."
                                    )
                                ),
                                **recent_eod_metadata,
                            )
                        )
                    else:
                        forecast_state["forecast_status"] = "failed"
                        forecast_state["forecast_status_message"] = (
                            "Fresh forecast produced no usable output and no finalized EOD forecast was available."
                        )
            except Exception as exc:
                logger.exception("[PO_SUGGEST] Fresh forecast failed: %s", exc)
                cached_forecast, ledger, effective_run_date = (
                    await load_recent_eod_forecast()
                )
                if cached_forecast:
                    cached_forecast_stale = self._is_forecast_stale(
                        preferred_run_date=last_eod_run_date,
                        authoritative_run_date=effective_run_date,
                    )
                    ingredient_forecast = cached_forecast
                    forecast_state.update(
                        build_forecast_contract(
                            forecast_source="cached",
                            forecast_source_type="eod",
                            forecast_run_date=effective_run_date,
                            forecast_generated_at=self._serialize_forecast_timestamp(
                                getattr(ledger, "finished_at", None)
                                or effective_run_date
                            ),
                            forecast_reused=True,
                            forecast_stale=cached_forecast_stale,
                            forecast_status="degraded",
                            forecast_status_message=(
                                "Fresh forecast failed. Using the latest finalized EOD forecast instead."
                                if not cached_forecast_stale
                                else (
                                    f"Fresh forecast failed. Using the most recent finalized EOD forecast from {effective_run_date.isoformat()} until the newer cycle finalizes."
                                )
                            ),
                            **recent_eod_metadata,
                        )
                    )
                else:
                    forecast_state["forecast_status"] = "failed"
                    forecast_state["forecast_status_message"] = (
                        "Fresh forecast failed and no finalized EOD forecast was available."
                    )

        if forecast_review_required:
            forecast_state.update(
                build_forecast_contract(
                    forecast_source=forecast_state["forecast_source"],
                    forecast_source_type=forecast_state["forecast_source_type"],
                    forecast_run_date=forecast_state.get("forecast_run_date"),
                    forecast_generated_at=forecast_state.get("forecast_generated_at"),
                    forecast_reused=forecast_state["forecast_reused"],
                    forecast_stale=forecast_state["forecast_stale"],
                    forecast_status="degraded",
                    forecast_status_message="Sales history, legacy forecasts or incomplete/excess prep requires review",
                    forecast_confidence_score=forecast_state.get(
                        "forecast_confidence_score"
                    ),
                    forecast_version=forecast_state.get("forecast_version"),
                )
            )
        if not ingredient_forecast:
            return {
                "suggestions": [],
                "all_items": [],
                "last_eod_run_date": (
                    str(resolved_cached_run_date) if resolved_cached_run_date else None
                ),
                "horizon_days": horizon_days,
                **forecast_state,
            }

        all_suggestions = await self.recommendations.assemble(
            ingredient_forecast,
            engine=reorder_engine,
            planning_date=self.planning_date,
            horizon_days=horizon_days,
            review_required=forecast_review_required,
        )
        groups = {}
        for suggestion in all_suggestions:
            supplier_id = suggestion["supplier_id"]
            group = groups.setdefault(
                supplier_id,
                {
                    "supplier_id": supplier_id,
                    "supplier_name": suggestion["supplier_name"],
                    "items": [],
                    "total_cost": 0,
                },
            )
            group["items"].append(suggestion)
            group["total_cost"] += suggestion["line_total"]
        return {
            "suggestions": list(groups.values()),
            "all_items": all_suggestions,
            "last_eod_run_date": (
                str(resolved_cached_run_date) if resolved_cached_run_date else None
            ),
            "horizon_days": horizon_days,
            **forecast_state,
        }

    @staticmethod
    def _serialize_forecast_timestamp(
        value: Optional[Union[datetime, date]],
    ) -> Optional[str]:
        if value is None:
            return None
        if isinstance(value, datetime):
            return value.isoformat()
        return datetime.combine(value, datetime.min.time()).isoformat()

    @staticmethod
    def _is_forecast_stale(
        *,
        preferred_run_date: Optional[date],
        authoritative_run_date: Optional[date],
    ) -> bool:
        return (
            preferred_run_date is not None
            and authoritative_run_date is not None
            and authoritative_run_date < preferred_run_date
        )
