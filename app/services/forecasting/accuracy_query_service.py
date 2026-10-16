"""Read accuracy charts and the existing raw-data diagnostic; no training or scoring writes."""

from app.repositories.sales.sales_repo import SalesRepository
from app.repositories.catalog.menu_items_repo import MenuItemRepository
from app.repositories.forecasting.forecast_accuracy_repo import ForecastAccuracyRepository
from app.repositories.forecasting.forecast_breakdown_repo import ForecastBreakdownRepository
from app.repositories.forecasting.daily_forecast_accuracy_repo import (
    DailyForecastAccuracyRepository,
)
from typing import List
from datetime import date
from collections import defaultdict
from app.utils.logger_helpers import log_method


class ForecastAccuracyQueryService:
    def __init__(self, db, restaurant_id, subscription_tier=None, employee_id=None):
        self.db = db
        self.restaurant_id = restaurant_id
        self.subscription_tier = subscription_tier
        self.employee_id = employee_id
        self.sale_repo = SalesRepository(db, restaurant_id)
        self.menu_repo = MenuItemRepository(db, restaurant_id)
        self.forecast_accuracy_repo = ForecastAccuracyRepository(db, restaurant_id)
        self.forecast_breakdown_repo = ForecastBreakdownRepository(db, restaurant_id)
        self.daily_forecast_accuracy_repo = DailyForecastAccuracyRepository(
            db, restaurant_id
        )

    @log_method("Get Daily Accuracy Chart")
    async def get_daily_accuracy_chart_data(self, start_date: date, end_date: date):
        rows = await self.daily_forecast_accuracy_repo.get_latest_by_date_range(
            start_date, end_date
        )
        menu_items = await self.menu_repo.get_by_ids({r.menu_item_id for r in rows})
        menu_lookup = {m.menu_item_id: m.name for m in menu_items}

        return [
            {
                "date": r.forecast_date,
                "menu_item_id": r.menu_item_id,
                "menu_item_name": menu_lookup.get(r.menu_item_id, "Unknown"),
                "error_percentage": r.error_percentage,
                "forecast_error": r.forecast_error,
            }
            for r in rows
        ]

    @log_method("Get Forecast Accuracy Table")
    async def get_forecast_accuracy_table(
        self, start_date: date, end_date: date
    ) -> List[dict]:
        # Fetch overlapping forecast_accuracy records (summary) TODO Get some other kind of thing here for summaries
        summary_rows = await self.forecast_accuracy_repo.get_overlapping_date_range(
            start_date, end_date
        )

        # Fetch daily_forecast_accuracy records (daily breakdown)
        daily_rows = await self.daily_forecast_accuracy_repo.get_latest_by_date_range(
            start_date, end_date
        )

        # Combine all menu item IDs
        menu_item_ids = {r.menu_item_id for r in summary_rows} | {
            r.menu_item_id for r in daily_rows
        }
        menu_items = await self.menu_repo.get_by_ids(menu_item_ids)
        menu_lookup = {m.menu_item_id: m.name for m in menu_items}

        result = []

        # Summary rows
        for row in summary_rows:
            result.append(
                {
                    "date": None,
                    "forecast_period_start": row.forecast_period_start,
                    "forecast_period_end": row.forecast_period_end,
                    "menu_item_id": row.menu_item_id,
                    "menu_item_name": menu_lookup.get(row.menu_item_id, "Unknown"),
                    "forecasted": row.predicted_quantity,
                    "actual": row.actual_quantity,
                    "forecast_error": row.forecast_error,
                    "error_percentage": row.error_percentage,
                    "source": "summary",
                }
            )

        # Daily rows
        for row in daily_rows:
            result.append(
                {
                    "date": row.forecast_date,
                    "forecast_period_start": None,
                    "forecast_period_end": None,
                    "menu_item_id": row.menu_item_id,
                    "menu_item_name": menu_lookup.get(row.menu_item_id, "Unknown"),
                    "forecasted": row.predicted_quantity,
                    "actual": row.actual_quantity,
                    "forecast_error": row.forecast_error,
                    "error_percentage": row.error_percentage,
                    "source": "daily",
                }
            )

        return result

    async def compute_accuracy_from_raw_data(self, start_date: date, end_date: date):
        forecasts = await self.forecast_breakdown_repo.get_latest_by_date_range(
            start_date, end_date
        )
        sales = await self.sale_repo.get_sales_grouped_by_day(start_date, end_date)

        print(f"Loaded {len(forecasts)} forecasts and {len(sales)} sales")

        menu_ids = {f.menu_item_id for f in forecasts} | {s.menu_item_id for s in sales}
        menu_items = await self.menu_repo.get_by_ids(menu_ids)
        menu_lookup = {m.menu_item_id: m.name for m in menu_items}

        # Group forecast and sales
        forecast_map = defaultdict(int)
        for f in forecasts:
            forecast_map[(f.forecast_date, f.menu_item_id)] += f.forecasted_quantity

        sales_map = defaultdict(int)
        for s in sales:
            date_only = s.sale_date
            sales_map[(date_only, s.menu_item_id)] += s.quantity_sold

        # Combine + compute error
        results = []
        keys = set(forecast_map.keys()) | set(sales_map.keys())

        for day, item_id in keys:
            predicted = forecast_map.get((day, item_id), 0)
            actual = sales_map.get((day, item_id), 0)
            error = abs(predicted - actual)
            error_pct = (error / actual) * 100 if actual != 0 else None

            results.append(
                {
                    "date": day,
                    "menu_item_id": item_id,
                    "menu_item_name": menu_lookup.get(item_id, "Unknown"),
                    "forecasted": predicted,
                    "actual": actual,
                    "error": error,
                    "error_percentage": error_pct,
                }
            )
        return results
