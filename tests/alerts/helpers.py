from datetime import date, datetime
from app.db.models.alerts_orm import Alert
from app.db.models.sales_orm import Sales
from app.db.models.inventory_orm import Inventory
from app.db.models.inventory_lot_orm import InventoryLot
from app.db.models.inventory_deduction_discrepancies_orm import (
    InventoryDeductionDiscrepancy,
)


async def alert(
    db,
    kind="Custom:Notice",
    *,
    tenant=1,
    meta=None,
    status="Active",
    severity="warning"
):
    row = Alert(
        restaurant_id=tenant,
        alert_type=kind,
        message="Source message",
        role="system",
        severity=severity,
        meta=meta,
        status=status,
        is_acknowledged=status == "Acknowledged",
    )
    db.add(row)
    await db.flush()
    return row


async def sale(db, *, tenant=1, item_id=11):
    row = Sales(
        restaurant_id=tenant,
        menu_item_id=item_id,
        quantity_sold=4,
        sales_channel=None,
        sale_timestamp=datetime(2026, 3, 4, 2),
        business_date=date(2026, 3, 3),
    )
    db.add(row)
    await db.flush()
    return row


async def stock(db):
    inventory = Inventory(
        inventory_id=10,
        restaurant_id=1,
        ingredient_id=101,
        quantity_on_hand=4,
        unit="kg",
    )
    lot = InventoryLot(
        lot_id=100,
        restaurant_id=1,
        inventory_id=10,
        ingredient_id=101,
        quantity=4,
        total_received=4,
        unit="kg",
        status="available",
        delivery_date=date(2026, 3, 1),
    )
    db.add_all([inventory, lot])
    await db.flush()
    return inventory, lot


async def discrepancy(db, alert_id, *, tenant=1):
    row = InventoryDeductionDiscrepancy(
        restaurant_id=tenant,
        alert_id=alert_id,
        message="Shortfall",
        item_kind="ingredient",
        ingredient_id=101,
        unit="kg",
        required_quantity=12,
        available_quantity=4,
        current_quantity_on_hand=4,
        shortfall_quantity=8,
    )
    db.add(row)
    await db.flush()
    return row
