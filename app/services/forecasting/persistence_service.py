"""Versioned forecast persistence; flushes within the caller's transaction."""

from decimal import Decimal
from typing import Any, Dict, List, Optional
from app.repositories.forecasting.forecasts_repo import ForecastRepository
from app.repositories.forecasting.forecast_breakdown_repo import ForecastBreakdownRepository
from app.services.forecasting.serialization import serialize_forecast_strategy_metadata
from app.utils.logger_helpers import log_method


class ForecastPersistenceService:
    def __init__(self, db, restaurant_id, subscription_tier=None, employee_id=None):
        self.restaurant_id = restaurant_id
        self.forecast_repo = ForecastRepository(db, restaurant_id)
        self.forecast_breakdown_repo = ForecastBreakdownRepository(db, restaurant_id)

    @log_method("Write Forecast Results (Advanced)")
    async def write_forecast_results(
        self,
        menu_item_id: int,
        forecast_data: List[Dict[str, Any]],
        confidence_score: Optional[float],
        strategy_metadata: Optional[Dict[str, Any]] = None,
    ) -> Optional[Dict[str, int]]:
        if not forecast_data:
            return

        period_start = forecast_data[0]["forecast_date"]
        period_end = forecast_data[-1]["forecast_date"]

        daily_quantities = [
            Decimal(str(entry["predicted_quantity"])) for entry in forecast_data
        ]
        total_adjusted_quantity = int(round(sum(daily_quantities)))

        resolved_confidence = confidence_score
        resolved_strategy = (
            strategy_metadata if isinstance(strategy_metadata, dict) else {}
        )

        forecast_payload = {
            "menu_item_id": menu_item_id,
            "restaurant_id": self.restaurant_id,
            "forecast_period_start": period_start,
            "forecast_period_end": period_end,
            "confidence_score": resolved_confidence,
            "adjusted_quantity": total_adjusted_quantity,
            "used_in_order_generation": 0,
            "forecast_version": 1,
            "model_type_used": resolved_strategy.get("model_type_used"),
            "model_source": resolved_strategy.get("model_source"),
            "model_metadata": serialize_forecast_strategy_metadata(
                resolved_strategy,
                resolved_confidence,
            ),
        }

        existing = await self.forecast_repo.get_by_period_and_menu_item(
            menu_item_id, period_start, period_end
        )
        if existing:
            next_version = await self.forecast_repo.get_next_forecast_version(
                menu_item_id
            )
            forecast_payload["forecast_version"] = next_version

        forecast = await self.forecast_repo.create(forecast_payload)
        forecast_id = forecast.forecast_id

        for entry, daily_quantity in zip(forecast_data, daily_quantities):
            breakdown_payload = {
                "forecast_id": forecast_id,
                "restaurant_id": self.restaurant_id,
                "menu_item_id": menu_item_id,
                "forecast_date": entry["forecast_date"],
                "forecasted_quantity": daily_quantity,
            }
            await self.forecast_breakdown_repo.create(breakdown_payload)
        return {
            "forecast_id": forecast_id,
            "forecast_version": forecast_payload["forecast_version"],
        }
