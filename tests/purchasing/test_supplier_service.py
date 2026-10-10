"""Supplier ownership, tenant references, cadence and request-owned transactions."""
from copy import deepcopy
from decimal import Decimal
import pytest
from sqlalchemy import select, func
from app.db.models.supplier_orm import Supplier
from app.db.models.ingredient_supplier_orm import IngredientSupplier
from app.services.purchasing.supplier_service import SupplierService


@pytest.fixture
def suppliers(db):
    return SupplierService(db, 1, "full", 7)


@pytest.mark.asyncio
async def test_supplier_and_offer_lifecycle_preserves_input_and_cadence(suppliers, db):
    payload = {"name": "New produce", "rating": 4.5}
    created = await suppliers.create_supplier(payload)
    assert created["success"] is True
    supplier_id = created["data"].supplier_id
    assert payload == {"name": "New produce", "rating": 4.5}
    offer = {"ingredient_id": 101, "unit": "kg", "cost_per_unit": 2,
             "lead_time_days": 2, "pack_size": 4, "quantity_per_pack_item": 0.5,
             "order_schedule_type": "fixed_days_of_week", "allowed_order_days": ["mon", "fri"],
             "cadence_confidence_score": 0.9}
    untouched = deepcopy(offer)
    linked = await suppliers.create_ingredient_supplier(supplier_id, offer)
    assert linked["success"] is True
    assert offer == untouched
    offer_id = linked["data"].ingredient_supplier_id
    assert (await suppliers.update_supplier(supplier_id, {"name": "Renamed"}))["success"]
    assert (await suppliers.update_ingredient_supplier(offer_id, {"cost_per_unit": 3}))["success"]
    options = await suppliers.get_ingredient_suppliers(101)
    option = next(o for o in options if o["ingredient_supplier_id"] == offer_id)
    assert option["supplier_name"] == "Renamed"
    assert option["unit_price"] == 3
    assert option["allowed_order_days"] == ["mon", "fri"]
    assert option["cadence_confidence_score"] == 0.9
    grouped = await suppliers.view_supplier_info()
    assert next(s for s in grouped if s["supplier_id"] == supplier_id)["ingredients"][0]["pack_size"] == 4
    ingredients = await suppliers.view_ingredient_suppliers()
    assert {i["ingredient_id"] for i in ingredients} == {101, 102}
    await db.rollback()
    assert await db.scalar(select(func.count()).select_from(Supplier)) == 2  # Only seeded tenants remain.


@pytest.mark.asyncio
@pytest.mark.parametrize("operation", ["create_supplier", "update_supplier", "create_offer", "update_offer"])
async def test_tenant_and_primary_identity_are_immutable(suppliers, db, operation):
    actions = {
        "create_supplier": lambda: suppliers.create_supplier({"name": "Bad", "restaurant_id": 2}),
        "update_supplier": lambda: suppliers.update_supplier(301, {"supplier_id": 302}),
        "create_offer": lambda: suppliers.create_ingredient_supplier(301, {"ingredient_id": 101, "restaurant_id": 2}),
        "update_offer": lambda: suppliers.update_ingredient_supplier(201, {"restaurant_id": 2}),
    }
    assert (await actions[operation]())["success"] is False
    assert (await db.get(IngredientSupplier, 201)).restaurant_id == 1
    assert (await db.get(Supplier, 301)).restaurant_id == 1


@pytest.mark.asyncio
async def test_supplier_mutations_reject_foreign_and_missing_rows(suppliers):
    assert (await suppliers.update_supplier(302, {"name": "Hijack"}))["success"] is False
    assert (await suppliers.update_ingredient_supplier(203, {"cost_per_unit": 99}))["success"] is False
    assert (await suppliers.update_supplier(999, {}))["success"] is False
    assert (await suppliers.update_ingredient_supplier(999, {}))["success"] is False
    assert await suppliers.get_ingredient_suppliers(103) == []
    for updates in [{"ingredient_id": 103}, {"supplier_id": 302}]:
        assert (await suppliers.update_ingredient_supplier(201, updates))["success"] is False
        assert (await suppliers.create_ingredient_supplier(301, updates))["success"] is False


@pytest.mark.asyncio
async def test_failed_supplier_write_rolls_back_only_its_operation(suppliers, db, monkeypatch):
    async def fail(data):
        await SupplierService(db, 1, "full", 7).supplier_repo.create({"name": "Partial"})
        raise RuntimeError("write failed")
    monkeypatch.setattr(suppliers.supplier_repo, "create", fail)
    assert (await suppliers.create_supplier({"name": "Fail"}))["success"] is False
    assert await db.scalar(select(func.count()).select_from(Supplier)) == 2
    assert (await suppliers.update_ingredient_supplier(201, {"allowed_order_days": ["noday"]}))["success"] is False
    assert (await db.get(IngredientSupplier, 201)).cost_per_unit == Decimal("3.50")
