"""Read persisted forecasts and authoritative run state without predictor setup."""

from app.repositories.catalog.menu_items_repo import MenuItemRepository
from app.repositories.forecasting.forecasts_repo import ForecastRepository
from app.repositories.forecasting.forecast_breakdown_repo import ForecastBreakdownRepository
from app.repositories.restaurant.restaurants_repo import RestaurantRepository
from app.repositories.forecasting.forecast_run_ledger_repo import ForecastRunLedgerRepository
from typing import Dict, Optional, Literal, Any
from datetime import datetime, date
from decimal import Decimal
from collections import defaultdict
from app.utils.logger_helpers import log_method
from app.services.forecasting.contract import build_forecast_contract


class ForecastQueryService:
    def __init__(self, db, restaurant_id, subscription_tier=None, employee_id=None):
        self.db = db
        self.restaurant_id = restaurant_id
        self.subscription_tier = subscription_tier
        self.employee_id = employee_id
        self.menu_repo = MenuItemRepository(db, restaurant_id)
        self.forecast_repo = ForecastRepository(db, restaurant_id)
        self.forecast_breakdown_repo = ForecastBreakdownRepository(db, restaurant_id)
        self.restaurant_repo = RestaurantRepository(db, restaurant_id)
        self.forecast_run_ledger_repo = ForecastRunLedgerRepository(db, restaurant_id)

    @staticmethod
    def _build_forecast_state(
        *,
        forecast_run_date: Optional[date],
        forecast_generated_at: Optional[datetime],
        forecast_stale: bool,
        forecast_status: Literal["ready", "stale", "degraded", "failed"],
        forecast_status_message: Optional[str],
        forecast_confidence_score: Optional[float] = None,
        forecast_version: Optional[int] = None,
    ) -> Dict[str, Any]:
        return build_forecast_contract(
            forecast_source="cached",
            forecast_source_type="eod",
            forecast_run_date=forecast_run_date,
            forecast_generated_at=forecast_generated_at,
            forecast_reused=True,
            forecast_stale=forecast_stale,
            forecast_status=forecast_status,
            forecast_status_message=forecast_status_message,
            forecast_confidence_score=forecast_confidence_score,
            forecast_version=forecast_version,
        )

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

    async def _resolve_authoritative_forecast_run_date(
        self,
        preferred_run_date: Optional[date],
    ) -> Optional[date]:
        if preferred_run_date is not None:
            ledger = await self.forecast_run_ledger_repo.get_one_by(
                {"run_date": preferred_run_date}
            )
            if ledger and getattr(ledger, "finalized", False):
                return preferred_run_date

        latest_finalized = await self.forecast_run_ledger_repo.get_latest_finalized()
        if latest_finalized and getattr(latest_finalized, "finalized", False):
            return getattr(latest_finalized, "run_date", None)

        return preferred_run_date

    async def _get_forecast_batch_metadata(
        self, run_date: Optional[date]
    ) -> Dict[str, Optional[float | int]]:
        if run_date is None:
            return {
                "forecast_confidence_score": None,
                "forecast_version": None,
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

    @log_method("Get Forecast State")
    async def get_forecast_state(self) -> Dict[str, Any]:
        restaurant = await self.restaurant_repo.get_by_id(self.restaurant_id)
        preferred_run_date = getattr(restaurant, "last_eod_run_date", None)
        authoritative_run_date = await self._resolve_authoritative_forecast_run_date(
            preferred_run_date
        )
        metadata = await self._get_forecast_batch_metadata(authoritative_run_date)

        if authoritative_run_date is None:
            return self._build_forecast_state(
                forecast_run_date=None,
                forecast_generated_at=None,
                forecast_stale=False,
                forecast_status="failed",
                forecast_status_message="No finalized EOD forecast is available yet.",
                **metadata,
            )

        ledger = await self.forecast_run_ledger_repo.get_one_by(
            {"run_date": authoritative_run_date}
        )
        forecast_stale = self._is_forecast_stale(
            preferred_run_date=preferred_run_date,
            authoritative_run_date=authoritative_run_date,
        )
        generated_at = getattr(ledger, "finished_at", None) if ledger else None

        if not ledger or not getattr(ledger, "finalized", False):
            return self._build_forecast_state(
                forecast_run_date=authoritative_run_date,
                forecast_generated_at=generated_at,
                forecast_stale=forecast_stale,
                forecast_status="failed",
                forecast_status_message="The latest EOD forecast did not finalize successfully.",
                **metadata,
            )

        errors = getattr(ledger, "errors", None) or []
        if errors:
            return self._build_forecast_state(
                forecast_run_date=authoritative_run_date,
                forecast_generated_at=generated_at,
                forecast_stale=forecast_stale,
                forecast_status="degraded",
                forecast_status_message="The latest finalized EOD forecast completed with warnings.",
                **metadata,
            )

        if forecast_stale:
            return self._build_forecast_state(
                forecast_run_date=authoritative_run_date,
                forecast_generated_at=generated_at,
                forecast_stale=True,
                forecast_status="stale",
                forecast_status_message=(
                    f"Using the most recent finalized EOD forecast from {authoritative_run_date.isoformat()}. "
                    "A newer EOD cycle still needs to finalize before this becomes current."
                ),
                **metadata,
            )

        return self._build_forecast_state(
            forecast_run_date=authoritative_run_date,
            forecast_generated_at=generated_at,
            forecast_stale=False,
            forecast_status="ready",
            forecast_status_message="Using the latest finalized EOD forecast.",
            **metadata,
        )

    @log_method("Get Upcoming Forecast Table(Basic)")
    async def get_upcoming_forecast_table_basic(self, start_date: date, end_date: date):
        forecast_rows = await self.forecast_breakdown_repo.get_latest_by_date_range(
            start_date, end_date
        )

        # Step 1: Get unique menu item IDs
        menu_item_ids = list({row.menu_item_id for row in forecast_rows})

        # Step 2: Batch fetch menu items
        menu_items = await self.menu_repo.get_by_ids(menu_item_ids)

        # Step 3: Build lookup
        menu_lookup = {
            item.menu_item_id: item
            for item in menu_items
            if getattr(item, "is_active", True)
        }

        # Step 4: Aggregate results
        agg = defaultdict(lambda: {"forecasted_quantity": 0})
        for row in forecast_rows:
            item = menu_lookup.get(row.menu_item_id)
            if item:
                key = (row.forecast_date, row.menu_item_id)
                agg[key]["date"] = row.forecast_date
                agg[key]["menu_item_id"] = row.menu_item_id
                agg[key]["menu_item_name"] = item.name
                agg[key]["forecasted_quantity"] += row.forecasted_quantity

        return list(agg.values())

    @log_method("Get Upcoming Forecast Totals(Basic)")
    async def get_upcoming_forecast_totals_basic(
        self, start_date: date, end_date: date, mode: str = "per_day"
    ):
        forecast_rows = await self.forecast_breakdown_repo.get_latest_by_date_range(
            start_date, end_date
        )

        # Cache menu item prices
        item_prices = {}
        results = defaultdict(
            lambda: {"forecasted_quantity": 0, "forecasted_revenue": Decimal("0.00")}
        )

        for row in forecast_rows:
            if row.menu_item_id not in item_prices:
                item = await self.menu_repo.get_by_id(row.menu_item_id)
                item_prices[row.menu_item_id] = (
                    Decimal(str(item.price)) if item else Decimal("0.00")
                )

            price = item_prices[row.menu_item_id]
            results[row.forecast_date]["forecasted_quantity"] += row.forecasted_quantity
            results[row.forecast_date]["forecasted_revenue"] += (
                row.forecasted_quantity * price
            )

        if mode == "total":
            total_quantity = sum(r["forecasted_quantity"] for r in results.values())
            total_revenue = sum(r["forecasted_revenue"] for r in results.values())
            return {
                "forecasted_quantity": total_quantity,
                "forecasted_revenue": float(round(total_revenue, 2)),
            }

        return [
            {
                "date": forecast_date,
                "forecasted_quantity": data["forecasted_quantity"],
                "forecasted_revenue": float(round(data["forecasted_revenue"], 2)),
            }
            for forecast_date, data in sorted(results.items())
        ]

    @log_method("Get Top Forecasted Items(Basic)")
    async def get_top_forecasted_items_basic(
        self, start_date: date, end_date: date, limit: int = 5
    ):
        forecast_rows = await self.forecast_breakdown_repo.get_latest_by_date_range(
            start_date, end_date
        )

        totals = defaultdict(int)
        for row in forecast_rows:
            totals[row.menu_item_id] += row.forecasted_quantity

        sorted_items = sorted(totals.items(), key=lambda x: x[1], reverse=True)
        results = []

        for menu_item_id, quantity in sorted_items:
            if len(results) >= limit:
                break
            item = await self.menu_repo.get_by_id(menu_item_id)
            if item and getattr(item, "is_active", True):
                results.append(
                    {
                        "menu_item_id": menu_item_id,
                        "name": item.name,
                        "forecasted_quantity": quantity,
                    }
                )

        return results
