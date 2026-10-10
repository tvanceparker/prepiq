from app.services.forecasting.persistence_service import ForecastPersistenceService
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import select, func

from app.db.models.restaurants_orm import Restaurant
from app.db.models.forecasts_orm import Forecast
from app.db.models.forecast_breakdown_orm import ForecastBreakdown
from app.services.forecasting.basic_service import BasicForecastService
from app.services.forecasting.pipeline import ForecastingEngine

DAY = date(2026, 5, 1)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "configured,explicit,expected", [(5, None, 5), (None, None, 14), (5, 3, 3)]
)
async def test_basic_entry_point_uses_canonical_pipeline_and_caller_commit(
    db, configured, explicit, expected
):
    db.add(Restaurant(restaurant_id=1, name="Main", forecast_length=configured))
    await db.commit()
    with patch(
        "app.services.forecasting.basic_service.ForecastingEngine"
    ) as engine_class:
        engine = engine_class.return_value
        engine.run_forecasting_pipeline = AsyncMock(return_value={101: {"unit": "kg"}})
        result = await BasicForecastService(db, 1).run(DAY, horizon_days=explicit)
        assert result == {101: {"unit": "kg"}}
        engine_class.assert_called_once_with(db, 1, "basic")
        engine.run_forecasting_pipeline.assert_awaited_once_with(
            forecast_date=DAY,
            horizon_days=expected,
            reorder_horizon_days=expected,
            threshold_mape=0.20,
            threshold_r2=0.7,
            commit=False,
        )


@pytest.mark.asyncio
async def test_canonical_forecast_versions_preserve_history_precision_and_outer_rollback(
    db,
):
    engine = ForecastPersistenceService(db, 1, "basic")
    rows = [
        {
            "forecast_date": DAY + timedelta(days=1),
            "predicted_quantity": Decimal("0.123456"),
        }
    ]
    await engine.write_forecast_results(11, [], 0.5)
    assert await db.scalar(select(func.count()).select_from(Forecast)) == 0
    await engine.write_forecast_results(11, rows, 0.5)
    await db.commit()
    second = await engine.write_forecast_results(11, rows, 0.75)
    assert second["forecast_version"] == 2
    assert await db.scalar(select(func.count()).select_from(Forecast)) == 2
    amounts = (await db.scalars(select(ForecastBreakdown.forecasted_quantity))).all()
    assert amounts == [Decimal("0.123456"), Decimal("0.123456")]
    await db.rollback()
    assert await db.scalar(select(func.count()).select_from(Forecast)) == 1
    assert await db.scalar(select(func.count()).select_from(ForecastBreakdown)) == 1


@pytest.mark.asyncio
async def test_canonical_training_without_history_does_not_initialize_predictors(db):
    with patch("app.services.forecasting.pipeline.h2o.init") as initialize:
        assert await ForecastingEngine(db, 1, "basic").train_menu_item_model(11) == (
            None,
            {"mape": None, "r2": None},
        )
        initialize.assert_not_called()
