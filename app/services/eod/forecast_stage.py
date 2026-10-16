"""Invoke canonical forecasts and restore frozen materials for downstream retries."""

from datetime import date, datetime
from typing import Any, Dict
from app.core.logging import logger
from app.repositories.forecasting.forecast_run_ledger_repo import ForecastRunLedgerRepository
from app.services.forecasting.pipeline import ForecastingEngine
from app.services.forecasting.basic_service import BasicForecastService
from app.services.forecasting.snapshot import restore


class ForecastStage:
    def __init__(self, db, restaurant_id, subscription_tier, *, ledger_repo):
        self.db = db
        self.restaurant_id = restaurant_id
        self.ledger_repo = ledger_repo
        self.forecast_run_ledger_repo = ForecastRunLedgerRepository(db, restaurant_id)
        self.forecasting_engine = ForecastingEngine(
            db, restaurant_id, subscription_tier
        )
        self.basic_forecasting_engine = BasicForecastService(db, restaurant_id)

    async def run_basic(self, run_date, ledger):
        if ledger.forecast_completed:
            return {}
        result = await self.basic_forecasting_engine.run(run_date)
        await self.ledger_repo.mark_stage_complete(ledger, "forecast_completed", 0)
        return result

    async def generate_forecast(
        self,
        forecast_date: date,
        forecast_horizon_days: int = 30,
        reorder_horizon_days: int = 30,
    ) -> Dict[int, dict]:
        """Forecast menu item sales and compute ingredient demand for reorder planning."""

        forecast_horizon_days = max(int(forecast_horizon_days or 1), 1)
        reorder_horizon_days = max(int(reorder_horizon_days or 1), 1)

        ingredient_forecast = await self.forecasting_engine.run_forecasting_pipeline(
            forecast_date=forecast_date,
            horizon_days=forecast_horizon_days,
            reorder_horizon_days=reorder_horizon_days,
            commit=False,
        )

        return ingredient_forecast

    async def run(
        self, run_date, ledger, forecast_horizon_days, reorder_horizon_days
    ) -> Dict[int, dict]:
        if ledger.forecast_completed:
            logger.debug("[EOD] Skip forecast already complete date=%s", run_date)
            return {}
        t0 = datetime.utcnow()
        ingredient_forecast = await self.generate_forecast(
            run_date, forecast_horizon_days, reorder_horizon_days
        )
        await self.ledger_repo.mark_stage_complete(
            ledger,
            "forecast_completed",
            int((datetime.utcnow() - t0).total_seconds() * 1000),
        )
        return ingredient_forecast

    async def recover_materials(
        self,
        run_date: date,
    ) -> Dict[int, Dict[str, Any]]:
        ledger = await self.forecast_run_ledger_repo.get_one_by({"run_date": run_date})
        snapshot = getattr(ledger, "result_snapshot", None)
        if not isinstance(snapshot, dict) or snapshot.get("version") != 1:
            raise ValueError(
                "Forecast recovery requires a persisted run snapshot; rerun the forecast stage"
            )
        return restore(snapshot)["aggregated"]
