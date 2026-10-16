"""Disposable-database checks for import conflicts, mapping and ingestion replay."""

import asyncio
from datetime import datetime
from unittest.mock import AsyncMock
import pytest
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import async_sessionmaker
from tests.food_waste.test_mysql_concurrency import mysql_engine
from app.db.models.menu_items_orm import MenuItem
from app.db.models.sales_orm import Sales
from app.db.models.orders_orm import Order
from app.db.models.pos_item_mappings_orm import POSItemMapping
from app.schemas.sales.sales_dto import EodSalesEntriesIn, SalesEntryIn
from app.schemas.sales.order_dto import OrderCreate, OrderItemCreate
from app.services.sales.import_service import SalesImportService
from app.services.sales.order_ingestion_service import OrderIngestionService
from app.services.integrations.mapping_service import POSMappingService
from app.schemas.integrations.pos_dto import POSItemMappingCreate
from fastapi import HTTPException

pytestmark = pytest.mark.mysql


async def seed_menu(engine):
    sessions = async_sessionmaker(
        engine.execution_options(isolation_level="REPEATABLE READ"),
        expire_on_commit=False,
    )
    async with sessions() as seed:
        from app.db.models.restaurants_orm import Restaurant

        seed.add(
            Restaurant(
                restaurant_id=1, name="Main", subscription_tier="basic", timezone="UTC"
            )
        )
        seed.add(
            MenuItem(
                menu_item_id=11,
                restaurant_id=1,
                name="Burger",
                price=10,
                is_active=True,
            )
        )
        await seed.commit()
    return sessions


@pytest.mark.asyncio
async def test_concurrent_imports_use_current_conflicts_after_older_snapshot(
    mysql_engine,
):
    sessions = await seed_menu(mysql_engine)
    ready = asyncio.Barrier(2)
    payload = EodSalesEntriesIn(
        sale_date="2026-04-20", entries=[SalesEntryIn(menu_item_id=11, quantity_sold=2)]
    )

    async def upload():
        async with sessions() as db:
            await db.execute(select(Sales))
            await ready.wait()
            try:
                service = SalesImportService(db, 1, "basic", None)
                service.log_activity = (
                    AsyncMock()
                )  # Activity tables are outside this concurrency fixture.
                await service.upload_sales_entries(payload)
                await db.commit()
                return "inserted"
            except HTTPException as exc:
                await db.rollback()
                assert exc.status_code == 409
                return "conflict"

    assert sorted(await asyncio.wait_for(asyncio.gather(upload(), upload()), 15)) == [
        "conflict",
        "inserted",
    ]
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(Sales)) == 1


@pytest.mark.asyncio
async def test_concurrent_external_ingestion_records_sales_once(mysql_engine):
    sessions = await seed_menu(mysql_engine)
    ready = asyncio.Barrier(2)
    order = OrderCreate(
        external_id="sq1",
        sales_channel="Delivery",
        subtotal=20,
        total=20,
        items=[OrderItemCreate(menu_item_id=11, quantity=2, unit_price=10)],
    )

    async def ingest():
        async with sessions() as db:
            await db.execute(select(Order))
            await ready.wait()
            result = await OrderIngestionService(db, 1, "basic", None).ingest_order(
                order, datetime(2026, 4, 20, 12), "square"
            )
            await db.commit()
            return result["status"]

    assert sorted(await asyncio.wait_for(asyncio.gather(ingest(), ingest()), 15)) == [
        "duplicate",
        "ingested",
    ]
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(Order)) == 1
        assert await db.scalar(select(func.count()).select_from(Sales)) == 1


@pytest.mark.asyncio
async def test_concurrent_mapping_upserts_keep_one_identity(mysql_engine):
    sessions = await seed_menu(mysql_engine)
    ready = asyncio.Barrier(2)
    payload = POSItemMappingCreate(
        external_item_id="sq1",
        pos_provider="square",
        menu_item_id=11,
        mapping_status="manual",
    )

    async def map_item():
        async with sessions() as db:
            await db.execute(select(POSItemMapping))
            await ready.wait()
            result = await POSMappingService(db, 1, "basic", None).create_mapping(
                payload
            )
            await db.commit()
            return result.mapping_id

    results = await asyncio.wait_for(asyncio.gather(map_item(), map_item()), 15)
    assert results[0] == results[1]
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(POSItemMapping)) == 1
