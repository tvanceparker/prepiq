"""Read finalized, frozen material forecasts without rerunning catalog expansion."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Dict, Optional
from app.services.forecasting.snapshot import restore
from app.repositories.catalog.ingredients_repo import IngredientRepository
from app.repositories.forecasting.ingredient_forecast_breakdown_repo import (
    IngredientForecastBreakdownRepository,
)
from app.repositories.forecasting.forecast_run_ledger_repo import ForecastRunLedgerRepository
from app.repositories.forecasting.forecasts_repo import ForecastRepository


class MaterialForecastReader:
    def __init__(self, db, restaurant_id, subscription_tier=None, employee_id=None):
        self.db = db
        self.restaurant_id = restaurant_id
        self.ingredient_repo = IngredientRepository(db, restaurant_id)
        self.ingredient_forecast_breakdown_repo = IngredientForecastBreakdownRepository(
            db, restaurant_id
        )
        self.forecast_run_ledger_repo = ForecastRunLedgerRepository(db, restaurant_id)
        self.forecast_repo = ForecastRepository(db, restaurant_id)

    async def metadata(
        self, run_date: Optional[date]
    ) -> Dict[str, Optional[float | int]]:
        if run_date is None:
            return {
                "forecast_confidence_score": None,
                "forecast_version": None,
            }

        ledger = await self.forecast_run_ledger_repo.get_one_by({"run_date": run_date})
        snapshot = getattr(ledger, "result_snapshot", None)
        if isinstance(snapshot, dict) and snapshot.get("version") == 1:
            stored = restore(snapshot)

            menus = stored.get("menus", {})
            scores = [
                float(menu["confidence_score"])
                for menu in menus.values()
                if menu.get("confidence_score") is not None
            ]
            versions = [menu.get("forecast_version", 1) for menu in menus.values()]
            return {
                "forecast_confidence_score": (
                    sum(scores) / len(scores) if scores else None
                ),
                "forecast_version": max(versions) if versions else None,
            }
        start_dt = datetime.combine(run_date, datetime.min.time())
        end_dt = datetime.combine(run_date, datetime.max.time())
        forecasts = await self.forecast_repo.get_forecasts_created_between(
            start_dt, end_dt
        )
        if not forecasts:
            return {
                "forecast_confidence_score": None,
                "forecast_version": None,
            }

        confidence_scores = [
            float(forecast.confidence_score)
            for forecast in forecasts
            if getattr(forecast, "confidence_score", None) is not None
        ]
        version_candidates = [
            int(forecast.forecast_version)
            for forecast in forecasts
            if getattr(forecast, "forecast_version", None) is not None
        ]

        return {
            "forecast_confidence_score": (
                round(sum(confidence_scores) / len(confidence_scores), 2)
                if confidence_scores
                else None
            ),
            "forecast_version": max(version_candidates) if version_candidates else None,
        }

    async def ledger(self, run_date: Optional[date]):
        if run_date is None:
            return None
        return await self.forecast_run_ledger_repo.get_one_by({"run_date": run_date})

    async def latest_run_date(
        self, preferred_run_date: Optional[date]
    ) -> Optional[date]:
        if preferred_run_date is not None:
            ledger = await self.ledger(preferred_run_date)
            if ledger and getattr(ledger, "finalized", False):
                return preferred_run_date

        latest_finalized = await self.forecast_run_ledger_repo.get_latest_finalized()
        if latest_finalized and getattr(latest_finalized, "finalized", False):
            return getattr(latest_finalized, "run_date", None)

        return preferred_run_date

    async def materials(
        self,
        *,
        horizon_days: int,
        ledger_finished_at: Optional[datetime],
        forecast_run_date: Optional[date],
        planning_date: Optional[date] = None,
    ) -> Dict[int, Dict[str, Any]]:
        ledger = await self.forecast_run_ledger_repo.get_one_by(
            {"run_date": forecast_run_date}
        )
        snapshot = getattr(ledger, "result_snapshot", None)
        if isinstance(snapshot, dict) and snapshot.get("version") == 1:
            stored = restore(snapshot)

            decoded = stored["aggregated"]
            today = planning_date or date.today()
            cutoff = today + timedelta(days=horizon_days)
            return {
                item_id: {
                    **payload,
                    "daily_breakdown": [
                        (day, qty)
                        for day, qty in payload["daily_breakdown"]
                        if today <= day < cutoff
                    ],
                }
                for item_id, payload in decoded.items()
            }

        today = planning_date or date.today()
        end_date = today + timedelta(days=horizon_days)
        breakdowns = await self.ingredient_forecast_breakdown_repo.get_latest_by_date_range_before(
            today,
            end_date,
            created_at_cutoff=ledger_finished_at,
            forecast_run_date=forecast_run_date,
        )

        if not breakdowns:
            return {}

        ingredient_forecast: Dict[int, Dict[str, Any]] = {}
        for breakdown in breakdowns:
            ingredient_id = breakdown.ingredient_id
            if ingredient_id in ingredient_forecast:
                unit = ingredient_forecast[ingredient_id]["unit"]
            else:
                ingredient = await self.ingredient_repo.get_by_id(ingredient_id)
                unit = ingredient.unit if ingredient else "unit"
            ingredient_forecast.setdefault(
                ingredient_id,
                {
                    "daily_breakdown": [],
                    "unit": unit,
                    "forecast_run_date": forecast_run_date,
                },
            )
            ingredient_forecast[ingredient_id]["daily_breakdown"].append(
                (breakdown.forecast_date, Decimal(str(breakdown.quantity or 0)))
            )

        for forecast in ingredient_forecast.values():
            forecast["daily_breakdown"].sort(key=lambda item: item[0])

        return ingredient_forecast

    async def get_last_eod_date(self) -> dict:
        from app.repositories.restaurant.restaurants_repo import RestaurantRepository

        restaurant = await RestaurantRepository(self.db, self.restaurant_id).get_by_id(
            self.restaurant_id
        )
        last_eod = await self.latest_run_date(
            getattr(restaurant, "last_eod_run_date", None)
        )
        return {"last_eod_run_date": str(last_eod) if last_eod else None}


def forecast_requires_review(snapshot) -> bool:
    """Legacy forecasts cannot prove frozen quantities or complete sales history."""
    if not isinstance(snapshot, dict) or snapshot.get("version") != 1:
        return True
    stored = restore(snapshot)
    return bool(
        stored.get("history_quality", {}).get("review_required")
        or stored.get("material_plan", {}).get("review_required")
    )
