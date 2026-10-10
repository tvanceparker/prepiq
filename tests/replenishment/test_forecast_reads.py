"""Frozen and legacy material inputs retain dates, units, tenant and issuance."""

from datetime import datetime, timedelta
from decimal import Decimal as D
import pytest
from app.db.models.forecast_run_ledger_orm import ForecastRunLedger
from app.db.models.forecasts_orm import Forecast
from app.db.models.ingredient_forecast_breakdown_orm import IngredientForecastBreakdown
from app.db.models.ingredients_orm import Ingredient
from app.db.models.menu_items_orm import MenuItem
from app.db.models.restaurants_orm import Restaurant
from app.services.forecasting.snapshot import encode
from app.services.replenishment.material_forecast import (
    MaterialForecastReader,
    forecast_requires_review,
)
from tests.replenishment.conftest import DAY
from tests.replenishment.test_recommendations import forecast


def snapshot(*, review=False):
    return {
        "version": 1,
        "aggregated": forecast(),
        "menus": {11: {"confidence_score": 0.8, "forecast_version": 2}},
        "history_quality": {"review_required": review},
    }


@pytest.mark.asyncio
async def test_reader_prefers_finalized_tenant_snapshot_and_preserves_exact_half_open_window(
    replenishment_db,
):
    db = replenishment_db
    run_date = DAY - timedelta(days=1)
    db.add_all(
        [
            ForecastRunLedger(
                restaurant_id=1,
                run_date=run_date,
                finalized=True,
                result_snapshot=encode(snapshot()),
                finished_at=datetime(2026, 4, 20),
            ),
            ForecastRunLedger(
                restaurant_id=1,
                run_date=DAY,
                finalized=False,
                result_snapshot=encode(snapshot()),
            ),
            ForecastRunLedger(
                restaurant_id=2,
                run_date=DAY,
                finalized=True,
                result_snapshot=encode(
                    {
                        "version": 1,
                        "aggregated": {103: {"unit": "lb", "daily_breakdown": []}},
                    }
                ),
            ),
        ]
    )
    await db.flush()
    reader = MaterialForecastReader(db, 1)
    assert await reader.latest_run_date(DAY) == run_date
    assert await reader.latest_run_date(None) == run_date
    assert await reader.metadata(run_date) == {
        "forecast_confidence_score": 0.8,
        "forecast_version": 2,
    }
    ingredient = await db.get(Ingredient, 101)
    ingredient.unit = "lb"
    await db.flush()
    materials = await reader.materials(
        horizon_days=2,
        ledger_finished_at=None,
        forecast_run_date=run_date,
        planning_date=DAY + timedelta(days=2),
    )
    assert materials[101]["unit"] == "kg"
    assert materials[101]["daily_breakdown"] == [
        (DAY + timedelta(days=i), D("0.2")) for i in [2, 3]
    ]
    restaurant = await db.get(Restaurant, 1)
    restaurant.last_eod_run_date = DAY
    await db.flush()
    assert await reader.get_last_eod_date() == {
        "last_eod_run_date": run_date.isoformat()
    }
    assert forecast_requires_review(encode(snapshot())) is False
    assert forecast_requires_review(encode(snapshot(review=True))) is True
    assert (
        forecast_requires_review(
            {"version": 1, "material_plan": {"review_required": True}}
        )
        is True
    )
    assert forecast_requires_review(None) is True


@pytest.mark.asyncio
async def test_legacy_reads_keep_all_menu_contributions_but_exclude_other_runs_and_late_previews(
    replenishment_db,
):
    db = replenishment_db
    run_date = DAY - timedelta(days=1)
    finish = datetime(2026, 4, 20, 3)
    db.add_all(
        [
            MenuItem(
                menu_item_id=i,
                restaurant_id=1,
                name=f"Menu {i}",
                price=10,
                is_active=True,
            )
            for i in [11, 12]
        ]
    )
    db.add(
        ForecastRunLedger(
            restaurant_id=1, run_date=run_date, finalized=True, finished_at=finish
        )
    )
    amounts = [
        (1, 11, DAY, D("0.125001"), datetime(2026, 4, 20, 1)),
        (2, 12, DAY, D("0.5"), datetime(2026, 4, 20, 1)),
        (3, 11, DAY, D("99"), datetime(2026, 4, 20, 4)),
        (4, 11, DAY - timedelta(days=1), D("88"), datetime(2026, 4, 19)),
    ]
    for pk, menu, start, qty, created in amounts:
        db.add(
            Forecast(
                forecast_id=pk,
                restaurant_id=1,
                menu_item_id=menu,
                forecast_period_start=start,
                forecast_period_end=DAY + timedelta(days=7),
                created_at=created,
            )
        )
        db.add(
            IngredientForecastBreakdown(
                forecast_id=pk,
                restaurant_id=1,
                ingredient_id=101,
                forecast_date=DAY,
                quantity=qty,
                source_type="menu_item",
                source_id=menu,
            )
        )
    await db.flush()
    reader = MaterialForecastReader(db, 1)
    materials = await reader.materials(
        horizon_days=2,
        ledger_finished_at=finish,
        forecast_run_date=run_date,
        planning_date=DAY,
    )
    assert sum(qty for _, qty in materials[101]["daily_breakdown"]) == D("0.625001")
    assert materials[101]["unit"] == "kg"
    assert (
        await MaterialForecastReader(db, 2).materials(
            horizon_days=2,
            ledger_finished_at=finish,
            forecast_run_date=run_date,
            planning_date=DAY,
        )
        == {}
    )
