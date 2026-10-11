"""Opt-in disposable-MySQL tests. Never point PREPIQ_TEST_MYSQL_URL at customer data.

This module creates/drops only its contract test tables in the provided test schema.
Normal tests use SQLite; CI supplies a disposable MySQL service for these cases. Tables are recreated per test.
"""
import asyncio
import os
from datetime import date
from decimal import Decimal
import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import MetaData, String, Text, ForeignKeyConstraint, select, func
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy.engine import make_url
from app.db.models.supplier_orm import Supplier
from app.db.models.alerts_orm import Alert
from app.db.models.restaurants_orm import Restaurant
from app.db.models.recipes_orm import Recipe
from app.db.models.recipe_ingredients_orm import RecipeIngredient
from app.services.catalog.recipe_service import RecipeService
from app.services.catalog.batch_recipe_service import BatchRecipeService
from app.db.models.ingredients_orm import Ingredient
from app.db.models.ingredient_supplier_orm import IngredientSupplier
from app.db.models.purchase_orders_orm import PurchaseOrder
from app.db.models.purchase_order_items_orm import PurchaseOrderItem
from app.db.models.batch_recipes_orm import BatchRecipe
from app.db.models.batch_recipe_ingredients_orm import BatchRecipeIngredient
from app.db.models.prep_schedule_orm import PrepSchedule
from app.services.purchasing.receiving_service import PurchaseOrderReceivingService
from app.services.purchasing.order_service import PurchaseOrderService
from app.services.prep.schedule_service import PrepScheduleService
from app.db.models.inventory_orm import Inventory
from app.db.models.inventory_lot_orm import InventoryLot
from app.db.models.inventory_usage_log_orm import InventoryUsageLog
from app.services.inventory.consumption_service import InventoryConsumption
from app.services.inventory.adjustment_service import InventoryAdjustmentService
from app.utils.job_lock import job_lock
from app.db.models.menu_items_orm import MenuItem
from app.db.models.orders_orm import Order
from app.db.models.order_items_orm import OrderItem
from app.db.models.order_item_modifiers_orm import OrderItemModifier
from app.db.models.sales_orm import Sales
from app.db.models.pos_item_mappings_orm import POSItemMapping
from app.db.models.pos_merchant_mappings_orm import POSMerchantMapping

from app.db.models.eod_run_ledger_orm import EODRunLedger
from app.db.models.forecast_run_ledger_orm import ForecastRunLedger
from app.db.models.eod_purchase_order_suggestion_orm import EODPurchaseOrderSuggestion
from app.db.models.menu_item_recipes_orm import MenuItemRecipe
from app.db.models.inventory_deduction_discrepancies_orm import InventoryDeductionDiscrepancy

from app.db.models.employees_orm import Employee
from app.db.models.roles_orm import Role
from app.db.models.permissions_orm import Permission
from app.db.models.role_permissions_orm import RolePermission
from app.db.models.activity_logs_orm import ActivityLog

from app.db.models.menu_item_batch_usage_orm import MenuItemBatchUsage
from app.db.models.forecasts_orm import Forecast
from app.db.models.forecast_breakdown_orm import ForecastBreakdown
from app.db.models.daily_forecast_accuracy_orm import DailyForecastAccuracy
from app.db.models.scheduled_shifts_orm import ScheduledShift
from app.db.models.clock_events_orm import ClockEvent

pytestmark = pytest.mark.mysql


@pytest.mark.asyncio
async def test_count_uses_movements_committed_after_earlier_snapshot(mysql_engine):
    sessions = async_sessionmaker(mysql_engine.execution_options(isolation_level="REPEATABLE READ"), expire_on_commit=False)
    day = date(2026, 10, 5)
    async with sessions() as seed:
        seed.add(Inventory(inventory_id=1, restaurant_id=1, ingredient_id=1, quantity_on_hand=10, unit="kg"))
        seed.add(InventoryLot(lot_id=1, inventory_id=1, restaurant_id=1, ingredient_id=1,
            quantity=10, total_received=10, unit="kg", delivery_date=day, status="available"))
        await seed.commit()
    async with sessions() as counting, sessions() as consuming:
        await counting.execute(select(InventoryUsageLog))
        await InventoryConsumption(consuming, 1).consume(item_kind="ingredient", item_id=1,
            quantity=Decimal("3"), unit="kg", reference_type="eod_sales", reference_id=20261005, business_date=day)
        await consuming.commit()
        adjustment = InventoryAdjustmentService(counting, 1, "full", None)
        # Discrepancy queries use unrelated tables; this test isolates locked stock reconciliation.
        from unittest.mock import AsyncMock
        adjustment.discrepancy_service.resolve_manual_inventory_review_flags = AsyncMock(return_value=0)
        result = await adjustment.set_inventory_current_stock(1, Decimal("7"))
        assert result["success"] is True
        assert result["previous_quantity_on_hand"] == 7
        await counting.commit()
    async with sessions() as db:
        assert await db.scalar(select(Inventory.quantity_on_hand)) == Decimal("7")
        assert await db.scalar(select(func.count()).select_from(InventoryUsageLog)) == 1
        assert await db.scalar(select(InventoryLot.quantity)) == Decimal("10")


@pytest.mark.asyncio
async def test_same_order_receipts_ignore_earlier_snapshot_and_apply_once(mysql_engine):
    sessions = async_sessionmaker(mysql_engine.execution_options(isolation_level="REPEATABLE READ"), expire_on_commit=False)
    day = date(2026, 10, 5)
    async with sessions() as seed:
        seed.add(Ingredient(ingredient_id=1, restaurant_id=1, name="Tomato", unit="kg"))
        seed.add(IngredientSupplier(ingredient_supplier_id=1, restaurant_id=1, ingredient_id=1,
            supplier_id=1, unit="kg", cost_per_unit=1, lead_time_days=0, pack_size=10,
            quantity_per_pack_item=1, shelf_life_days=5))
        seed.add(PurchaseOrder(order_id=1, restaurant_id=1, supplier_id=1, order_date=day, status="pending"))
        seed.add(PurchaseOrderItem(order_item_id=1, restaurant_id=1, order_id=1,
            ingredient_id=1, ingredient_supplier_id=1, quantity_ordered=10, unit="kg", unit_price=1, total_item_price=10))
        await seed.commit()
    ready = asyncio.Barrier(2)
    async def receive():
        async with sessions() as db:
            await db.execute(select(InventoryLot))
            await ready.wait()
            result = await PurchaseOrderReceivingService(db, 1, "full", None).receive_purchase_order(1, day)
            await db.commit()
            return result["newly_received_item_count"]
    assert sorted(await asyncio.wait_for(asyncio.gather(receive(), receive()), timeout=15)) == [0, 1]
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(InventoryLot)) == 1
        assert await db.scalar(select(Inventory.quantity_on_hand)) == Decimal("10")
        assert await db.scalar(select(PurchaseOrderItem.quantity_received)) == Decimal("10")


@pytest.mark.asyncio
async def test_concurrent_draft_additions_rebuild_total_from_current_items(mysql_engine):
    sessions = async_sessionmaker(mysql_engine.execution_options(isolation_level="REPEATABLE READ"), expire_on_commit=False)
    async with sessions() as seed:
        seed.add(Ingredient(ingredient_id=1, restaurant_id=1, name="Tomato", unit="kg"))
        seed.add(PurchaseOrder(order_id=1, restaurant_id=1, order_date=date(2026, 4, 5),
                               status="cart", total_order_price=6))
        seed.add(PurchaseOrderItem(order_item_id=1, restaurant_id=1, order_id=1,
                                   ingredient_id=1, quantity_ordered=2, unit="kg",
                                   unit_price=3, total_item_price=6))
        await seed.commit()
    ready = asyncio.Barrier(2)

    async def add():
        async with sessions() as db:
            # Establish an older snapshot before competing for the order lock.
            await db.execute(select(PurchaseOrderItem))
            await ready.wait()
            result = await PurchaseOrderService(db, 1, "full", None).add_item_to_purchase_order(1, {
                "ingredient_id": 1, "quantity_ordered": 5, "unit": "kg", "unit_price": 2,
            })
            await db.commit()
            return result["order_total_price"]

    assert sorted(await asyncio.gather(add(), add())) == [16, 26]
    async with sessions() as db:
        assert await db.scalar(select(PurchaseOrder.total_order_price)) == Decimal("26")
        assert await db.scalar(select(func.sum(PurchaseOrderItem.total_item_price))) == Decimal("26")


@pytest.mark.asyncio
async def test_concurrent_draft_edits_preserve_quantity_and_price(mysql_engine):
    sessions = async_sessionmaker(mysql_engine.execution_options(isolation_level="REPEATABLE READ"), expire_on_commit=False)
    async with sessions() as seed:
        seed.add(PurchaseOrder(order_id=1, restaurant_id=1, order_date=date(2026, 4, 5),
                               status="cart", total_order_price=6))
        seed.add(PurchaseOrderItem(order_item_id=1, restaurant_id=1, order_id=1,
                                   ingredient_id=1, quantity_ordered=2, unit="kg",
                                   unit_price=3, total_item_price=6))
        await seed.commit()
    ready = asyncio.Barrier(2)

    async def edit(updates):
        async with sessions() as db:
            await db.execute(select(PurchaseOrderItem))
            await ready.wait()
            await PurchaseOrderService(db, 1, "full", None).update_purchase_order_item(1, 1, updates)
            await db.commit()

    await asyncio.gather(edit({"quantity_ordered": 5}), edit({"unit_price": 4}))
    async with sessions() as db:
        item = (await db.scalars(select(PurchaseOrderItem))).one()
        assert item.quantity_ordered == Decimal("5")
        assert item.unit_price == Decimal("4")
        assert item.total_item_price == Decimal("20")
        assert await db.scalar(select(PurchaseOrder.total_order_price)) == Decimal("20")


@pytest.mark.asyncio
async def test_submission_eta_observes_items_committed_after_earlier_read(mysql_engine):
    sessions = async_sessionmaker(mysql_engine.execution_options(isolation_level="REPEATABLE READ"), expire_on_commit=False)
    async with sessions() as seed:
        seed.add_all([Supplier(supplier_id=1, restaurant_id=1, name="Produce"),
                      Ingredient(ingredient_id=2, restaurant_id=1, name="Garlic", unit="kg")])
        seed.add(PurchaseOrder(order_id=1, restaurant_id=1, supplier_id=1, order_date=date.today(),
                               status="cart", total_order_price=6))
        seed.add_all([
            IngredientSupplier(ingredient_supplier_id=1, restaurant_id=1, ingredient_id=1,
                               supplier_id=1, unit="kg", cost_per_unit=3, lead_time_days=1),
            IngredientSupplier(ingredient_supplier_id=2, restaurant_id=1, ingredient_id=2,
                               supplier_id=1, unit="kg", cost_per_unit=2, lead_time_days=7),
            PurchaseOrderItem(order_item_id=1, restaurant_id=1, order_id=1, ingredient_id=1,
                              ingredient_supplier_id=1, quantity_ordered=2, unit="kg",
                              unit_price=3, total_item_price=6),
        ])
        await seed.commit()
    async with sessions() as submitting, sessions() as editing:
        await submitting.execute(select(PurchaseOrderItem))  # Establish the older snapshot.
        await PurchaseOrderService(editing, 1, "full", None).add_item_to_purchase_order(1, {
            "ingredient_id": 2, "ingredient_supplier_id": 2, "quantity_ordered": 5,
            "unit": "kg", "unit_price": 2,
        })
        await editing.commit()
        result = await PurchaseOrderService(submitting, 1, "full", None).update_purchase_order_status(1, "pending")
        await submitting.commit()
    from datetime import timedelta
    assert result["expected_delivery_date"] == date.today() + timedelta(days=7)
    assert result["expected_delivery_refreshed"] is True


@pytest_asyncio.fixture
async def mysql_engine():
    url = os.environ.get('PREPIQ_TEST_MYSQL_URL')
    if not url:
        pytest.skip('Set PREPIQ_TEST_MYSQL_URL to a disposable test schema for real row/advisory lock checks')
    assert make_url(url).database == 'prepiq_validation', 'Use the disposable prepiq_validation schema'
    engine = create_async_engine(url, pool_size=6)
    metadata = MetaData()
    # Relationships stay on the production ORM. Test DDL omits unrelated FKs;
    # old ORM String-without-length declarations need an explicit MySQL length.
    for model in [Inventory, InventoryLot, InventoryUsageLog, Ingredient, IngredientSupplier,
                  PurchaseOrder, PurchaseOrderItem, BatchRecipe, BatchRecipeIngredient, PrepSchedule,
                  Restaurant, Supplier, Alert, Recipe, RecipeIngredient, MenuItem, Order, OrderItem,
                  OrderItemModifier, Sales, POSItemMapping, POSMerchantMapping, EODRunLedger,
                  ForecastRunLedger, EODPurchaseOrderSuggestion, MenuItemRecipe, InventoryDeductionDiscrepancy, Employee, Role, Permission, RolePermission, ActivityLog, MenuItemBatchUsage, Forecast, ForecastBreakdown,
                  DailyForecastAccuracy, ScheduledShift, ClockEvent]:
        table = model.__table__.to_metadata(metadata)
        for constraint in list(table.constraints):
            if isinstance(constraint, ForeignKeyConstraint):
                table.constraints.remove(constraint)
        table.foreign_keys.clear()
        for column in table.columns:
            column.foreign_keys.clear()
            if isinstance(column.type, String) and not isinstance(column.type, Text) and column.type.length is None:
                column.type = String(255)
    async with engine.begin() as connection:
        await connection.run_sync(metadata.drop_all)
        await connection.run_sync(metadata.create_all)
    yield engine
    async with engine.begin() as connection:
        await connection.run_sync(metadata.drop_all)
    await engine.dispose()


@pytest.mark.asyncio
async def test_planning_lock_survives_commit_rejects_concurrent_run_and_releases(mysql_engine):
    sessions = async_sessionmaker(mysql_engine, expire_on_commit=False)
    async with sessions() as first, sessions() as second:
        async with job_lock(first, 1, 'eod'):
            await first.commit()
            # Separate tasks must not inherit the caller's reentrant context.
            async def competing():
                with pytest.raises(HTTPException) as failure:
                    async with job_lock(second, 1, 'forecast'):
                        pytest.fail('Concurrent planning request acquired the lock')
                assert failure.value.status_code == 409
            # A child task inherits ContextVars but must still acquire its own lock.
            await asyncio.create_task(competing())
            async with job_lock(second, 2, 'eod'):
                await second.commit()
        async with job_lock(second, 1, 'eod'):
            await second.commit()


@pytest.mark.asyncio
async def test_concurrent_consumption_of_same_reference_changes_stock_once(mysql_engine):
    sessions = async_sessionmaker(mysql_engine, expire_on_commit=False)
    day = date(2026, 10, 5)
    async with sessions() as seed:
        seed.add(Inventory(inventory_id=1, restaurant_id=1, ingredient_id=1, quantity_on_hand=10, unit='kg'))
        seed.add(InventoryLot(lot_id=1, inventory_id=1, restaurant_id=1, ingredient_id=1,
            quantity=10, total_received=10, unit='kg', delivery_date=day, status='available'))
        await seed.commit()
    ready = asyncio.Barrier(2)
    async def deduct():
        async with sessions() as db:
            await db.execute(select(Inventory))
            await ready.wait()
            result = await InventoryConsumption(db, 1).consume(item_kind='ingredient', item_id=1,
                quantity=Decimal('3'), unit='kg', reference_type='eod_sales', reference_id=20261005, business_date=day)
            await db.commit()
            return result
    results = await asyncio.gather(deduct(), deduct())
    assert sorted(len(result) for result in results) == [0, 1]
    async with sessions() as db:
        assert await db.scalar(select(Inventory.quantity_on_hand)) == Decimal('7')
        assert await db.scalar(select(func.count()).select_from(InventoryUsageLog)) == 1


@pytest.mark.asyncio
async def test_concurrent_receipts_for_new_stock_create_one_summary(mysql_engine):
    sessions = async_sessionmaker(mysql_engine, expire_on_commit=False)
    day = date(2026, 10, 5)
    async with sessions() as seed:
        seed.add(Ingredient(ingredient_id=1, restaurant_id=1, name='Tomato', unit='kg'))
        seed.add(IngredientSupplier(ingredient_supplier_id=1, restaurant_id=1, ingredient_id=1,
            supplier_id=1, unit='kg', cost_per_unit=1, lead_time_days=0, pack_size=10,
            quantity_per_pack_item=1, shelf_life_days=5))
        for order_id in [1, 2]:
            seed.add(PurchaseOrder(order_id=order_id, restaurant_id=1, supplier_id=1, order_date=day, status='pending'))
            seed.add(PurchaseOrderItem(order_item_id=order_id, restaurant_id=1, order_id=order_id,
                ingredient_id=1, ingredient_supplier_id=1, quantity_ordered=10, unit='kg', unit_price=1, total_item_price=10))
        await seed.commit()
    async def receive(order_id):
        async with sessions() as db:
            result = await PurchaseOrderReceivingService(db, 1, 'full', None).receive_purchase_order(order_id, day)
            await db.commit()
            return result
    await asyncio.gather(receive(1), receive(2))
    # Repeating one of the physical receipts must not add its packs again.
    await asyncio.gather(receive(1), receive(1))
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(Inventory)) == 1
        assert await db.scalar(select(Inventory.quantity_on_hand)) == Decimal('20')
        assert await db.scalar(select(func.count()).select_from(InventoryLot)) == 2


@pytest.mark.asyncio
async def test_concurrent_prep_completion_consumes_inputs_and_creates_output_once(mysql_engine):
    sessions = async_sessionmaker(mysql_engine, expire_on_commit=False)
    day = date(2026, 10, 5)
    async with sessions() as seed:
        seed.add(Ingredient(ingredient_id=1, restaurant_id=1, name='Tomato', unit='kg'))
        seed.add(Inventory(inventory_id=1, restaurant_id=1, ingredient_id=1, quantity_on_hand=4, unit='kg'))
        seed.add(InventoryLot(lot_id=1, restaurant_id=1, inventory_id=1, ingredient_id=1,
            quantity=4, total_received=4, unit='kg', delivery_date=day, status='available'))
        seed.add(Restaurant(restaurant_id=1, name='Main'))
        seed.add(BatchRecipe(batch_recipe_id=1, restaurant_id=1, name='Salsa', yield_quantity=5, yield_unit='kg', shelf_life_days=3))
        seed.add(BatchRecipeIngredient(restaurant_id=1, batch_recipe_id=1, ingredient_type='ingredient',
            reference_id=1, quantity_used=2, unit='kg'))
        seed.add(PrepSchedule(prep_id=1, restaurant_id=1, batch_recipe_id=1, prep_date=day,
            prep_batch_count=1, status='scheduled'))
        await seed.commit()
    async def finish():
        async with sessions() as db:
            result = await PrepScheduleService(db, 1, 'full', None).update_prep_schedule(1, 'completed')
            await db.commit()
            return result
    await asyncio.gather(finish(), finish())
    async with sessions() as db:
        assert await db.scalar(select(Inventory.quantity_on_hand).where(Inventory.inventory_id == 1)) == Decimal('2')
        assert await db.scalar(select(func.count()).select_from(InventoryLot).where(InventoryLot.prep_id == 1)) == 1
        assert await db.scalar(select(func.count()).select_from(InventoryUsageLog)) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("domain", ["recipe", "batch"])
async def test_concurrent_graph_edits_reject_cycle_even_with_earlier_snapshots(mysql_engine, domain):
    sessions = async_sessionmaker(mysql_engine.execution_options(isolation_level="REPEATABLE READ"), expire_on_commit=False)
    model, component = (Recipe, RecipeIngredient) if domain == "recipe" else (BatchRecipe, BatchRecipeIngredient)
    async with sessions() as seed:
        seed.add(Restaurant(restaurant_id=1, name="Main"))
        if domain == "recipe":
            seed.add_all([Recipe(recipe_id=1, restaurant_id=1, name="A"), Recipe(recipe_id=2, restaurant_id=1, name="B")])
        else:
            seed.add_all([BatchRecipe(batch_recipe_id=1, restaurant_id=1, name="A", yield_quantity=1, yield_unit="kg"),
                          BatchRecipe(batch_recipe_id=2, restaurant_id=1, name="B", yield_quantity=1, yield_unit="kg")])
        await seed.commit()
    ready = asyncio.Barrier(2)

    async def edit(source, target):
        async with sessions() as db:
            await db.execute(select(component))
            await ready.wait()
            try:
                if domain == "recipe":
                    await RecipeService(db, 1, "full", None).update_recipe_with_ingredients({
                        "recipe_id": source, "name": str(source), "description": None,
                        "ingredients": [{"reference_id": target, "type": "recipe", "quantity": 1, "unit": "portion"}]})
                else:
                    await BatchRecipeService(db, 1, "full", None).update_batch_recipe(source, ingredients=[
                        {"reference_id": target, "ingredient_type": "batch", "quantity_used": 1, "unit": "kg"}])
                await db.commit()
                return "committed"
            except ValueError as error:
                assert "cycle" in str(error)
                await db.rollback()
                return "rejected"
    assert sorted(await asyncio.wait_for(asyncio.gather(edit(1, 2), edit(2, 1)), timeout=15)) == ["committed", "rejected"]
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(component)) == 1
        assert await db.scalar(select(func.count()).select_from(model)) == 2


@pytest.mark.asyncio
async def test_batch_unit_guard_observes_references_committed_after_earlier_snapshot(mysql_engine):
    sessions = async_sessionmaker(mysql_engine.execution_options(isolation_level="REPEATABLE READ"), expire_on_commit=False)
    async with sessions() as seed:
        seed.add_all([Restaurant(restaurant_id=1, name="Main"),
                      BatchRecipe(batch_recipe_id=1, restaurant_id=1, name="Base", yield_quantity=1, yield_unit="kg")])
        await seed.commit()
    async with sessions() as changing, sessions() as linking:
        await changing.execute(select(RecipeIngredient))
        await RecipeService(linking, 1, "full", None).update_recipe_with_ingredients({
            "name": "Soup", "description": None,
            "ingredients": [{"reference_id": 1, "type": "batch", "quantity": 1, "unit": "kg"}]})
        await linking.commit()
        with pytest.raises(ValueError, match="incompatible"):
            await BatchRecipeService(changing, 1, "full", None).update_batch_recipe(1, yield_unit="liter")
        await changing.rollback()
    async with sessions() as db:
        assert await db.scalar(select(BatchRecipe.yield_unit)) == "kg"
        assert await db.scalar(select(func.count()).select_from(RecipeIngredient)) == 1


@pytest.mark.asyncio
async def test_production_waits_for_definition_commit_and_uses_current_yield(mysql_engine):
    from app.services.prep.production_service import PrepProductionService
    sessions = async_sessionmaker(mysql_engine.execution_options(isolation_level="REPEATABLE READ"), expire_on_commit=False)
    day = date(2026, 10, 5)
    async with sessions() as seed:
        seed.add_all([Restaurant(restaurant_id=1, name="Main"),
            BatchRecipe(batch_recipe_id=1, restaurant_id=1, name="Base", yield_quantity=1, yield_unit="kg"),
            PrepSchedule(prep_id=1, restaurant_id=1, batch_recipe_id=1, prep_date=day, prep_batch_count=2)])
        await seed.commit()
    async with sessions() as editing, sessions() as producing:
        await producing.execute(select(BatchRecipe))  # Establish the earlier snapshot.
        await BatchRecipeService(editing, 1, "full", None).update_batch_recipe(1, yield_quantity=3)
        service = PrepProductionService(producing, 1, "full", None)
        entering_lock = asyncio.Event()
        lock = service.catalog_graph.lock_tenant

        async def observed_lock():
            entering_lock.set()
            await lock()

        service.catalog_graph.lock_tenant = observed_lock

        async def complete():
            result = await service.finalize_batch_recipe_production(1)
            await producing.commit()
            return result

        task = asyncio.create_task(complete())
        try:
            await asyncio.wait_for(entering_lock.wait(), timeout=5)
            assert not task.done()
            await editing.commit()
            result = await asyncio.wait_for(task, timeout=15)
            assert result["added_to_inventory"]["quantity_added"] == 6
        finally:
            if not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
    async with sessions() as db:
        assert await db.scalar(select(Inventory.quantity_on_hand)) == Decimal("6")
        assert await db.scalar(select(PrepSchedule.quantity_prepped)) == Decimal("6")


@pytest.mark.asyncio
async def test_prep_delete_finds_record_created_after_earlier_snapshot(mysql_engine):
    sessions = async_sessionmaker(mysql_engine.execution_options(isolation_level="REPEATABLE READ"), expire_on_commit=False)
    async with sessions() as seed:
        seed.add_all([Restaurant(restaurant_id=1, name="Main"),
            BatchRecipe(batch_recipe_id=1, restaurant_id=1, name="Base", yield_quantity=1, yield_unit="kg")])
        await seed.commit()
    async with sessions() as deleting, sessions() as scheduling:
        await deleting.execute(select(PrepSchedule))
        created = await PrepScheduleService(scheduling, 1, "full", None).create_prep_schedule({
            "batch_recipe_id": 1, "prep_date": date(2026, 10, 5), "quantity_needed": 1})
        await scheduling.commit()
        await PrepScheduleService(deleting, 1, "full", None).delete_prep_schedule(created["prep_id"])
        await deleting.commit()
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(PrepSchedule)) == 0
