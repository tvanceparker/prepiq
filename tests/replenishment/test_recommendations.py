"""Exercise the shared builder through real tenant-scoped repositories."""

from datetime import timedelta
from decimal import Decimal as D
import pytest
from sqlalchemy import func, select
from app.db.models.alerts_orm import Alert
from app.db.models.ingredient_supplier_orm import IngredientSupplier
from app.db.models.ingredients_orm import Ingredient
from app.services.eod.service import EODService
from app.services.replenishment.engine import ReorderForecastEngine
from app.services.replenishment.recommendation_service import RecommendationService
from tests.replenishment.conftest import DAY


def forecast(item_id=101, quantity="0.2"):
    return {
        item_id: {
            "unit": "kg",
            "daily_breakdown": [
                (DAY + timedelta(days=i), D(quantity)) for i in range(7)
            ],
        }
    }


@pytest.mark.asyncio
async def test_preview_and_eod_share_fractional_physical_packs_explanation_and_alert_identity(
    replenishment_db,
):
    db = replenishment_db
    builder = RecommendationService(db, 1)
    preview = await builder.assemble(
        forecast(),
        engine=ReorderForecastEngine(db, 1),
        planning_date=DAY,
        horizon_days=7,
    )
    eod = EODService(db, 1, "full")
    durable = await eod.reorder.generate_suggested_purchase_orders(
        forecast(), run_date=DAY - timedelta(days=1)
    )
    assert len(preview) == len(durable) == 1
    assert {key: durable[0][key] for key in preview[0]} == preview[0]
    item = preview[0]
    assert item["unit"] == "kg"
    assert item["current_stock"] == 0
    assert item["pack_quantity"] == 0.25
    assert item["packs_to_order"] == 2
    assert item["quantity_to_order"] == 0.5
    assert item["explanation"]["quantity_factors"]["inventory_unit"] == "g"
    assert item["explanation"]["quantity_factors"]["converted_quantity_needed"] == 0.4
    assert item["expected_delivery_date"] == DAY + timedelta(days=1)
    assert await db.scalar(select(func.count()).select_from(Alert)) == 1
    assert (
        len(await eod.orders.suggestions.po_suggestion_repo.list_by_run_date(DAY - timedelta(days=1))) == 1
    )
    await db.rollback()
    assert await db.scalar(select(func.count()).select_from(Alert)) == 0


@pytest.mark.asyncio
async def test_foreign_inactive_and_missing_ingredients_are_not_recommended(
    replenishment_db,
):
    db = replenishment_db
    inactive = await db.get(Ingredient, 102)
    inactive.is_active = False
    await db.flush()
    result = await RecommendationService(db, 1).assemble(
        {**forecast(103), **forecast(102), **forecast(999)},
        engine=ReorderForecastEngine(db, 1),
        planning_date=DAY,
        horizon_days=7,
    )
    assert result == []
    assert await db.scalar(select(func.count()).select_from(Alert)) == 0


@pytest.mark.asyncio
async def test_preview_unspecified_supplier_is_explicit_but_eod_requires_a_mapping(
    replenishment_db,
):
    db = replenishment_db
    offer = await db.get(IngredientSupplier, 202)
    await db.delete(offer)
    await db.flush()
    builder = RecommendationService(db, 1)
    result = await builder.assemble(
        forecast(102),
        engine=ReorderForecastEngine(db, 1),
        planning_date=DAY,
        horizon_days=7,
    )
    assert len(result) == 1
    assert result[0]["supplier_id"] is None
    assert result[0]["supplier_name"] == "Unspecified supplier"
    assert result[0]["unit_price"] == 0
    assert (
        result[0]["explanation"]["assumption_flags"]["shelf_life_source"]
        == "forecast_horizon"
    )
    with pytest.raises(ValueError, match="no supplier mapping"):
        await builder.assemble(
            forecast(102),
            engine=ReorderForecastEngine(db, 1),
            planning_date=DAY,
            horizon_days=7,
            require_supplier=True,
        )


@pytest.mark.asyncio
async def test_zero_demand_never_creates_a_cart_and_whole_packs_above_cap_require_review(
    replenishment_db,
):
    db = replenishment_db
    builder = RecommendationService(db, 1)
    assert (
        await builder.assemble(
            forecast(quantity="0"),
            engine=ReorderForecastEngine(db, 1),
            planning_date=DAY,
            horizon_days=7,
        )
        == []
    )
    offer = await db.get(IngredientSupplier, 201)
    offer.pack_size = 20
    await db.flush()
    result = await builder.assemble(
        forecast(),
        engine=ReorderForecastEngine(db, 1),
        planning_date=DAY,
        horizon_days=7,
    )
    assert result[0]["quantity_to_order"] == 2.5
    assert result[0]["review_required"] is True
    assert "Whole packs exceed" in " ".join(result[0]["explanation"]["warnings"])


@pytest.mark.asyncio
async def test_history_and_material_review_propagate_to_shared_item_and_explanation(
    replenishment_db,
):
    db = replenishment_db
    result = await RecommendationService(db, 1).assemble(
        forecast(),
        engine=ReorderForecastEngine(db, 1),
        planning_date=DAY,
        horizon_days=7,
        review_required=True,
    )
    assert result[0]["review_required"] is True
    assert result[0]["explanation"]["review_required"] is True
    assert "Sales history" in " ".join(result[0]["explanation"]["warnings"])


@pytest.mark.asyncio
async def test_safety_and_max_stock_unit_inputs_do_not_leak_between_decisions(
    replenishment_db, monkeypatch
):
    from unittest.mock import AsyncMock

    db = replenishment_db
    engine = ReorderForecastEngine(db, 1)
    monkeypatch.setattr(
        engine.stats_service, "get_std_dev_usage", AsyncMock(return_value=D("2"))
    )
    monkeypatch.setattr(
        engine.stats_service, "get_max_stock_level", AsyncMock(return_value=D("10"))
    )
    assert await engine.calculate_safety_stock(101, 1, D("1"), current_unit="g") == D(
        "2000"
    )
    assert await engine.calculate_safety_stock(101, 1, D("1"), current_unit="kg") == D(
        "2"
    )
    assert await engine.calculate_max_order(101, D("1000"), current_unit="g") == D(
        "9000"
    )
    assert await engine.calculate_max_order(101, D("1"), current_unit="kg") == D("9")


@pytest.mark.asyncio
async def test_stable_zero_demand_returns_no_order_or_safety_buffer(replenishment_db):
    db = replenishment_db
    ingredient = await db.get(Ingredient, 101)
    ingredient.policy_type = "stable_stocked"
    await db.flush()
    decision = await ReorderForecastEngine(db, 1).build_reorder_decision(
        ingredient_id=101,
        unit="kg",
        lead_time=1,
        daily_forecast=forecast(quantity="0")[101]["daily_breakdown"],
        as_of_date=DAY,
        shelf_life_days=5,
        current_stock=D("0"),
        current_unit="kg",
        moq=D("0"),
        manage_alerts=False,
    )
    assert decision["should_reorder"] is False
    assert decision["final_quantity"] == decision["safety_stock"] == D("0")
