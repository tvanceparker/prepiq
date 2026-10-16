"""Real persistence checks for each purchasing workflow and its failure boundaries."""
from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from app.db.models.inventory_lot_orm import InventoryLot
from app.db.models.purchase_order_items_orm import PurchaseOrderItem
from app.db.models.purchase_orders_orm import PurchaseOrder
from app.schemas.purchasing.purchasing_dto import PurchaseOrderDTO
from app.services.purchasing.suggestion_order_service import SuggestionOrderService
from app.services.purchasing.order_service import PurchaseOrderService
from app.services.purchasing.notes import parse_purchase_order_notes
from tests.purchasing.helpers import DAY, draft, item



@pytest.mark.asyncio
async def test_create_order_preserves_packs_notes_context_and_total(service, db):
    result = await draft(service, items=[item(), item(ingredient_id=102, ingredient_supplier_id=202,
                       quantity_ordered=2, unit_price=5)], notes=" Operator note ",
                       system_note="[EOD_AUTO run_date=2026-04-05 supplier_id=301]",
                       review_context={"source_type": "suggestion", "explanation_items": []})
    assert result == {"order_id": result["order_id"], "total_order_price": 24.0, "status": "cart"}
    order = await db.get(PurchaseOrder, result["order_id"])
    assert order.restaurant_id == 1
    assert order.order_date == DAY
    assert order.total_order_price == Decimal("24.00")
    assert parse_purchase_order_notes(order.notes) == {
        "user_note": "Operator note", "system_note": "[EOD_AUTO run_date=2026-04-05 supplier_id=301]",
        "review_context": {"source_type": "suggestion", "explanation_items": []},
    }
    items = (await db.scalars(select(PurchaseOrderItem))).all()
    assert [(i.restaurant_id, i.pack_quantity, i.pack_count) for i in items] == [(1, 2, 2), (1, 2, 2)]


@pytest.mark.asyncio
async def test_totals_use_persisted_line_precision(service):
    fractional = await draft(service, items=[item(quantity_ordered=0.125)])
    detail = await service.get_purchase_order_detail(fractional["order_id"])
    assert fractional["total_order_price"] == detail["items"][0]["total_item_price"] == 0.44
    pennies = await draft(service, items=[item(quantity_ordered=1, unit_price=0.1),
                                         item(quantity_ordered=1, unit_price=0.2)])
    assert pennies["total_order_price"] == 0.3


@pytest.mark.asyncio
async def test_suggestions_create_multiple_drafts_with_shared_transaction(db):
    inventory = SuggestionOrderService(db, 1, "full", 7)
    suggestions = [
        {**item(), "supplier_id": 301, "quantity_to_order": 4, "packs_to_order": 2,
         "expected_delivery_date": "2026-04-08"},
        {**item(ingredient_id=102, ingredient_supplier_id=None), "supplier_id": None,
         "quantity_to_order": 2, "packs_to_order": 1, "expected_delivery_date": None},
    ]
    created = await inventory.create_purchase_orders_from_suggestions(suggestions, notes="Reviewed")
    assert len(created) == 2
    orders = await inventory.purchase_order_service.get_purchase_orders()
    assert {order["supplier_id"] for order in orders} == {301, None}
    for order in orders:
        assert order["status"] == "cart"
        assert order["notes"] == "Reviewed"
        assert order["review_context"]["source_type"] == "suggestion"
        assert order["items"][0]["pack_count"] in {1, 2}
    assert await db.scalar(select(func.count()).select_from(InventoryLot)) == 0
    await db.rollback()
    assert await db.scalar(select(func.count()).select_from(PurchaseOrder)) == 0


@pytest.mark.asyncio
async def test_empty_order_and_unspecified_supplier(service):
    result = await draft(service, supplier_id=None, items=[], expected_delivery_date=None)
    detail = await service.get_purchase_order_detail(result["order_id"])
    assert detail["supplier_name"] == "Unspecified supplier"
    assert detail["items"] == []
    assert detail["total_order_price"] == 0
    assert detail["expected_delivery_stale"] is False
    PurchaseOrderDTO.model_validate(detail)


@pytest.mark.asyncio
async def test_list_and_detail_share_validated_response_and_filters(service):
    stale = await draft(service, expected_delivery_date=DAY - timedelta(days=1))
    await draft(service, supplier_id=None, items=[])
    detail = await service.get_purchase_order_detail(stale["order_id"])
    rows = await service.get_purchase_orders(status="cart", supplier_id=301)
    assert rows == [detail]
    assert detail["supplier_name"] == "Produce Co"
    assert detail["items"][0]["ingredient_name"] == "Tomato"
    assert detail["items"][0]["quantity_received"] is None
    assert detail["expected_delivery_stale"] is True
    assert detail["expected_delivery_status_message"]
    PurchaseOrderDTO.model_validate(detail)
    assert await service.get_purchase_orders(status="cancelled") == []
    assert await service.get_purchase_order_detail(9999) is None


@pytest.mark.asyncio
@pytest.mark.parametrize("received,expected_variance,status", [(4, 0, "matched"), (3, -1, "short"), (5, 1, "over")])
async def test_received_quantity_and_variance_reads(service, db, received, expected_variance, status):
    created = await draft(service)
    order_id = created["order_id"]
    await service.purchase_order_repo.update(order_id, {"status": "delivered", "actual_delivery_date": DAY})
    row = (await db.scalars(select(PurchaseOrderItem))).one()
    await service.purchase_order_item_repo.update(row.order_item_id, {"quantity_received": received})
    detail = await service.get_purchase_order_detail(order_id)
    assert detail["items"][0]["quantity_received"] == received
    assert detail["items"][0]["variance_quantity"] == expected_variance
    assert detail["items"][0]["variance_status"] == status


@pytest.mark.asyncio
async def test_legacy_receipt_reads_lot_quantity(service, db):
    created = await draft(service)
    await service.purchase_order_repo.update(created["order_id"], {"status": "delivered"})
    row = (await db.scalars(select(PurchaseOrderItem))).one()
    db.add(InventoryLot(restaurant_id=1, inventory_id=999, ingredient_id=101, quantity=3,
                        total_received=3, unit="kg", delivery_date=DAY,
                        purchase_order_item_id=row.order_item_id))
    await db.flush()
    detail = await service.get_purchase_order_detail(created["order_id"])
    assert detail["items"][0]["ingredient_name"] == "Tomato"
    assert detail["items"][0]["quantity_received"] == 3
    assert detail["items"][0]["variance_status"] == "short"
    assert detail["expected_delivery_stale"] is False


@pytest.mark.asyncio
async def test_delivered_without_receipt_evidence_keeps_unknown_quantity(service):
    created = await draft(service)
    await service.purchase_order_repo.update(created["order_id"], {"status": "delivered"})
    detail = await service.get_purchase_order_detail(created["order_id"])
    assert detail["items"][0]["quantity_received"] is None


@pytest.mark.asyncio
async def test_add_update_remove_rebuild_order_totals_and_keep_pack_fields(service, db):
    created = await draft(service)
    order_id = created["order_id"]
    added = await service.add_item_to_purchase_order(order_id, item(quantity_ordered=6, pack_count=3))
    assert added["order_total_price"] == 35
    added_row = await db.get(PurchaseOrderItem, added["order_item_id"])
    assert added_row.pack_count == 3
    updated = await service.update_purchase_order_item(order_id, added["order_item_id"], {
        "quantity_ordered": 2, "unit_price": 5, "unit": "kg", "ingredient_supplier_id": 201,
        "restaurant_id": 999, "order_id": 999, "total_item_price": 999,
    })
    assert updated == {
        "order_item_id": added["order_item_id"], "order_id": order_id, "ingredient_id": 101,
        "ingredient_supplier_id": 201, "quantity_ordered": 2, "unit": "kg", "unit_price": 5,
        "total_item_price": 10, "order_total_price": 24,
    }
    assert added_row.restaurant_id == 1
    removed = await service.remove_item_from_purchase_order(order_id, added["order_item_id"])
    assert removed == {"order_item_id": added["order_item_id"], "removed": True, "order_total_price": 14}
    remaining = (await db.scalars(select(PurchaseOrderItem))).one()
    final = await service.remove_item_from_purchase_order(order_id, remaining.order_item_id)
    assert final["order_total_price"] == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("updates,expected", [({}, 14), ({"unit_price": None}, 14), ({"quantity_ordered": 2}, 7), ({"unit_price": 2}, 8)])
async def test_partial_item_updates(service, db, updates, expected):
    created = await draft(service)
    row = (await db.scalars(select(PurchaseOrderItem))).one()
    result = await service.update_purchase_order_item(created["order_id"], row.order_item_id, updates)
    assert result["total_item_price"] == expected
    assert result["order_total_price"] == expected


@pytest.mark.asyncio
async def test_delete_draft_cascades_items(service, db):
    created = await draft(service)
    result = await service.delete_purchase_order(created["order_id"])
    assert result["deleted"] is True
    assert result["status_before_delete"] == "cart"
    assert await db.scalar(select(func.count()).select_from(PurchaseOrderItem)) == 0
    assert await service.get_purchase_order_detail(created["order_id"]) is None


@pytest.mark.asyncio
@pytest.mark.parametrize("status", ["pending", "delivered", "cancelled"])
@pytest.mark.parametrize("operation", ["add", "update", "remove", "delete"])
async def test_all_draft_mutations_reject_non_drafts(service, db, status, operation):
    created = await draft(service)
    order_id = created["order_id"]
    row = (await db.scalars(select(PurchaseOrderItem))).one()
    await service.purchase_order_repo.update(order_id, {"status": status})
    actions = {
        "add": lambda: service.add_item_to_purchase_order(order_id, item()),
        "update": lambda: service.update_purchase_order_item(order_id, row.order_item_id, {"unit_price": 99}),
        "remove": lambda: service.remove_item_from_purchase_order(order_id, row.order_item_id),
        "delete": lambda: service.delete_purchase_order(order_id),
    }
    with pytest.raises(ValueError, match="only draft purchase orders can be modified"):
        await actions[operation]()
    detail = await service.get_purchase_order_detail(order_id)
    assert detail["total_order_price"] == 14
    assert len(detail["items"]) == 1


@pytest.mark.asyncio
async def test_missing_orders_and_items(service):
    assert await service.update_purchase_order_item(999, 999, {}) is None
    for action in [lambda: service.add_item_to_purchase_order(999, item()),
                   lambda: service.remove_item_from_purchase_order(999, 999),
                   lambda: service.delete_purchase_order(999),
                   lambda: service.update_purchase_order_status(999, "pending")]:
        with pytest.raises(ValueError, match="Purchase order 999 not found"):
            await action()
    created = await draft(service)
    assert await service.update_purchase_order_item(created["order_id"], 999, {}) is None
    with pytest.raises(ValueError, match="item 999 not found for order"):
        await service.remove_item_from_purchase_order(created["order_id"], 999)


@pytest.mark.asyncio
async def test_orders_and_items_are_tenant_and_parent_scoped(service, db):
    own = await draft(service)
    other = PurchaseOrderService(db, 2, "full", 8)
    foreign = await draft(other, supplier_id=302, items=[item(ingredient_id=103, ingredient_supplier_id=203)])
    another = await draft(service)
    foreign_item = (await db.scalars(select(PurchaseOrderItem).where(PurchaseOrderItem.order_id == foreign["order_id"]))).one()
    wrong_parent_item = (await db.scalars(select(PurchaseOrderItem).where(PurchaseOrderItem.order_id == another["order_id"]))).one()
    assert await service.get_purchase_order_detail(foreign["order_id"]) is None
    assert {r["order_id"] for r in await service.get_purchase_orders()} == {own["order_id"], another["order_id"]}
    assert await service.update_purchase_order_item(foreign["order_id"], foreign_item.order_item_id, {}) is None
    for row in [foreign_item, wrong_parent_item]:
        assert await service.update_purchase_order_item(own["order_id"], row.order_item_id, {"unit_price": 99}) is None
        with pytest.raises(ValueError, match="not found for order"):
            await service.remove_item_from_purchase_order(own["order_id"], row.order_item_id)
    for action in [lambda: service.add_item_to_purchase_order(foreign["order_id"], item()),
                   lambda: service.delete_purchase_order(foreign["order_id"]),
                   lambda: service.update_purchase_order_status(foreign["order_id"], "cancelled")]:
        with pytest.raises(ValueError, match="not found"):
            await action()
    assert (await other.get_purchase_order_detail(foreign["order_id"]))["total_order_price"] == 14


@pytest.mark.asyncio
@pytest.mark.parametrize("eta,expected_refreshed", [(None, True), (DAY - timedelta(days=1), True), (DAY, False), (DAY + timedelta(days=5), False)])
async def test_submit_refreshes_only_missing_or_stale_eta(service, eta, expected_refreshed):
    created = await draft(service, expected_delivery_date=eta, items=[item(), item(ingredient_id=102, ingredient_supplier_id=202)])
    result = await service.update_purchase_order_status(created["order_id"], "pending")
    assert result["expected_delivery_refreshed"] is expected_refreshed
    assert result["expected_delivery_date"] == (DAY + timedelta(days=3) if expected_refreshed else eta)


@pytest.mark.asyncio
@pytest.mark.parametrize("items,expected_eta", [([], None), ([item(ingredient_supplier_id=None)], DAY), ([item(ingredient_supplier_id=999)], DAY)])
async def test_submit_without_usable_supplier_lead_times(service, db, items, expected_eta):
    # A removed mapping is historical data; new drafts reject unknown references.
    historical_mapping = any(entry.get("ingredient_supplier_id") == 999 for entry in items)
    valid_items = [{**entry, "ingredient_supplier_id": None} if entry.get("ingredient_supplier_id") == 999 else entry for entry in items]
    created = await draft(service, expected_delivery_date=None, items=valid_items)
    if historical_mapping:
        row = (await db.scalars(select(PurchaseOrderItem))).one()
        row.ingredient_supplier_id = 999
        await db.flush()
    result = await service.update_purchase_order_status(created["order_id"], "pending")
    assert result["expected_delivery_date"] == expected_eta


@pytest.mark.asyncio
async def test_other_status_changes_do_not_refresh_eta_and_delivered_requires_receipt(service):
    created = await draft(service, expected_delivery_date=DAY - timedelta(days=1))
    result = await service.update_purchase_order_status(created["order_id"], "cancelled")
    assert result["expected_delivery_date"] == DAY - timedelta(days=1)
    assert result["expected_delivery_refreshed"] is False
    with pytest.raises(ValueError, match="requires receiving"):
        await service.update_purchase_order_status(created["order_id"], "delivered")
    assert (await service.get_purchase_order_detail(created["order_id"]))["status"] == "cancelled"


@pytest.mark.asyncio
async def test_create_joins_active_transaction_and_caller_can_rollback(service, db):
    await db.execute(select(PurchaseOrder))  # A prior read has already started a transaction.
    created = await draft(service)
    assert await service.get_purchase_order_detail(created["order_id"])
    await db.rollback()
    assert await db.scalar(select(func.count()).select_from(PurchaseOrder)) == 0
    assert await db.scalar(select(func.count()).select_from(PurchaseOrderItem)) == 0


@pytest.mark.asyncio
async def test_create_rolls_back_partial_order_on_item_failure(service, db):
    invalid = item()
    del invalid["unit"]
    with pytest.raises(KeyError, match="unit"):
        await draft(service, items=[item(), invalid])
    assert await db.scalar(select(func.count()).select_from(PurchaseOrder)) == 0
    assert await db.scalar(select(func.count()).select_from(PurchaseOrderItem)) == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("operation", ["add", "update", "remove"])
async def test_item_change_rolls_back_if_total_update_fails(service, db, monkeypatch, operation):
    created = await draft(service)
    order_id = created["order_id"]
    row = (await db.scalars(select(PurchaseOrderItem))).one()
    item_id = row.order_item_id
    await db.commit()

    async def fail_total(*args, **kwargs):
        raise RuntimeError("total update failed")

    monkeypatch.setattr(service.purchase_order_repo, "update", fail_total)
    actions = {
        "add": lambda: service.add_item_to_purchase_order(order_id, item()),
        "update": lambda: service.update_purchase_order_item(order_id, item_id, {"unit_price": 99}),
        "remove": lambda: service.remove_item_from_purchase_order(order_id, item_id),
    }
    with pytest.raises(RuntimeError, match="total update failed"):
        await actions[operation]()
    restored = (await db.scalars(select(PurchaseOrderItem))).one()
    assert restored.order_item_id == item_id
    assert restored.unit_price == Decimal("3.50")
    assert await db.scalar(select(PurchaseOrder.total_order_price)) == Decimal("14.00")
