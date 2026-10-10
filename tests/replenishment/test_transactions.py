"""Caller-owned writes survive only complete suggestion batches and bootstrap items."""

from datetime import timedelta
from decimal import Decimal as D
from unittest.mock import AsyncMock
import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from app.db.models.ingredients_orm import Ingredient
from app.db.models.purchase_orders_orm import PurchaseOrder
from app.services.purchasing.suggestion_order_service import SuggestionOrderService
from app.services.replenishment.engine import ReorderForecastEngine
from tests.replenishment.conftest import DAY
from tests.replenishment.test_recommendations import forecast


@pytest.mark.asyncio
async def test_invalid_later_supplier_rolls_back_earlier_cart_without_rolling_back_caller(
    replenishment_db,
):
    db = replenishment_db
    caller_item = await db.get(Ingredient, 101)
    caller_item.name = "Pending caller change"
    await db.flush()
    suggestions = [
        {
            "ingredient_id": 101,
            "ingredient_supplier_id": 201,
            "supplier_id": 301,
            "quantity_to_order": 1,
            "unit": "kg",
            "unit_price": 3.5,
        },
        {
            "ingredient_id": 103,
            "ingredient_supplier_id": 203,
            "supplier_id": 302,
            "quantity_to_order": 1,
            "unit": "kg",
            "unit_price": 3.5,
        },
    ]
    with pytest.raises(ValueError, match="Supplier 302 not found"):
        await SuggestionOrderService(
            db, 1, "full"
        ).create_purchase_orders_from_suggestions(suggestions)
    assert await db.scalar(select(func.count()).select_from(PurchaseOrder)) == 0
    assert (await db.get(Ingredient, 101)).name == "Pending caller change"
    await db.rollback()
    assert (await db.get(Ingredient, 101)).name == "Tomato"


@pytest.mark.asyncio
async def test_bootstrap_preserves_manual_config_scopes_tenant_and_does_not_commit(
    replenishment_db,
):
    db = replenishment_db
    garlic = await db.get(Ingredient, 102)
    garlic.policy_type = None
    garlic.target_service_level = None
    await db.commit()
    engine = ReorderForecastEngine(db, 1)
    summary = await engine.policy_bootstrap.bootstrap_missing_policy_config(
        ingredient_forecast={**forecast(), **forecast(102), **forecast(103)},
        as_of_date=DAY,
    )
    assert summary["updated_ingredient_ids"] == [102]
    assert summary["skipped_count"] == 2
    updated = await db.get(Ingredient, 102)
    assert updated.policy_assignment_mode == "system"
    assert (await db.get(Ingredient, 101)).policy_assignment_mode == "manual"
    assert (await db.get(Ingredient, 103)).policy_assignment_mode == "manual"
    await db.rollback()
    assert (await db.get(Ingredient, 102)).policy_type is None


@pytest.mark.asyncio
async def test_bootstrap_database_failure_isolated_and_next_item_can_update(
    replenishment_db, monkeypatch
):
    db = replenishment_db
    for pk in [101, 102]:
        ingredient = await db.get(Ingredient, pk)
        ingredient.policy_type = None
        ingredient.target_service_level = None
    await db.commit()
    engine = ReorderForecastEngine(db, 1)
    original = engine.policy_bootstrap.settings.ingredient_repo.update

    async def update(pk, values, **kwargs):
        if pk == 101:
            db.add(
                Ingredient(
                    ingredient_id=101, restaurant_id=1, name="Duplicate", unit="kg"
                )
            )
            await db.flush()
        return await original(pk, values, **kwargs)

    monkeypatch.setattr(
        engine.policy_bootstrap.settings.ingredient_repo, "update", update
    )
    summary = await engine.policy_bootstrap.bootstrap_missing_policy_config(
        ingredient_forecast={**forecast(), **forecast(102)}, as_of_date=DAY
    )
    assert summary["failed_count"] == 1
    assert summary["failed_items"][0]["ingredient_id"] == 101
    assert summary["updated_ingredient_ids"] == [102]
    assert (await db.get(Ingredient, 101)).policy_type is None
    assert (await db.get(Ingredient, 102)).policy_type is not None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "item",
    [
        {"ingredient_id": 103, "ingredient_supplier_id": None},
        {"ingredient_id": 101, "ingredient_supplier_id": 203},
        {"ingredient_id": 101, "ingredient_supplier_id": 202},
    ],
)
async def test_new_cart_items_reject_foreign_and_mismatched_references(
    replenishment_db, item
):
    from app.services.purchasing.order_service import PurchaseOrderService

    db = replenishment_db
    service = PurchaseOrderService(db, 1, "full", None)
    payload = {**item, "quantity_ordered": 1, "unit": "kg", "unit_price": 3.5}
    with pytest.raises(ValueError):
        await service.create_purchase_order(301, DAY, [payload])
    assert await db.scalar(select(func.count()).select_from(PurchaseOrder)) == 0
    valid = {**payload, "ingredient_id": 101, "ingredient_supplier_id": 201}
    created = await service.create_purchase_order(301, DAY, [valid])
    with pytest.raises(ValueError):
        await service.add_item_to_purchase_order(created["order_id"], payload)
    from app.db.models.purchase_order_items_orm import PurchaseOrderItem

    own_item = (await db.scalars(select(PurchaseOrderItem))).one()
    if item["ingredient_supplier_id"] is not None:
        with pytest.raises(ValueError):
            await service.update_purchase_order_item(
                created["order_id"],
                own_item.order_item_id,
                {"ingredient_supplier_id": item["ingredient_supplier_id"]},
            )
    assert await db.scalar(select(func.count()).select_from(PurchaseOrderItem)) == 1


@pytest.mark.asyncio
async def test_bootstrap_uses_recipe_links_and_prep_component_hint(replenishment_db):
    from app.db.models.recipes_orm import Recipe
    from app.db.models.recipe_ingredients_orm import RecipeIngredient

    db = replenishment_db
    ingredient = await db.get(Ingredient, 102)
    ingredient.name = "Garlic base"
    ingredient.policy_type = None
    ingredient.target_service_level = None
    db.add(Recipe(recipe_id=501, restaurant_id=1, name="Prepared garlic"))
    db.add(
        RecipeIngredient(
            recipe_id=501,
            restaurant_id=1,
            ingredient_type="ingredient",
            reference_id=102,
            quantity_used=1,
            unit="kg",
        )
    )
    await db.flush()
    summary = await ReorderForecastEngine(
        db, 1
    ).policy_bootstrap.bootstrap_missing_policy_config(
        ingredient_forecast=forecast(102), as_of_date=DAY
    )
    assert summary["updated_ingredient_ids"] == [102]
    assert (await db.get(Ingredient, 102)).policy_type == "recipe_dependent"
    assert (
        "prep-component recipe dependency"
        in (await db.get(Ingredient, 102)).policy_override_reason
    )
