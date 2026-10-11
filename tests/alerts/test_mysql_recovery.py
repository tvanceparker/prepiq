"""Current locking reads and repair serialization under REPEATABLE READ."""

import asyncio
from decimal import Decimal
import pytest
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import async_sessionmaker
from tests.food_waste.test_mysql_concurrency import mysql_engine
from tests.alerts.helpers import alert, sale, stock, discrepancy
from app.db.models.restaurants_orm import Restaurant
from app.db.models.ingredients_orm import Ingredient
from app.db.models.menu_items_orm import MenuItem
from app.db.models.alerts_orm import Alert
from app.db.models.sales_orm import Sales
from app.db.models.inventory_orm import Inventory
from app.db.models.inventory_usage_log_orm import InventoryUsageLog
from app.db.models.activity_logs_orm import ActivityLog
from app.db.models.inventory_deduction_discrepancies_orm import (
    InventoryDeductionDiscrepancy,
)
from app.services.alerts.state_service import AlertStateService
from app.services.alerts.recovery_service import AlertRecoveryService
from app.services.inventory.adjustment_service import InventoryAdjustmentService

__all__ = ["mysql_engine"]
pytestmark = pytest.mark.mysql


async def seed(sessions, *, inventory=False):
    async with sessions() as db:
        db.add_all(
            [
                Restaurant(restaurant_id=1, name="Main", timezone="America/Boise"),
                Ingredient(
                    ingredient_id=101, restaurant_id=1, name="Tomato", unit="kg"
                ),
                MenuItem(menu_item_id=11, restaurant_id=1, name="Burger", price=10),
            ]
        )
        await db.flush()
        if inventory:
            await stock(db)
            notification = await alert(
                db,
                "Inventory:DeductionFailed",
                meta={"ingredient_id": 101, "unit": "kg"},
            )
            await discrepancy(db, notification.alert_id)
        else:
            recorded = await sale(db)
            notification = await alert(
                db, "DataQuality:QuantityOutlier", meta={"sale_id": recorded.sale_id}
            )
        await db.commit()
        return notification.alert_id


def session_factory(engine):
    return async_sessionmaker(
        engine.execution_options(isolation_level="REPEATABLE READ"),
        expire_on_commit=False,
    )


@pytest.mark.asyncio
async def test_stale_acknowledgment_cannot_reopen_a_committed_resolution(mysql_engine):
    sessions = session_factory(mysql_engine)
    identity = await seed(sessions, inventory=True)
    async with sessions() as acknowledging, sessions() as resolving:
        old = await acknowledging.scalar(
            select(Alert).where(Alert.alert_id == identity)
        )
        assert old.status == "Active"
        closed = await AlertStateService(resolving, 1).resolve_alert(identity)
        await resolving.commit()
        result = await AlertStateService(acknowledging, 1).acknowledge_alert(identity)
        assert (
            result["status"] == "Resolved"
            and result["date_resolved"] == closed["date_resolved"]
        )
        await acknowledging.commit()
    async with sessions() as db:
        assert (
            await db.scalar(select(InventoryDeductionDiscrepancy.status)) == "Resolved"
        )
        assert await db.scalar(select(func.count()).select_from(ActivityLog)) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("inventory", [False, True])
async def test_simultaneous_repairs_apply_one_edit_even_from_older_identity_maps(
    mysql_engine, inventory
):
    sessions = session_factory(mysql_engine)
    identity = await seed(sessions, inventory=inventory)
    ready = asyncio.Barrier(2)

    async def repair(quantity):
        async with sessions() as db:
            original = await db.scalar(select(Alert).where(Alert.alert_id == identity))
            assert original.status == "Active"
            await ready.wait()
            key = "target_quantity_on_hand" if inventory else "quantity_sold"
            result = await AlertRecoveryService(db, 1).fix_alert(
                identity, {key: quantity}
            )
            await db.commit()
            return result

    assert await asyncio.wait_for(asyncio.gather(repair(8), repair(9)), timeout=20) == [
        True,
        True,
    ]
    async with sessions() as db:
        assert await db.scalar(select(Alert.status)) == "Resolved"
        target = Inventory.quantity_on_hand if inventory else Sales.quantity_sold
        assert await db.scalar(select(target)) in {8, 9}
        if inventory:
            assert (
                await db.scalar(select(func.count()).select_from(InventoryUsageLog))
                == 1
            )
            assert (
                await db.scalar(select(InventoryDeductionDiscrepancy.status))
                == "Resolved"
            )
        assert await db.scalar(select(func.count()).select_from(ActivityLog)) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("payload", [{"target_quantity_on_hand": 9}, {}])
async def test_recovery_observes_count_resolution_committed_after_its_snapshot(
    mysql_engine,
    payload,
):
    sessions = session_factory(mysql_engine)
    identity = await seed(sessions, inventory=True)
    async with sessions() as repairing, sessions() as counting:
        original = await repairing.scalar(
            select(Alert).where(Alert.alert_id == identity)
        )
        assert original.status == "Active"
        result = await InventoryAdjustmentService(
            counting, 1, "full", None
        ).set_inventory_current_stock(10, Decimal("7"))
        assert result["success"], result
        await counting.commit()
        assert await AlertRecoveryService(repairing, 1).fix_alert(identity, payload)
        await repairing.commit()
    async with sessions() as db:
        assert await db.scalar(select(Inventory.quantity_on_hand)) == 7
        assert await db.scalar(select(func.count()).select_from(InventoryUsageLog)) == 1


@pytest.mark.asyncio
async def test_count_and_acknowledgment_share_lock_order_and_finish_resolved(
    mysql_engine,
):
    sessions = session_factory(mysql_engine)
    identity = await seed(sessions, inventory=True)
    ready = asyncio.Barrier(2)

    async def acknowledge():
        async with sessions() as db:
            await db.execute(select(Alert))
            await ready.wait()
            await AlertStateService(db, 1).acknowledge_alert(identity)
            await db.commit()

    async def count():
        async with sessions() as db:
            await db.execute(select(Alert))
            await ready.wait()
            result = await InventoryAdjustmentService(
                db, 1, "full", None
            ).set_inventory_current_stock(10, Decimal("9"))
            assert result["success"], result
            await db.commit()

    await asyncio.wait_for(asyncio.gather(acknowledge(), count()), timeout=20)
    async with sessions() as db:
        assert await db.scalar(select(Alert.status)) == "Resolved"
        assert (
            await db.scalar(select(InventoryDeductionDiscrepancy.status)) == "Resolved"
        )


@pytest.mark.asyncio
async def test_low_stock_resolution_finds_alert_created_after_earlier_snapshot(
    mysql_engine,
):
    sessions = session_factory(mysql_engine)
    async with sessions() as closing, sessions() as recording:
        assert (await closing.scalars(select(Alert))).all() == []
        created = await AlertStateService(recording, 1).create_alert(
            "LowStock", "Stock is low", "warning", meta={"ingredient_id": 101}
        )
        await recording.commit()
        assert await AlertStateService(closing, 1).resolve_low_stock_alerts(101) == 1
        await closing.commit()
    async with sessions() as db:
        row = await db.get(Alert, created["alert_id"])
        assert row.status == "Resolved" and row.date_resolved is not None


@pytest.mark.asyncio
@pytest.mark.parametrize("changes", [{"ingredient_id": 103}, {"unit": "g"}])
async def test_changed_inventory_target_metadata_cannot_apply_a_stale_count(
    mysql_engine, changes
):
    sessions = session_factory(mysql_engine)
    identity = await seed(sessions, inventory=True)
    async with sessions() as repairing, sessions() as updating:
        original = await repairing.scalar(
            select(Alert).where(Alert.alert_id == identity)
        )
        assert original.meta == {"ingredient_id": 101, "unit": "kg"}
        await AlertStateService(updating, 1).refresh_open_alert(
            identity, message="Updated target", meta={**original.meta, **changes}
        )
        await updating.commit()
        assert (
            await AlertRecoveryService(repairing, 1).fix_alert(
                identity, {"target_quantity_on_hand": 9}
            )
            is False
        )
        await repairing.commit()
    async with sessions() as db:
        assert await db.scalar(select(Inventory.quantity_on_hand)) == 4
        assert await db.scalar(select(func.count()).select_from(InventoryUsageLog)) == 0
        assert await db.scalar(select(Alert.status)) == "Active"
