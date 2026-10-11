from datetime import date
from decimal import Decimal
import pytest
from sqlalchemy import select, func
from app.db.models.alerts_orm import Alert
from app.db.models.inventory_usage_log_orm import InventoryUsageLog
from app.services.alerts.recovery_service import AlertRecoveryService
from tests.alerts.helpers import alert, sale, stock, discrepancy


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "kind",
    [
        "DataQuality:NullOrZeroQuantity",
        "DataQuality:QuantityOutlier",
        "DataQuality:MissingChannel",
    ],
)
async def test_sales_repairs_preserve_dates_ignore_extra_fields_and_do_not_reapply(
    sales_db, kind
):
    db = sales_db
    recorded = await sale(db)
    notification = await alert(db, kind, meta={"sale_id": recorded.sale_id})
    await db.commit()
    service = AlertRecoveryService(db, 1)
    data = (
        {"quantity_sold": 8.0}
        if kind != "DataQuality:MissingChannel"
        else {"sales_channel": "  Delivery  "}
    )
    data.update(
        {"restaurant_id": 2, "menu_item_id": 21, "sale_timestamp": "2027-01-01"}
    )
    assert await service.fix_alert(str(notification.alert_id), data)
    assert recorded.restaurant_id == 1 and recorded.menu_item_id == 11
    assert recorded.business_date == date(2026, 3, 3)
    assert recorded.sale_timestamp.isoformat() == "2026-03-04T02:00:00"
    assert recorded.quantity_sold == (8 if kind != "DataQuality:MissingChannel" else 4)
    assert recorded.sales_channel == (
        "Delivery" if kind == "DataQuality:MissingChannel" else None
    )
    assert notification.status == "Resolved" and notification.date_resolved is not None
    # A changed retry payload must not rewrite an already completed repair.
    assert await service.fix_alert(
        notification.alert_id, {"quantity_sold": 99, "sales_channel": "Other"}
    )
    assert recorded.quantity_sold != 99 and recorded.sales_channel != "Other"
    await db.rollback()
    await db.refresh(recorded)
    await db.refresh(notification)
    assert recorded.quantity_sold == 4 and notification.status == "Active"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "kind,data",
    [
        ("DataQuality:NullOrZeroQuantity", {}),
        ("DataQuality:QuantityOutlier", {"quantity_sold": None}),
        ("DataQuality:QuantityOutlier", {"quantity_sold": -1}),
        ("DataQuality:QuantityOutlier", {"quantity_sold": 1.5}),
        ("DataQuality:QuantityOutlier", {"quantity_sold": float("nan")}),
        ("DataQuality:QuantityOutlier", {"quantity_sold": float("inf")}),
        ("DataQuality:MissingChannel", {}),
        ("DataQuality:MissingChannel", {"sales_channel": None}),
        ("DataQuality:MissingChannel", {"sales_channel": "  "}),
        ("DataQuality:MissingChannel", {"sales_channel": "x" * 51}),
    ],
)
async def test_invalid_sales_fix_keeps_original_sale_and_open_alert(
    sales_db, kind, data
):
    db = sales_db
    recorded = await sale(db)
    notification = await alert(db, kind, meta={"sale_id": recorded.sale_id})
    notification_id = notification.alert_id
    await db.commit()
    assert await AlertRecoveryService(db, 1).fix_alert(notification_id, data) is False
    await db.refresh(recorded)
    await db.refresh(notification)
    assert notification.status == "Active" and notification.date_resolved is None
    assert recorded.quantity_sold == 4 and recorded.sales_channel is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "bad_reference",
    [None, "abc", 999, 1.5, True, "foreign_sale", "foreign_item", "missing_item"],
)
async def test_repair_rejects_foreign_missing_and_malformed_sales_references(
    sales_db, bad_reference
):
    db = sales_db
    target = await sale(db, tenant=2, item_id=21)
    if bad_reference in ["foreign_item", "missing_item"]:
        target.restaurant_id = 1
        target.menu_item_id = 21 if bad_reference == "foreign_item" else 999
    sale_id = (
        target.sale_id
        if isinstance(bad_reference, str) and bad_reference.endswith(("sale", "item"))
        else bad_reference
    )
    notification = await alert(
        db, "DataQuality:QuantityOutlier", meta={"sale_id": sale_id}
    )
    notification_id = notification.alert_id
    await db.commit()
    assert (
        await AlertRecoveryService(db, 1).fix_alert(
            notification_id, {"quantity_sold": 9}
        )
        is False
    )
    await db.refresh(target)
    await db.refresh(notification)
    assert target.quantity_sold == 4 and notification.status == "Active"


@pytest.mark.asyncio
async def test_inventory_repair_reconciles_lots_and_linked_flags_with_unit_conversion(
    sales_db,
):
    db = sales_db
    inventory, lot = await stock(db)
    notification = await alert(
        db, "Inventory:DeductionFailed", meta={"ingredient_id": 101, "unit": "g"}
    )
    linked = await discrepancy(db, notification.alert_id)
    await db.commit()
    service = AlertRecoveryService(db, 1)
    assert await service.fix_alert(
        notification.alert_id, {"target_quantity_on_hand": 9000}
    )
    assert inventory.quantity_on_hand == Decimal("9") and lot.total_received == 4
    assert await db.scalar(select(InventoryUsageLog.used_quantity)) == Decimal("-5")
    assert linked.status == notification.status == "Resolved"
    assert linked.current_quantity_on_hand == 9 and linked.shortfall_quantity == 0
    assert notification.date_resolved is not None
    assert await service.fix_alert(
        notification.alert_id, {"target_quantity_on_hand": 20000}
    )
    assert inventory.quantity_on_hand == 9
    assert await db.scalar(select(func.count()).select_from(InventoryUsageLog)) == 1
    await db.rollback()
    await db.refresh(inventory)
    await db.refresh(notification)
    assert inventory.quantity_on_hand == 4 and notification.status == "Active"
    assert await db.scalar(select(func.count()).select_from(InventoryUsageLog)) == 0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "meta,data,available",
    [
        ({"ingredient_id": 101}, {}, True),
        ({"ingredient_id": 101}, {"target_quantity_on_hand": -1}, True),
        ({"ingredient_id": 101}, {"target_quantity_on_hand": float("nan")}, True),
        ({"ingredient_id": 101}, {"target_quantity_on_hand": float("inf")}, True),
        (
            {"ingredient_id": 101, "unit": "liters"},
            {"target_quantity_on_hand": 9},
            True,
        ),
        ({"ingredient_id": 101}, {"target_quantity_on_hand": 9}, False),
        ({"ingredient_id": 102}, {"target_quantity_on_hand": 9}, True),
        ({"ingredient_id": 103}, {"target_quantity_on_hand": 9}, True),
        ({"ingredient_id": 999}, {"target_quantity_on_hand": 9}, True),
        ({"ingredient_id": 101.5}, {"target_quantity_on_hand": 9}, True),
        ({"batch_recipe_id": 501}, {"target_quantity_on_hand": 9}, True),
        (
            {"ingredient_id": 101, "batch_recipe_id": 501},
            {"target_quantity_on_hand": 9},
            True,
        ),
        ([], {"target_quantity_on_hand": 9}, True),
    ],
)
async def test_inventory_repair_failure_leaves_stock_and_alert_unchanged(
    sales_db, meta, data, available
):
    db = sales_db
    inventory, lot = await stock(db)
    if not available:
        lot.status = "expired"
    notification = await alert(db, "Inventory:DeductionFailed", meta=meta)
    notification_id = notification.alert_id
    await db.commit()
    assert await AlertRecoveryService(db, 1).fix_alert(notification_id, data) is False
    await db.refresh(notification)
    await db.refresh(inventory)
    assert notification.status == "Active" and inventory.quantity_on_hand == 4
    assert await db.scalar(select(func.count()).select_from(InventoryUsageLog)) == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("inventory_repair", [False, True])
async def test_resolution_failure_rolls_back_domain_repair_and_keeps_session_usable(
    sales_db, monkeypatch, inventory_repair
):
    db = sales_db
    target = (await stock(db))[0] if inventory_repair else await sale(db)
    kind = (
        "Inventory:DeductionFailed"
        if inventory_repair
        else "DataQuality:QuantityOutlier"
    )
    meta = {"ingredient_id": 101} if inventory_repair else {"sale_id": target.sale_id}
    notification = await alert(db, kind, meta=meta)
    notification_id = notification.alert_id
    await db.commit()
    service = AlertRecoveryService(db, 1)

    # For inventory the count closes linked alerts itself; failure must undo that too.
    async def fail(_):
        raise RuntimeError("Resolution failed")

    monkeypatch.setattr(service.state, "resolve_alert", fail)
    data = {"target_quantity_on_hand": 9} if inventory_repair else {"quantity_sold": 9}
    with pytest.raises(RuntimeError):
        await service.fix_alert(notification_id, data)
    await db.refresh(target)
    await db.refresh(notification)
    assert (target.quantity_on_hand if inventory_repair else target.quantity_sold) == 4
    assert notification.status == "Active"
    assert await db.scalar(select(func.count()).select_from(InventoryUsageLog)) == 0
    await db.commit()


@pytest.mark.asyncio
async def test_missing_foreign_unsupported_and_malformed_alerts_are_not_repaired(
    sales_db,
):
    db = sales_db
    foreign = await alert(db, "DataQuality:MissingChannel", tenant=2)
    unsupported = await alert(db, "MissingSalesData")
    await db.commit()
    service = AlertRecoveryService(db, 1)
    for identity in [foreign.alert_id, unsupported.alert_id, 999, "abc", True, -1]:
        assert await service.fix_alert(identity, {"sales_channel": "Delivery"}) is False
    assert await service.fix_alert(unsupported.alert_id, None) is False
    assert (
        await db.scalar(
            select(func.count()).select_from(Alert).where(Alert.status == "Active")
        )
        == 2
    )
