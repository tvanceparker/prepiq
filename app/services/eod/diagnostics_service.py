"""Read-only EOD persistence diagnostics formerly exposed by admin."""

from datetime import date
from typing import Any, Dict
from app.repositories.forecasting.forecast_accuracy_repo import ForecastAccuracyRepository
from app.repositories.forecasting.forecast_breakdown_repo import ForecastBreakdownRepository
from app.repositories.forecasting.forecasts_repo import ForecastRepository
from app.repositories.forecasting.daily_forecast_accuracy_repo import (
    DailyForecastAccuracyRepository,
)
from app.repositories.sales.sales_repo import SalesRepository
from app.utils.logger_helpers import log_method


class EODDiagnosticsService:
    def __init__(self, db, restaurant_id, subscription_tier=None, employee_id=None):
        self.forecast_accuracy_repo = ForecastAccuracyRepository(db, restaurant_id)
        self.forecast_repo = ForecastRepository(db, restaurant_id)
        self.forecast_breakdown_repo = ForecastBreakdownRepository(db, restaurant_id)
        self.daily_forecast_accuracy_repo = DailyForecastAccuracyRepository(
            db, restaurant_id
        )
        self.sales_repo = SalesRepository(db, restaurant_id)

    @log_method("Check Database writes")
    async def check_end_of_day_writes(self, check_date: date) -> Dict[str, Any]:
        """
        Check if end-of-day forecasts were correctly written to all relevant tables for check_date,
        including sales data presence.
        Returns a dict with status and details.
        """

        results = {}

        # 1. Check forecasts covering the check_date (forecast_period_start <= check_date <= forecast_period_end)
        forecasts = await self.forecast_repo.get_forecasts_covering_date(check_date)
        results["forecasts"] = {"count": len(forecasts), "exists": len(forecasts) > 0}

        # 2. Check forecast_accuracy overlapping date range (including check_date)
        accuracy_records = await self.forecast_accuracy_repo.get_overlapping_date_range(
            check_date, check_date
        )
        results["forecast_accuracy"] = {
            "count": len(accuracy_records),
            "exists": len(accuracy_records) > 0,
        }

        # 3. Check daily_forecast_accuracy for check_date
        daily_accuracy_records = await self.daily_forecast_accuracy_repo.get_by_date(
            check_date
        )
        results["daily_forecast_accuracy"] = {
            "count": len(daily_accuracy_records),
            "exists": len(daily_accuracy_records) > 0,
        }

        # 4. Check forecast_breakdown for check_date
        forecast_breakdowns = await self.forecast_breakdown_repo.get_forecasts_for_date(
            check_date
        )
        results["forecast_breakdown"] = {
            "count": len(forecast_breakdowns),
            "exists": len(forecast_breakdowns) > 0,
        }

        # 5. Check sales data presence for check_date
        sales_exist = await self.sales_repo.sales_exist_for_dates([check_date])
        results["sales_data"] = {
            "count": 1 if sales_exist else 0,
            "exists": sales_exist,
        }

        # Determine overall health including sales data
        all_good = all(entry["exists"] for entry in results.values())
        results["overall_status"] = "OK" if all_good else "MISSING_DATA"

        return results
