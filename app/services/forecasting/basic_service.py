"""Basic-tier entry point into the same canonical forecasting pipeline."""

from app.repositories.restaurant.restaurants_repo import RestaurantRepository
from app.services.forecasting.pipeline import ForecastingEngine
from app.utils.logger_helpers import log_method


class BasicForecastService:
    def __init__(self, db, restaurant_id, subscription_tier=None, employee_id=None):
        self.db = db
        self.restaurant_id = restaurant_id
        self.restaurant_repo = RestaurantRepository(db, restaurant_id)

    @log_method("Run Forecasting (Basic)")
    async def run(
        self, forecast_date, horizon_days=None, threshold_mape=0.20, threshold_r2=0.7
    ):
        if horizon_days is None:
            settings = await self.restaurant_repo.get_settings()
            horizon_days = int(settings.get("forecast_length") or 14)
        engine = ForecastingEngine(self.db, self.restaurant_id, "basic")
        return await engine.run_forecasting_pipeline(
            forecast_date=forecast_date,
            horizon_days=horizon_days,
            reorder_horizon_days=horizon_days,
            threshold_mape=threshold_mape,
            threshold_r2=threshold_r2,
            commit=False,
        )
