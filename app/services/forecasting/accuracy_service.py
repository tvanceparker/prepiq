"""Score only issued forecasts with explicitly observable business outcomes.

The caller owns commit and serializes background evaluation through the existing
planning lock. This service does not initialize predictors or create forecasts.
"""

from collections import defaultdict
from datetime import date, timedelta
from statistics import mean
from typing import Any, Dict, List, Optional

import pandas as pd

from app.core.logging import logger
from app.repositories.forecasting.forecast_accuracy_repo import (
    ForecastAccuracyRepository,
)
from app.repositories.forecasting.daily_forecast_accuracy_repo import (
    DailyForecastAccuracyRepository,
)
from app.repositories.forecasting.forecasts_repo import ForecastRepository
from app.repositories.forecasting.forecast_breakdown_repo import (
    ForecastBreakdownRepository,
)
from app.repositories.sales.sales_repo import SalesRepository
from app.services.sales.observations import DemandObservations
from app.services.forecasting.metrics import mape
from app.utils.business_date import sales_day
from app.utils.logger_helpers import log_method


class ForecastAccuracyService:
    def __init__(self, db, restaurant_id, subscription_tier=None, employee_id=None):
        self.db = db
        self.restaurant_id = restaurant_id
        self.sales_repo = SalesRepository(db, restaurant_id)
        self.forecast_repo = ForecastRepository(db, restaurant_id)
        self.forecast_breakdown_repo = ForecastBreakdownRepository(db, restaurant_id)
        self.forecast_accuracy_repo = ForecastAccuracyRepository(db, restaurant_id)
        self.daily_forecast_accuracy_repo = DailyForecastAccuracyRepository(
            db, restaurant_id
        )

    @log_method("Evaluating and Recording Daily Forecast Accuracy (Advanced)")
    async def evaluate_and_record_daily_forecast_accuracy(
        self, evaluation_date: date
    ) -> None:
        forecast_breakdowns = await self.forecast_breakdown_repo.get_forecasts_for_date(
            evaluation_date
        )
        if not forecast_breakdowns:
            logger.debug(
                "[ACCURACY] No forecast breakdowns found for %s", evaluation_date
            )
            return

        observations = await DemandObservations.load(self.db, self.restaurant_id)
        if observations.status(evaluation_date) not in {"complete", "closed"}:
            logger.info(
                "[ACCURACY] Skipping unverified business date %s", evaluation_date
            )
            return
        sales_for_day = await self.sales_repo.get_by_date(evaluation_date)
        actual_by_item: Dict[int, int] = defaultdict(int)
        for sale in sales_for_day:
            actual_by_item[sale.menu_item_id] += sale.quantity_sold

        for breakdown in forecast_breakdowns:
            issued = await self.forecast_repo.get_by_id(breakdown.forecast_id)
            if (
                not issued
                or not issued.created_at
                or issued.created_at.date() >= evaluation_date
            ):
                continue
            predicted_quantity = breakdown.forecasted_quantity
            actual_quantity = actual_by_item.get(breakdown.menu_item_id, 0)

            forecast_error = predicted_quantity - actual_quantity
            error_percentage = mape(predicted_quantity, actual_quantity)

            exists = await self.daily_forecast_accuracy_repo.exists_for_breakdown(
                breakdown.breakdown_id
            )
            if exists:
                continue

            accuracy_data = {
                "breakdown_id": breakdown.breakdown_id,
                "restaurant_id": breakdown.restaurant_id,
                "menu_item_id": breakdown.menu_item_id,
                "forecast_date": breakdown.forecast_date,
                "predicted_quantity": predicted_quantity,
                "actual_quantity": int(actual_quantity),
                "forecast_error": forecast_error,
                "error_percentage": round(float(error_percentage), 2),
            }

            logger.info("[ACCURACY] Daily Accuracy: %s", accuracy_data)
            await self.daily_forecast_accuracy_repo.create(accuracy_data)

    @log_method("Evaluating Forecast Accuracy (Advanced)")
    async def evaluate_and_record_accuracy(self, forecast_date: date) -> None:
        check_until = forecast_date - timedelta(days=1)
        past_forecasts = await self.forecast_repo.get_forecasts_ending_before(
            check_until
        )
        if not past_forecasts:
            logger.debug(
                "[ACCURACY] No forecasts ending before %s to evaluate.", check_until
            )
            return

        logger.info(
            "[ACCURACY] Evaluating %s forecasts ending before %s...",
            len(past_forecasts),
            check_until,
        )

        observations = await DemandObservations.load(self.db, self.restaurant_id)
        for forecast in past_forecasts:
            forecast_id = forecast.forecast_id
            existing_accuracy = await self.forecast_accuracy_repo.get_by_forecast_id(
                forecast_id
            )
            if existing_accuracy:
                continue

            breakdowns = await self.forecast_breakdown_repo.get_by_forecast(forecast_id)
            if not breakdowns:
                continue

            forecast_dates = [b.forecast_date for b in breakdowns]
            start_date = min(forecast_dates)
            end_date = max(forecast_dates)
            sales_window = await self.sales_repo.get_sales_between_dates(
                start_date=start_date,
                end_date=end_date,
            )
            actual_by_day: Dict[date, int] = defaultdict(int)
            for sale in sales_window:
                if sale.menu_item_id == forecast.menu_item_id:
                    actual_by_day[sales_day(sale)] += sale.quantity_sold

            abs_percentage_errors = []
            actuals: List[float] = []

            total_actual = 0
            total_predicted = 0

            for b in breakdowns:
                forecast_day = b.forecast_date
                if (
                    observations.status(forecast_day) not in {"complete", "closed"}
                    or not forecast.created_at
                    or forecast.created_at.date() >= forecast_day
                ):
                    continue
                predicted_qty = b.forecasted_quantity
                actual_qty = actual_by_day.get(forecast_day, 0)
                total_actual += actual_qty
                total_predicted += predicted_qty

                error = mape(predicted_qty, actual_qty)
                abs_percentage_errors.append(float(error))
                actuals.append(actual_qty)

            if not actuals:
                continue
            mean_smape = mean(abs_percentage_errors) if abs_percentage_errors else 0.0

            accuracy_data = {
                "forecast_id": forecast_id,
                "restaurant_id": forecast.restaurant_id,
                "menu_item_id": forecast.menu_item_id,
                "forecast_version": forecast.forecast_version or 1,
                "forecast_period_start": forecast.forecast_period_start,
                "forecast_period_end": forecast.forecast_period_end,
                "predicted_quantity": int(total_predicted),
                "actual_quantity": int(total_actual),
                "forecast_error": int(abs(total_predicted - total_actual)),
                "error_percentage": round(mean_smape, 2),
            }

            logger.info("[ACCURACY] Forecast accuracy data: %s", accuracy_data)
            await self.forecast_accuracy_repo.create(accuracy_data)

    @log_method("Compute Forecast Accuracy Metrics (Advanced)")
    async def compute_metrics(
        self, menu_item_id: int, *, as_of_date: Optional[date] = None
    ) -> Dict[str, Any]:
        latest_forecast = await self.forecast_repo.get_latest_forecast_for_item(
            menu_item_id
        )
        if not latest_forecast:
            return {}

        forecast_id = latest_forecast.forecast_id
        breakdowns = await self.forecast_breakdown_repo.get_by_forecast(forecast_id)
        observations = await DemandObservations.load(self.db, self.restaurant_id)
        breakdowns = [
            b
            for b in breakdowns
            if b.forecast_date <= (as_of_date or date.today())
            and observations.status(b.forecast_date) in {"complete", "closed"}
            and latest_forecast.created_at
            and latest_forecast.created_at.date() < b.forecast_date
        ]
        if not breakdowns:
            return {}

        forecast_df = pd.DataFrame(
            [
                {
                    "forecast_date": b.forecast_date,
                    "predicted_quantity": b.forecasted_quantity,
                }
                for b in breakdowns
            ]
        )

        sales_data = await self.sales_repo.get_sales_by_menu_item(menu_item_id)
        sales_df = pd.DataFrame(
            [
                {
                    "sale_date": sales_day(s),
                    "quantity_sold": s.quantity_sold,
                }
                for s in sales_data
            ],
            columns=["sale_date", "quantity_sold"],
        )
        sales_df = sales_df.groupby("sale_date")["quantity_sold"].sum().reset_index()

        merged = pd.merge(
            forecast_df,
            sales_df,
            how="left",
            left_on="forecast_date",
            right_on="sale_date",
        )
        merged["quantity_sold"] = merged["quantity_sold"].fillna(0)

        # SQL DECIMAL forecasts and zero-filled pandas sales must share a numeric dtype.
        y_true = merged["quantity_sold"].astype(float)
        y_pred = merged["predicted_quantity"].astype(float)

        if y_true.empty or y_pred.empty:
            return {}

        nonzero_mask = y_true != 0
        if nonzero_mask.sum() == 0:
            computed_mape = None
        else:
            computed_mape = (
                abs(
                    (y_true[nonzero_mask] - y_pred[nonzero_mask]) / y_true[nonzero_mask]
                )
            ).mean()

        try:
            from sklearn.metrics import (
                mean_absolute_error,
                mean_squared_error,
                r2_score,
            )
        except ImportError:  # pragma: no cover
            return {
                "mape": computed_mape,
                "r2": None,
                "mae": None,
                "mse": None,
                "rmse": None,
            }

        r2 = r2_score(y_true, y_pred) if len(y_true) >= 2 else None
        mae = mean_absolute_error(y_true, y_pred)
        mse = mean_squared_error(y_true, y_pred)
        rmse = mse**0.5

        return {
            "mape": computed_mape,
            "r2": r2,
            "mae": mae,
            "mse": mse,
            "rmse": rmse,
            "bias": float((y_pred - y_true).mean()),
            "wape": (
                float(abs(y_pred - y_true).sum() / abs(y_true).sum())
                if abs(y_true).sum()
                else None
            ),
            "metric_units": {
                "mape": "fraction",
                "wape": "fraction",
                "mae": "servings",
                "bias": "servings",
            },
        }
