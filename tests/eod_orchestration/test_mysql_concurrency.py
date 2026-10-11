"""EOD serialization and expiry reconciliation on the production database dialect."""

import asyncio
from decimal import Decimal

import pytest
from fastapi import HTTPException
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import async_sessionmaker

from tests.food_waste.test_mysql_concurrency import mysql_engine  # noqa: F401
from tests.eod_orchestration.test_checkpoints import DAY, configure, seed
from app.db.models.ingredients_orm import Ingredient
from app.db.models.ingredient_supplier_orm import IngredientSupplier
from app.db.models.supplier_orm import Supplier
from app.db.models.eod_run_ledger_orm import EODRunLedger
from app.db.models.inventory_orm import Inventory
from app.db.models.inventory_lot_orm import InventoryLot
from app.db.models.inventory_usage_log_orm import InventoryUsageLog
from app.db.models.purchase_orders_orm import PurchaseOrder
from app.services.eod.service import EODService
from app.services.inventory.expiry_service import InventoryExpiryService
from app.services.inventory.consumption_service import InventoryConsumption

__all__ = ["mysql_engine"]

pytestmark = pytest.mark.mysql


@pytest.mark.asyncio
async def test_competing_eod_cannot_enter_after_stock_checkpoint(mysql_engine):
    sessions = async_sessionmaker(mysql_engine, expire_on_commit=False)
    async with sessions() as db:
        db.add_all(
            [
                Ingredient(
                    ingredient_id=101, restaurant_id=1, name="Tomato", unit="kg"
                ),
                Ingredient(
                    ingredient_id=103, restaurant_id=2, name="Tomato", unit="kg"
                ),
                Supplier(supplier_id=301, restaurant_id=1, name="Produce"),
                IngredientSupplier(
                    ingredient_supplier_id=201,
                    restaurant_id=1,
                    ingredient_id=101,
                    supplier_id=301,
                    unit="kg",
                    cost_per_unit=3.5,
                    lead_time_days=3,
                ),
            ]
        )
        await seed(db)
    reached_forecast, release = asyncio.Event(), asyncio.Event()
    async with sessions() as first, sessions() as second:
        service = configure(EODService(first, 1, "full"))
        original = service.forecasts.generate_forecast

        async def pause(*args):
            reached_forecast.set()
            await release.wait()
            return await original(*args)

        service.forecasts.generate_forecast = pause
        task = asyncio.create_task(service.finalize_end_of_day_summary(DAY))
        try:
            await asyncio.wait_for(reached_forecast.wait(), 10)
            assert (
                await second.scalar(
                    select(Inventory.quantity_on_hand).where(
                        Inventory.inventory_id == 401
                    )
                )
                == 8
            )
            assert await second.scalar(select(EODRunLedger.running)) is True
            with pytest.raises(HTTPException) as failure:
                await EODService(second, 1, "full").finalize_end_of_day_summary(DAY)
            assert failure.value.status_code == 409
        finally:
            release.set()
            await asyncio.wait_for(task, 10)
    async with sessions() as db:
        # Released connection lock permits a new service to replay the completed date.
        await EODService(db, 1, "full").finalize_end_of_day_summary(DAY)
        assert await db.scalar(select(func.count()).select_from(PurchaseOrder)) == 1
        assert await db.scalar(select(func.count()).select_from(InventoryUsageLog)) == 2
        assert (
            await db.scalar(
                select(Inventory.quantity_on_hand).where(Inventory.inventory_id == 401)
            )
            == 8
        )


@pytest.mark.asyncio
async def test_expiry_locks_read_movements_newer_than_transaction_snapshot(
    mysql_engine,
):
    sessions = async_sessionmaker(
        mysql_engine.execution_options(isolation_level="REPEATABLE READ"),
        expire_on_commit=False,
    )
    async with sessions() as db:
        db.add_all(
            [
                Inventory(
                    inventory_id=1,
                    restaurant_id=1,
                    ingredient_id=1,
                    unit="kg",
                    quantity_on_hand=10,
                ),
                InventoryLot(
                    lot_id=1,
                    inventory_id=1,
                    restaurant_id=1,
                    ingredient_id=1,
                    quantity=10,
                    total_received=10,
                    unit="kg",
                    delivery_date=DAY,
                    spoilage_expected_date=DAY,
                    status="available",
                ),
            ]
        )
        await db.commit()
    async with sessions() as expiring, sessions() as selling:
        await expiring.execute(select(InventoryUsageLog))
        await InventoryConsumption(selling, 1).consume(
            item_kind="ingredient",
            item_id=1,
            quantity=Decimal("3"),
            unit="kg",
            reference_type="eod_sales",
            reference_id=20261011,
            business_date=DAY,
        )
        await selling.commit()
        await InventoryExpiryService(expiring, 1).write_off_expired_lots(DAY)
        await expiring.commit()
    async with sessions() as db:
        assert await db.scalar(select(Inventory.quantity_on_hand)) == 0
        spoiled = await db.scalar(
            select(InventoryUsageLog.used_quantity).where(
                InventoryUsageLog.usage_type == "spoilage"
            )
        )
        assert spoiled == 7
        await InventoryExpiryService(db, 1).write_off_expired_lots(DAY)
        await db.commit()
        assert await db.scalar(select(func.count()).select_from(InventoryUsageLog)) == 2
