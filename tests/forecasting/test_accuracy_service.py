from datetime import date, datetime, timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest
from sqlalchemy import select, func

from app.db.models.restaurants_orm import Restaurant
from app.db.models.forecasts_orm import Forecast
from app.db.models.forecast_breakdown_orm import ForecastBreakdown
from app.db.models.sales_orm import Sales
from app.db.models.forecast_accuracy_orm import ForecastAccuracy
from app.db.models.daily_forecast_accuracy_orm import DailyForecastAccuracy
from app.services.forecasting.accuracy_service import ForecastAccuracyService

DAY = date(2026, 5, 1)


async def seed(
    db, status="complete", predicted="2.500000", actual=2, issued=None, tenant=1
):
    db.add(
        Restaurant(
            restaurant_id=tenant,
            name="Main",
            settings={"sales_observations": {DAY.isoformat(): status}},
        )
    )
    db.add(
        Forecast(
            forecast_id=1,
            restaurant_id=tenant,
            menu_item_id=11,
            forecast_version=1,
            forecast_period_start=DAY,
            forecast_period_end=DAY,
            created_at=issued
            or datetime.combine(DAY - timedelta(days=1), datetime.min.time()),
        )
    )
    db.add(
        ForecastBreakdown(
            forecast_id=1,
            restaurant_id=tenant,
            menu_item_id=11,
            forecast_date=DAY,
            forecasted_quantity=Decimal(predicted),
        )
    )
    if actual:
        db.add(
            Sales(
                restaurant_id=tenant,
                menu_item_id=11,
                quantity_sold=actual,
                business_date=DAY,
                sale_timestamp=datetime.combine(
                    DAY + timedelta(days=1), datetime.min.time()
                ),
            )
        )
    await db.commit()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "status", ["complete", "closed", "missing", "stockout", "unavailable", "unknown"]
)
async def test_only_verified_outcomes_are_scored_with_business_dates_and_replay(
    db, status
):
    await seed(db, status=status)
    service = ForecastAccuracyService(db, 1)
    # Scoring is independent of predictor availability.
    with patch(
        "h2o.init", side_effect=AssertionError("Scoring must not initialize H2O")
    ):
        await service.evaluate_and_record_daily_forecast_accuracy(DAY)
        await service.evaluate_and_record_accuracy(DAY + timedelta(days=2))
        await service.evaluate_and_record_daily_forecast_accuracy(DAY)
        await service.evaluate_and_record_accuracy(DAY + timedelta(days=2))
        metrics = await service.compute_metrics(11, as_of_date=DAY)
    daily = (await db.scalars(select(DailyForecastAccuracy))).all()
    periods = (await db.scalars(select(ForecastAccuracy))).all()
    if status in {"complete", "closed"}:
        assert len(daily) == len(periods) == 1
        assert daily[0].actual_quantity == 2
        assert daily[0].predicted_quantity == Decimal("2.500000")
        assert daily[0].forecast_error == Decimal("0.500000")
        assert daily[0].error_percentage == Decimal("25.00")
        assert periods[0].error_percentage == 25.0
        assert metrics["mape"] == metrics["wape"] == 0.25
        assert metrics["mae"] == metrics["bias"] == 0.5
    else:
        assert daily == periods == []
        assert metrics == {}


@pytest.mark.asyncio
@pytest.mark.parametrize("predicted,error", [("0", "0.00"), ("3", "100.00")])
async def test_verified_zero_sales_remain_observable_without_undefined_mape(
    db, predicted, error
):
    await seed(db, actual=0, predicted=predicted)
    service = ForecastAccuracyService(db, 1)
    await service.evaluate_and_record_daily_forecast_accuracy(DAY)
    await service.evaluate_and_record_accuracy(DAY + timedelta(days=2))
    daily = await db.scalar(select(DailyForecastAccuracy))
    assert daily.actual_quantity == 0 and daily.error_percentage == Decimal(error)
    metrics = await service.compute_metrics(11, as_of_date=DAY)
    assert metrics["mape"] is None and metrics["wape"] is None
    assert metrics["mae"] == float(predicted)


@pytest.mark.asyncio
async def test_late_forecasts_and_other_tenants_cannot_supply_outcomes(db):
    await seed(db, issued=datetime.combine(DAY, datetime.min.time()))
    service = ForecastAccuracyService(db, 1)
    await service.evaluate_and_record_daily_forecast_accuracy(DAY)
    await service.evaluate_and_record_accuracy(DAY + timedelta(days=2))
    assert await service.compute_metrics(11, as_of_date=DAY) == {}
    assert await db.scalar(select(func.count()).select_from(DailyForecastAccuracy)) == 0
    assert await db.scalar(select(func.count()).select_from(ForecastAccuracy)) == 0
    assert (
        await ForecastAccuracyService(db, 2).compute_metrics(11, as_of_date=DAY) == {}
    )


@pytest.mark.asyncio
async def test_empty_and_unelapsed_forecasts_have_no_scores(db):
    service = ForecastAccuracyService(db, 1)
    await service.evaluate_and_record_daily_forecast_accuracy(DAY)
    await service.evaluate_and_record_accuracy(DAY)
    assert await service.compute_metrics(11, as_of_date=DAY) == {}
    await seed(db)
    assert await service.compute_metrics(11, as_of_date=DAY - timedelta(days=1)) == {}
    await service.evaluate_and_record_accuracy(DAY)
    assert await db.scalar(select(func.count()).select_from(ForecastAccuracy)) == 0


@pytest.mark.asyncio
async def test_decimal_forecasts_score_zero_filled_sales_without_dtype_errors(db):
    await seed(db)
    tomorrow = DAY + timedelta(days=1)
    restaurant = await db.get(Restaurant, 1)
    restaurant.settings = {
        "sales_observations": {
            DAY.isoformat(): "complete",
            tomorrow.isoformat(): "complete",
        }
    }
    db.add(
        ForecastBreakdown(
            forecast_id=1,
            restaurant_id=1,
            menu_item_id=11,
            forecast_date=tomorrow,
            forecasted_quantity=Decimal("3.000000"),
        )
    )
    await db.commit()
    metrics = await ForecastAccuracyService(db, 1).compute_metrics(
        11, as_of_date=tomorrow
    )
    assert metrics["mape"] == 0.25
    assert metrics["mae"] == metrics["bias"] == 1.75
    assert metrics["wape"] == 1.75
