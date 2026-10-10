"""Real database boundaries for receipts, counts, stock reads and waste."""
from datetime import date, timedelta, datetime
from decimal import Decimal
import pytest
from sqlalchemy import select, func
from tests.domain_fixtures import db
from tests.purchasing.helpers import DAY, draft, item
from app.db.models.ingredients_orm import Ingredient
from app.db.models.inventory_orm import Inventory
from app.db.models.inventory_lot_orm import InventoryLot
from app.db.models.inventory_usage_log_orm import InventoryUsageLog
from app.db.models.purchase_order_items_orm import PurchaseOrderItem
from app.db.models.purchase_orders_orm import PurchaseOrder
from app.db.models.waste_report_orm import WasteReport
from app.services.purchasing.order_service import PurchaseOrderService
from app.services.purchasing.receiving_service import PurchaseOrderReceivingService
from app.services.inventory.receipt_service import InventoryReceiptService
from app.services.inventory.adjustment_service import InventoryAdjustmentService
from app.services.inventory.query_service import InventoryQueryService
from app.services.inventory.waste_service import InventoryWasteService
from app.services.inventory.consumption_service import remaining_quantity
from app.services.inventory.deduction_service import InventoryDeductionHelper


def owner(cls, db, tenant=1):
    return cls(db, tenant, "full", 7)


async def stocked(db, packs=2):
    await owner(PurchaseOrderReceivingService, db).add_inventory_from_lots(201, packs, date.today())
    inventory = (await db.scalars(select(Inventory))).one()
    lot = (await db.scalars(select(InventoryLot))).one()
    return inventory, lot


@pytest.mark.asyncio
async def test_receipt_is_atomic_caller_owned_and_replay_safe(db):
    purchasing = owner(PurchaseOrderService, db)
    created = await draft(purchasing)
    await db.commit()
    receiving = owner(PurchaseOrderReceivingService, db)
    first = await receiving.receive_purchase_order(created["order_id"], DAY)
    assert first["newly_received_item_count"] == 1
    await db.rollback()
    assert await db.scalar(select(func.count()).select_from(InventoryLot)) == 0
    assert (await purchasing.get_purchase_order_detail(created["order_id"]))["status"] == "cart"
    first = await receiving.receive_purchase_order(created["order_id"], DAY)
    await db.commit()
    replay = await receiving.receive_purchase_order(created["order_id"], DAY)
    assert replay["receipt_mode"] == "already_received"
    assert await db.scalar(select(func.count()).select_from(InventoryLot)) == 1
    assert await db.scalar(select(Inventory.quantity_on_hand)) == Decimal("4")
    line_id = first["received_items"][0]["order_item_id"]
    with pytest.raises(ValueError, match="cannot be changed on replay"):
        await receiving.receive_purchase_order(created["order_id"], DAY, [{"order_item_id": line_id, "quantity_received": 3}])
    with pytest.raises(ValueError, match="delivery date cannot be changed"):
        await receiving.receive_purchase_order(created["order_id"], DAY + timedelta(days=1))


@pytest.mark.asyncio
async def test_receipt_replay_compares_quantities_at_persisted_precision(db):
    created = await draft(owner(PurchaseOrderService, db))
    line = (await db.scalars(select(PurchaseOrderItem))).one()
    line_id = line.order_item_id
    received = [{"order_item_id": line_id, "quantity_received": 1.2345675}]
    service = owner(PurchaseOrderReceivingService, db)
    result = await service.receive_purchase_order(created["order_id"], DAY, received)
    assert result["received_items"][0]["quantity_received"] == 1.234568
    await db.commit()
    assert (await service.receive_purchase_order(created["order_id"], DAY, received))["receipt_mode"] == "already_received"
    assert await db.scalar(select(Inventory.quantity_on_hand)) == Decimal("1.234568")


@pytest.mark.asyncio
async def test_second_line_failure_rolls_back_entire_order_receipt(db):
    created = await draft(owner(PurchaseOrderService, db), items=[item(), item(ingredient_supplier_id=None)])
    with pytest.raises(ValueError, match="missing ingredient_supplier_id"):
        await owner(PurchaseOrderReceivingService, db).receive_purchase_order(created["order_id"], DAY)
    assert await db.scalar(select(func.count()).select_from(InventoryLot)) == 0
    assert await db.scalar(select(func.count()).select_from(Inventory)) == 0
    assert (await db.scalars(select(PurchaseOrderItem))).first().quantity_received is None
    assert await db.scalar(select(PurchaseOrder.status)) == "cart"


@pytest.mark.asyncio
@pytest.mark.parametrize("received", [-1, 0, 0.0000004, float("inf"), float("nan")])
async def test_invalid_receipt_quantities_never_write(db, received):
    created = await draft(owner(PurchaseOrderService, db))
    line = (await db.scalars(select(PurchaseOrderItem))).one()
    with pytest.raises(ValueError):
        await owner(PurchaseOrderReceivingService, db).receive_purchase_order(created["order_id"], DAY,
            [{"order_item_id": line.order_item_id, "quantity_received": received}])
    assert await db.scalar(select(func.count()).select_from(InventoryLot)) == 0


@pytest.mark.asyncio
async def test_receipt_rejects_foreign_orders_duplicate_lines_and_wrong_offers(db):
    created = await draft(owner(PurchaseOrderService, db))
    line = (await db.scalars(select(PurchaseOrderItem))).one()
    with pytest.raises(ValueError, match="not found"):
        await owner(PurchaseOrderReceivingService, db, 2).receive_purchase_order(created["order_id"], DAY)
    receiving = owner(PurchaseOrderReceivingService, db)
    with pytest.raises(ValueError, match="does not belong"):
        await receiving.receive_purchase_order(created["order_id"], DAY, [{"order_item_id": 999, "quantity_received": 1}])
    with pytest.raises(ValueError, match="more than once"):
        await receiving.receive_purchase_order(created["order_id"], DAY, [{"order_item_id": line.order_item_id, "quantity_received": 1}]*2)
    line.ingredient_supplier_id = 202
    await db.flush()
    with pytest.raises(ValueError, match="does not match"):
        await receiving.receive_purchase_order(created["order_id"], DAY)
    assert await db.scalar(select(func.count()).select_from(InventoryLot)) == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("stock_unit,weight,physical,received", [("kg", None, 500, Decimal("0.5")), ("count", 100, 500, Decimal("5"))])
async def test_physical_receipt_conversion_and_movement_units(db, stock_unit, weight, physical, received):
    ingredient = await db.get(Ingredient, 101)
    ingredient.unit, ingredient.average_weight_per_unit = stock_unit, weight
    result = await owner(InventoryReceiptService, db).receive_inventory(
        ingredient_id=101, quantity=Decimal(physical), unit="g", delivery_date=DAY,
        spoilage_expected_date=DAY, total_received=Decimal(physical))
    assert result["received_quantity"] == received
    moves = await owner(InventoryQueryService, db).get_stock_movements(DAY, DAY)
    assert moves[0]["quantity"] == float(received)
    assert moves[0]["unit"] == stock_unit
    assert (await owner(InventoryQueryService, db).get_lot_info(result["lot_id"]))["supplier"] is None


@pytest.mark.asyncio
async def test_count_addition_fifo_removal_read_views_and_tenant_isolation(db):
    inventory, lot = await stocked(db, 4)
    await db.commit()
    adjust = owner(InventoryAdjustmentService, db)
    assert (await adjust.set_inventory_current_stock(inventory.inventory_id, 7, lot.lot_id))["success"]
    query = owner(InventoryQueryService, db)
    detail = await query.view_inventory_details(inventory.inventory_id)
    assert detail["packaging_breakdown"][0]["added_quantity"] == 3
    assert detail["packaging_breakdown"][0]["remaining_quantity"] == 7
    assert (await adjust.handle_inventory_adjustment(inventory.inventory_id, lot.lot_id, 2, "waste"))["success"]
    assert (await adjust.set_inventory_current_stock(inventory.inventory_id, 1))["success"]
    assert (await query.view_inventory())[0]["quantity_on_hand"] == 1
    assert len(await query.get_inventory_adjustment_log()) == 3
    assert len(await query.get_used_usage_logs(lot.lot_id)) == 1  # Count addition is excluded.
    assert len(await query.get_wasted_usage_logs(lot.lot_id)) == 1
    assert len(await query.get_ingredient_names()) == 2
    assert await owner(InventoryQueryService, db, 2).view_inventory() == []
    assert (await owner(InventoryAdjustmentService, db, 2).set_inventory_current_stock(inventory.inventory_id, 9))["success"] is False


@pytest.mark.asyncio
async def test_adjustment_failure_restores_stock_and_movements(db, monkeypatch):
    inventory, lot = await stocked(db, 4)
    ids = inventory.inventory_id, lot.lot_id
    await db.commit()
    adjust = owner(InventoryAdjustmentService, db)
    async def fail(**kwargs):
        raise RuntimeError("resolution failed")
    monkeypatch.setattr(adjust.discrepancy_service, "resolve_manual_inventory_review_flags", fail)
    result = await adjust.set_inventory_current_stock(ids[0], 10, ids[1])
    assert result["success"] is False
    assert await db.scalar(select(Inventory.quantity_on_hand)) == 4
    assert await db.scalar(select(func.count()).select_from(InventoryUsageLog)) == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("count", [-1, float("nan"), float("inf")])
async def test_invalid_counts_leave_stock_unchanged(db, count):
    inventory, _ = await stocked(db)
    result = await owner(InventoryAdjustmentService, db).set_inventory_current_stock(inventory.inventory_id, count)
    assert result["success"] is False
    assert await db.scalar(select(Inventory.quantity_on_hand)) == 2


@pytest.mark.asyncio
async def test_addition_cannot_write_to_unavailable_lot(db):
    inventory, lot = await stocked(db)
    lot.status = "expired"
    await db.flush()
    result = await owner(InventoryAdjustmentService, db).handle_inventory_adjustment(
        inventory.inventory_id, lot.lot_id, 1, "manual_addition")
    assert result["success"] is False
    assert "not available" in result["message"]
    assert await db.scalar(select(Inventory.quantity_on_hand)) == 2
    assert await db.scalar(select(func.count()).select_from(InventoryUsageLog)) == 0


@pytest.mark.asyncio
async def test_waste_identity_and_history_use_inventory_owner(db):
    inventory, lot = await stocked(db, 4)
    waste = owner(InventoryWasteService, db)
    first = await waste.create_waste_log(ingredient_id=101, quantity_wasted=500, unit="g", request_key="waste-1")
    assert await waste.create_waste_log(ingredient_id=101, quantity_wasted=500, unit="g", request_key="waste-1") == first
    assert await db.scalar(select(func.count()).select_from(WasteReport)) == 1
    assert inventory.quantity_on_hand == Decimal("3.5")
    assert len(await waste.get_waste_logs()) == 1
    with pytest.raises(ValueError, match="different values"):
        await waste.create_waste_log(ingredient_id=101, quantity_wasted=2, unit="kg", request_key="waste-1")


@pytest.mark.asyncio
async def test_menu_deduction_expands_recipe_and_replays_physical_movement(db):
    from app.db.models.menu_items_orm import MenuItem
    from app.db.models.menu_item_recipes_orm import MenuItemRecipe
    from app.db.models.recipes_orm import Recipe
    from app.db.models.recipe_ingredients_orm import RecipeIngredient
    inventory, lot = await stocked(db, 4)
    db.add_all([
        MenuItem(menu_item_id=501, restaurant_id=1, name="Tomato bowl", price=8),
        Recipe(recipe_id=601, restaurant_id=1, name="Tomato bowl"),
        MenuItemRecipe(menu_item_id=501, recipe_id=601, restaurant_id=1),
        RecipeIngredient(recipe_id=601, restaurant_id=1, reference_id=101,
            ingredient_type="ingredient", quantity_used=500, unit="g"),
    ])
    await db.flush()
    deduction = InventoryDeductionHelper(db, 1, "full", 7)
    assert (await deduction.deduct_for_menu_items([], 1))["skipped"] == "no_items"
    assert (await deduction.deduct_for_menu_items([{"menu_item_id": 999, "quantity": 1}], 1))["skipped"] == "no_usage"
    items = [{"menu_item_id": 501, "quantity": 2}]
    result = await deduction.deduct_for_menu_items(items, 1, "order", business_date=date.today())
    assert result["failures"] == []
    assert result["deducted_items"][0]["quantity_deducted"] == 1
    assert inventory.quantity_on_hand == 3
    assert (await deduction.deduct_for_menu_items(items, 1, "order", business_date=date.today()))["deducted_items"] == []
    assert await db.scalar(select(func.count()).select_from(InventoryUsageLog)) == 1


@pytest.mark.asyncio
async def test_count_removes_fifo_across_lots_and_preserves_receipts(db):
    await owner(PurchaseOrderReceivingService, db).add_inventory_from_lots(201, 2, date.today() - timedelta(days=1))
    await owner(PurchaseOrderReceivingService, db).add_inventory_from_lots(201, 3, date.today())
    inventory = (await db.scalars(select(Inventory))).one()
    lots = (await db.scalars(select(InventoryLot).order_by(InventoryLot.delivery_date))).all()
    result = await owner(InventoryAdjustmentService, db).set_inventory_current_stock(inventory.inventory_id, Decimal("0.000001"))
    assert result["success"] is True
    logs = (await db.scalars(select(InventoryUsageLog))).all()
    assert remaining_quantity(lots[0], logs[:1]) == 0
    assert remaining_quantity(lots[1], logs[1:]) == Decimal("0.000001")
    assert [lot.quantity for lot in lots] == [2, 3]
    assert inventory.quantity_on_hand == Decimal("0.000001")


@pytest.mark.asyncio
async def test_count_rejects_incompatible_lot_units_without_writes(db):
    inventory, lot = await stocked(db)
    lot.unit = "liter"
    await db.flush()
    result = await owner(InventoryAdjustmentService, db).set_inventory_current_stock(inventory.inventory_id, 3)
    assert result["success"] is False
    assert await db.scalar(select(Inventory.quantity_on_hand)) == 2
    assert await db.scalar(select(func.count()).select_from(InventoryUsageLog)) == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("ingredient_id,unit,qty,error", [(999, "kg", 1, "not found"),
    (103, "kg", 1, "not found"), (101, "kg", 0, "positive"),
    (101, "kg", Decimal("0.0000004"), "six-decimal"), (101, "g", 1, "average_weight")])
async def test_normalized_receipt_rejects_invalid_inputs(db, ingredient_id, unit, qty, error):
    if error == "average_weight":
        (await db.get(Ingredient, 101)).unit = "count"
        await db.flush()
    with pytest.raises(ValueError, match=error):
        await owner(InventoryReceiptService, db).receive_inventory(ingredient_id=ingredient_id,
            quantity=Decimal(qty), unit=unit, delivery_date=date.today(),
            spoilage_expected_date=date.today(), total_received=Decimal(qty))
    assert await db.scalar(select(func.count()).select_from(InventoryLot)) == 0
