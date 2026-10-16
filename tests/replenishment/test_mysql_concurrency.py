"""Current reads and ingredient locks protect policy and alert identities."""

import asyncio
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models.alerts_orm import Alert
from app.db.models.ingredients_orm import Ingredient
from app.repositories.catalog.ingredients_repo import IngredientRepository
from app.services.replenishment.engine import ReorderForecastEngine
from tests.food_waste.test_mysql_concurrency import mysql_engine

pytestmark = pytest.mark.mysql


@pytest.mark.asyncio
async def test_concurrent_low_stock_alerts_reuse_one_identity_after_older_snapshot(
    mysql_engine,
):
    sessions = async_sessionmaker(
        mysql_engine.execution_options(isolation_level="REPEATABLE READ"),
        expire_on_commit=False,
    )
    async with sessions() as seed:
        seed.add(Ingredient(ingredient_id=1, restaurant_id=1, name="Tomato", unit="kg"))
        await seed.commit()
    ready = asyncio.Barrier(2)

    async def warn():
        async with sessions() as db:
            await db.execute(select(Alert))
            await ready.wait()
            await ReorderForecastEngine(db, 1).create_low_stock_alert(
                1, Decimal("1"), Decimal("2")
            )
            await db.commit()

    await asyncio.wait_for(asyncio.gather(warn(), warn()), 15)
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(Alert)) == 1
        assert (await db.scalar(select(Alert))).meta["ingredient_id"] == 1


@pytest.mark.asyncio
async def test_bootstrap_preserves_manual_policy_committed_after_its_earlier_snapshot(
    mysql_engine,
):
    sessions = async_sessionmaker(
        mysql_engine.execution_options(isolation_level="REPEATABLE READ"),
        expire_on_commit=False,
    )
    async with sessions() as seed:
        seed.add(Ingredient(ingredient_id=1, restaurant_id=1, name="Tomato", unit="kg"))
        await seed.commit()
    async with sessions() as editing, sessions() as bootstrapping:
        await bootstrapping.execute(select(Ingredient))
        await IngredientRepository(editing, 1).update(
            1,
            {
                "policy_type": "stable_stocked",
                "policy_assignment_mode": "manual",
                "target_service_level": 0.99,
            },
            for_update=True,
        )
        engine = ReorderForecastEngine(bootstrapping, 1)
        entering_lock = asyncio.Event()
        original = engine.ingredient_repo.get_by_id

        async def read(pk, **kwargs):
            entering_lock.set()
            return await original(pk, **kwargs)

        engine.ingredient_repo.get_by_id = read
        task = asyncio.create_task(
            engine.policy_bootstrap.bootstrap_missing_policy_config(
                ingredient_forecast={1: {"unit": "kg", "daily_breakdown": []}},
                as_of_date=date(2026, 4, 20),
            )
        )
        try:
            await asyncio.wait_for(entering_lock.wait(), 5)
            assert not task.done()
            await editing.commit()
            result = await asyncio.wait_for(task, 15)
            assert result["updated_count"] == 0
            assert result["skipped_count"] == 1
            await bootstrapping.commit()
        finally:
            if not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
    async with sessions() as db:
        item = await db.get(Ingredient, 1)
        assert item.policy_assignment_mode == "manual"
        assert item.target_service_level == Decimal("0.9900")
