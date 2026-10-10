"""Mixed catalog/offer edits delegate policy writes and roll back together."""

from decimal import Decimal
import pytest
from app.db.models.ingredients_orm import Ingredient
from app.db.models.ingredient_supplier_orm import IngredientSupplier
from app.services.catalog.ingredient_service import IngredientService
from app.services.purchasing.supplier_service import SupplierService
from app.services.replenishment.settings_service import ReplenishmentSettingsService


@pytest.mark.asyncio
async def test_settings_support_partial_policy_and_cadence_without_writing_commercial_fields(
    replenishment_db,
):
    db = replenishment_db
    service = ReplenishmentSettingsService(db, 1)
    ingredient = await service.update_ingredient_policy(
        101, {"target_service_level": 0.95}
    )
    assert ingredient.name == "Tomato"
    assert ingredient.policy_type == "fresh_perishable"
    assert ingredient.target_service_level == Decimal("0.9500")
    offer = await service.update_supplier_cadence(
        201,
        {
            "order_schedule_type": "fixed_days_of_week",
            "allowed_order_days": ["mon", "fri"],
        },
    )
    await service.update_supplier_cadence(201, {"review_period_days": 3})
    assert offer.cost_per_unit == Decimal("3.50")
    assert offer.pack_size == 2
    assert offer.allowed_order_days == ["mon", "fri"]
    assert offer.review_period_days == 3
    assert (await service.update_ingredient_policy(101, {})).ingredient_id == 101
    assert (
        await service.update_supplier_cadence(201, {})
    ).ingredient_supplier_id == 201
    await db.rollback()
    assert (await db.get(Ingredient, 101)).target_service_level == Decimal("0.9000")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "kind,pk,payload",
    [
        ("ingredient", 103, {"target_service_level": 0.95}),
        ("ingredient", 101, {"name": "Hijack"}),
        ("ingredient", 101, {"target_service_level": 2}),
        ("cadence", 203, {"review_period_days": 2}),
        ("cadence", 201, {"cost_per_unit": 0}),
        (
            "cadence",
            201,
            {"order_schedule_type": "fixed_days_of_week", "allowed_order_days": []},
        ),
    ],
)
async def test_settings_reject_foreign_unknown_and_invalid_fields(
    replenishment_db, kind, pk, payload
):
    db = replenishment_db
    service = ReplenishmentSettingsService(db, 1)
    action = (
        service.update_ingredient_policy
        if kind == "ingredient"
        else service.update_supplier_cadence
    )
    with pytest.raises(ValueError):
        await action(pk, payload)
    assert (await db.get(Ingredient, 101)).name == "Tomato"
    assert (await db.get(IngredientSupplier, 201)).cost_per_unit == Decimal("3.50")


@pytest.mark.asyncio
async def test_mixed_catalog_and_offer_edits_keep_policy_atomic(replenishment_db):
    db = replenishment_db
    catalog = IngredientService(db, 1, "full", None)
    with pytest.raises(ValueError):
        await catalog.upsert_ingredient_with_suppliers(
            {
                "ingredient_id": 101,
                "name": "Partial",
                "unit": "kg",
                "policy_type": "fresh_perishable",
                "target_service_level": 2,
                "suppliers": [],
            }
        )
    assert (await db.get(Ingredient, 101)).name == "Tomato"
    purchasing = SupplierService(db, 1, "full", None)
    result = await purchasing.update_ingredient_supplier(
        201,
        {
            "cost_per_unit": 99,
            "order_schedule_type": "fixed_days_of_week",
            "allowed_order_days": [],
        },
    )
    assert result["success"] is False
    assert (await db.get(IngredientSupplier, 201)).cost_per_unit == Decimal("3.50")
    result = await catalog.upsert_ingredient_with_suppliers(
        {
            "ingredient_id": 101,
            "name": "Fresh tomatoes",
            "unit": "kg",
            "policy_type": "stable_stocked",
            "target_service_level": 0.95,
            "suppliers": [
                {
                    "ingredient_supplier_id": 201,
                    "supplier_id": 301,
                    "cost_per_unit": 4,
                    "review_period_days": 3,
                }
            ],
        }
    )
    assert result["ingredient"]["policy_type"] == "stable_stocked"
    assert result["ingredient"]["suppliers"][0]["review_period_days"] == 3
    await db.rollback()
    assert (await db.get(Ingredient, 101)).name == "Tomato"
    assert (await db.get(IngredientSupplier, 201)).cost_per_unit == Decimal("3.50")
