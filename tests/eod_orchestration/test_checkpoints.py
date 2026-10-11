"""Persisted stage failures and restarted runs, with real stock and purchasing writes."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select, func

from app.db.models.eod_run_ledger_orm import EODRunLedger
from app.db.models.forecast_run_ledger_orm import ForecastRunLedger
from app.db.models.inventory_orm import Inventory
from app.db.models.inventory_lot_orm import InventoryLot, LotStatus
from app.db.models.inventory_usage_log_orm import InventoryUsageLog
from app.db.models.menu_items_orm import MenuItem
from app.db.models.menu_item_recipes_orm import MenuItemRecipe
from app.db.models.recipes_orm import Recipe
from app.db.models.recipe_ingredients_orm import RecipeIngredient
from app.db.models.restaurants_orm import Restaurant
from app.db.models.sales_orm import Sales
from app.db.models.supplier_orm import Supplier
from app.db.models.purchase_orders_orm import PurchaseOrder
from app.db.models.purchase_order_items_orm import PurchaseOrderItem
from app.db.models.eod_purchase_order_suggestion_orm import EODPurchaseOrderSuggestion
from app.services.eod.service import EODService
from app.services.eod.query_service import EODQueryService
from app.services.forecasting.snapshot import encode, restore

DAY = date(2026, 10, 11)
D = Decimal
MATERIALS = {
    101: {
        "unit": "kg",
        "total_quantity": D("0.123456"),
        "daily_breakdown": [(DAY + timedelta(days=1), D("0.123456"))],
    }
}
SUGGESTION = {
    "supplier_id": 301,
    "ingredient_id": 101,
    "ingredient_supplier_id": 201,
    "total_quantity_ordered": D("0.5"),
    "supplier_unit": "kg",
    "lead_time_days": 3,
    "suggested_packs_to_order": 2,
    "pack_quantity": D("0.25"),
    "next_order_date": DAY + timedelta(days=1),
    "expected_delivery_date": DAY + timedelta(days=4),
    "explanation": {"summary": "Frozen policy decision", "review_required": False},
}


async def seed(db):
    db.add_all(
        [
            Restaurant(
                restaurant_id=1,
                name="Kitchen",
                subscription_tier="full",
                timezone="UTC",
            ),
            MenuItem(menu_item_id=601, restaurant_id=1, name="Bowl", price=8),
            Recipe(recipe_id=701, restaurant_id=1, name="Bowl recipe"),
            MenuItemRecipe(restaurant_id=1, menu_item_id=601, recipe_id=701),
            RecipeIngredient(
                restaurant_id=1,
                recipe_id=701,
                ingredient_type="ingredient",
                reference_id=101,
                quantity_used=D("0.5"),
                unit="kg",
            ),
            Sales(
                sale_id=801,
                restaurant_id=1,
                menu_item_id=601,
                quantity_sold=2,
                business_date=DAY,
                sale_timestamp=datetime.combine(DAY, datetime.min.time()),
            ),
            Inventory(
                inventory_id=401,
                restaurant_id=1,
                ingredient_id=101,
                unit="kg",
                quantity_on_hand=10,
            ),
            Inventory(
                inventory_id=402,
                restaurant_id=2,
                ingredient_id=103,
                unit="kg",
                quantity_on_hand=90,
            ),
            InventoryLot(
                lot_id=501,
                restaurant_id=1,
                inventory_id=401,
                ingredient_id=101,
                unit="kg",
                quantity=2,
                total_received=2,
                delivery_date=DAY - timedelta(days=4),
                spoilage_expected_date=DAY,
                status="available",
            ),
            InventoryLot(
                lot_id=502,
                restaurant_id=1,
                inventory_id=401,
                ingredient_id=101,
                unit="kg",
                quantity=8,
                total_received=8,
                delivery_date=DAY,
                spoilage_expected_date=DAY + timedelta(days=8),
                status="available",
            ),
        ]
    )
    await db.commit()


def configure(service, *, empty=False):
    """Stub the model/provider boundary; checkpoint and stock/order persistence stay real."""

    async def forecast(run_date, forecast_days, reorder_days):
        result = {} if empty else MATERIALS
        ledger = await service.forecasts.forecast_run_ledger_repo.get_one_by(
            {"run_date": run_date}
        )
        if ledger is None:
            ledger = ForecastRunLedger(
                restaurant_id=service.restaurant_id, run_date=run_date
            )
            service.db.add(ledger)
        ledger.finalized = True
        ledger.finished_at = datetime.utcnow()
        ledger.result_snapshot = encode(
            {
                "version": 1,
                "aggregated": result,
                "history_quality": {},
                "material_plan": {},
            }
        )
        await service.db.flush()
        return result

    service.forecasts.generate_forecast = AsyncMock(side_effect=forecast)
    service.forecasts.forecasting_engine.accuracy.evaluate_and_record_daily_forecast_accuracy = (
        AsyncMock()
    )
    service.forecasts.forecasting_engine.accuracy.evaluate_and_record_accuracy = (
        AsyncMock()
    )
    service.reorder.reorder_engine.policy_bootstrap.bootstrap_missing_policy_config = (
        AsyncMock(
            return_value={
                "updated_count": 0,
                "skipped_count": 1,
                "failed_count": 0,
                "failed_items": [],
            }
        )
    )
    service.reorder.reorder_engine.classify_all_ingredients = AsyncMock()
    service.reorder.recommendations.assemble = AsyncMock(
        return_value=[] if empty else [dict(SUGGESTION)]
    )
    return service


async def durable(db):
    ledger = (
        await db.execute(
            select(EODRunLedger)
            .where(EODRunLedger.restaurant_id == 1, EODRunLedger.run_date == DAY)
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
    quantity = await db.scalar(
        select(Inventory.quantity_on_hand).where(Inventory.inventory_id == 401)
    )
    other = await db.scalar(
        select(Inventory.quantity_on_hand).where(Inventory.inventory_id == 402)
    )
    return ledger, quantity, other


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "target,flags,quantity",
    [
        ("sales.run", (False, False, False, False), 10),
        ("expiry.write_off_expired_lots", (True, False, False, False), 9),
        ("forecasts.run", (True, False, False, False), 8),
        ("reorder.run", (True, True, False, False), 8),
        ("orders.run", (True, True, True, False), 8),
        ("ledger_repo.finalize", (True, True, True, True), 8),
    ],
)
async def test_failure_after_stage_work_then_restart(db, target, flags, quantity):
    await seed(db)
    service = configure(EODService(db, 1, "full"))
    owner_name, method = target.split(".")
    owner = getattr(service, owner_name)
    original = getattr(owner, method)

    async def fail(*args, **kwargs):
        await original(*args, **kwargs)
        raise RuntimeError("Injected stage failure")

    setattr(owner, method, fail)
    with pytest.raises(RuntimeError, match="Injected stage failure"):
        await service.finalize_end_of_day_summary(DAY)
    ledger, actual, other = await durable(db)
    assert (
        tuple(
            getattr(ledger, field)
            for field in [
                "sales_deducted",
                "forecast_completed",
                "reorder_completed",
                "po_written",
            ]
        )
        == flags
    )
    assert actual == quantity and other == 90
    assert not ledger.running and not ledger.finalized
    assert len(ledger.errors) == 1
    assert (
        ledger.errors[0]["stage"]
        == {
            "sales": "sales_deducted",
            "expiry": "spoilage",
            "forecasts": "forecast_completed",
            "reorder": "reorder_completed",
            "orders": "po_written",
            "ledger_repo": "finalized",
        }[owner_name]
    )
    restarted = configure(EODService(db, 1, "full"))
    await restarted.finalize_end_of_day_summary(DAY)
    ledger, actual, other = await durable(db)
    assert ledger.finalized and not ledger.errors and actual == 8 and other == 90
    assert await db.scalar(select(func.count()).select_from(InventoryUsageLog)) == 2
    assert await db.scalar(select(func.count()).select_from(PurchaseOrder)) == 1
    item = (await db.execute(select(PurchaseOrderItem))).scalar_one()
    assert (
        item.quantity_ordered == D("0.5")
        and item.pack_count == 2
        and item.pack_quantity == D("0.25")
    )
    saved = (await db.execute(select(ForecastRunLedger))).scalar_one()
    assert restore(saved.result_snapshot)["aggregated"] == MATERIALS
    if flags[1]:
        restarted.forecasts.generate_forecast.assert_not_awaited()
    if flags[2]:
        restarted.reorder.recommendations.assemble.assert_not_awaited()
    await restarted.finalize_end_of_day_summary(
        DAY, force=True, trigger_source="manual"
    )
    assert await db.scalar(select(func.count()).select_from(InventoryUsageLog)) == 2
    assert await db.scalar(select(func.count()).select_from(PurchaseOrder)) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("checkpoint", range(1, 8))
async def test_restart_after_lost_commit_acknowledgement(db, checkpoint):
    await seed(db)
    service = configure(EODService(db, 1, "full"))
    original = db.commit
    calls = 0

    async def commit():
        nonlocal calls
        calls += 1
        await original()
        if calls == checkpoint:
            raise RuntimeError("Lost commit acknowledgement")

    db.commit = commit
    with pytest.raises(RuntimeError, match="Lost commit acknowledgement"):
        await service.finalize_end_of_day_summary(DAY)
    db.commit = original
    ledger, _, _ = await durable(db)
    if checkpoint == 7:
        assert ledger.finalized and not ledger.errors
    await configure(EODService(db, 1, "full")).finalize_end_of_day_summary(DAY)
    ledger, quantity, other = await durable(db)
    assert ledger.finalized and quantity == 8 and other == 90
    assert await db.scalar(select(func.count()).select_from(PurchaseOrder)) == 1
    assert await db.scalar(select(func.count()).select_from(InventoryUsageLog)) == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("fails", [False, True])
async def test_caller_owned_transaction_preserves_pending_work(db, fails):
    await seed(db)
    pending = Supplier(restaurant_id=1, name="Pending caller change")
    db.add(pending)
    await db.flush()
    pending_id = pending.supplier_id
    service = configure(EODService(db, 1, "full"))
    if fails:
        service.orders.run = AsyncMock(side_effect=RuntimeError("Stop attempt"))
        with pytest.raises(RuntimeError, match="Stop attempt"):
            await service.finalize_end_of_day_summary(DAY, commit=False)
        assert await db.scalar(select(func.count()).select_from(EODRunLedger)) == 0
        assert await db.scalar(select(func.count()).select_from(InventoryUsageLog)) == 0
        assert (
            await db.scalar(
                select(Inventory.quantity_on_hand).where(Inventory.inventory_id == 401)
            )
            == 10
        )
    else:
        await service.finalize_end_of_day_summary(DAY, commit=False)
        assert (await durable(db))[0].finalized
    assert (
        await db.scalar(
            select(Supplier.supplier_id).where(Supplier.supplier_id == pending_id)
        )
        == pending_id
    )
    await db.rollback()
    assert (
        await db.scalar(
            select(Supplier.supplier_id).where(Supplier.supplier_id == pending_id)
        )
        is None
    )
    assert await db.scalar(select(func.count()).select_from(EODRunLedger)) == 0
    assert await db.scalar(select(func.count()).select_from(PurchaseOrder)) == 0


@pytest.mark.asyncio
async def test_empty_checkpoint_clears_previous_suggestions_and_survives_restart(db):
    await seed(db)
    service = configure(EODService(db, 1, "full"), empty=True)
    await service.reorder.suggestions.persist(DAY, [SUGGESTION])
    await db.commit()
    service.orders.run = AsyncMock(side_effect=RuntimeError("Stop before PO"))
    with pytest.raises(RuntimeError):
        await service.finalize_end_of_day_summary(DAY)
    assert (
        await db.scalar(select(func.count()).select_from(EODPurchaseOrderSuggestion))
        == 0
    )
    # A restart with changed recommendation inputs cannot turn the saved empty result into a PO.
    restarted = configure(EODService(db, 1, "full"))
    await restarted.finalize_end_of_day_summary(DAY)
    restarted.reorder.recommendations.assemble.assert_not_awaited()
    assert await db.scalar(select(func.count()).select_from(PurchaseOrder)) == 0


@pytest.mark.asyncio
async def test_canonical_accuracy_failure_stops_forecast_preserves_stock_checkpoint(db):
    from sqlalchemy.exc import IntegrityError

    await seed(db)
    service = EODService(db, 1, "full")

    async def invalid_accuracy(run_date):
        db.add(Supplier(supplier_id=301, restaurant_id=1, name="Duplicate"))
        await db.flush()

    service.forecasts.forecasting_engine.accuracy.evaluate_and_record_accuracy = (
        invalid_accuracy
    )
    with pytest.raises(IntegrityError):
        await service.finalize_end_of_day_summary(DAY)
    ledger, quantity, other = await durable(db)
    assert ledger.sales_deducted and not ledger.forecast_completed
    assert quantity == 8 and other == 90
    assert await db.scalar(select(func.count()).select_from(ForecastRunLedger)) == 0
    summary = await EODQueryService(db, 1).get_eod_run_summary(DAY)
    assert summary["status"] == "failed"
    assert summary["errors"][0]["stage"] == "forecast_completed"
    await configure(EODService(db, 1, "full")).finalize_end_of_day_summary(DAY)
    assert (await durable(db))[0].finalized
    assert await db.scalar(select(func.count()).select_from(InventoryUsageLog)) == 2


@pytest.mark.asyncio
async def test_replay_preserves_completed_run_warnings_and_timestamps(db):
    await seed(db)
    service = configure(EODService(db, 1, "full"))
    service.reorder.reorder_engine.policy_bootstrap.bootstrap_missing_policy_config = (
        AsyncMock(
            return_value={
                "updated_count": 0,
                "skipped_count": 0,
                "failed_count": 1,
                "failed_items": [
                    {"ingredient_id": 101, "reason": "Policy needs review"}
                ],
            }
        )
    )
    await service.finalize_end_of_day_summary(DAY)
    summary = await EODQueryService(db, 1).get_eod_run_summary(DAY)
    assert (
        summary["status"] == "partial"
        and summary["errors"][0]["stage"] == "policy_bootstrap"
    )
    before = summary["finished_at"]
    await configure(EODService(db, 1, "full")).finalize_end_of_day_summary(DAY)
    summary = await EODQueryService(db, 1).get_eod_run_summary(DAY)
    assert summary["status"] == "partial" and summary["finished_at"] == before


@pytest.mark.asyncio
async def test_invalid_force_cannot_downgrade_finalized_run(db):
    await seed(db)
    service = configure(EODService(db, 1, "full"))
    await service.finalize_end_of_day_summary(DAY)
    with pytest.raises(ValueError, match="manual"):
        await service.finalize_end_of_day_summary(
            DAY, force=True, trigger_source="scheduler"
        )
    assert (await durable(db))[0].finalized


@pytest.mark.asyncio
async def test_partial_sales_keep_successes_and_resume_after_stock_repair(db):
    await seed(db)
    db.add(
        RecipeIngredient(
            restaurant_id=1,
            recipe_id=701,
            ingredient_type="ingredient",
            reference_id=102,
            quantity_used=D("0.5"),
            unit="kg",
        )
    )
    await db.commit()
    service = configure(EODService(db, 1, "full"))
    with pytest.raises(ValueError, match="shortfalls"):
        await service.finalize_end_of_day_summary(DAY)
    ledger, quantity, _ = await durable(db)
    assert not ledger.sales_deducted and not ledger.forecast_completed and quantity == 9
    assert await db.scalar(select(func.count()).select_from(InventoryUsageLog)) == 1
    db.add_all(
        [
            Inventory(
                inventory_id=403,
                restaurant_id=1,
                ingredient_id=102,
                unit="kg",
                quantity_on_hand=1,
            ),
            InventoryLot(
                lot_id=503,
                restaurant_id=1,
                inventory_id=403,
                ingredient_id=102,
                unit="kg",
                quantity=1,
                total_received=1,
                delivery_date=DAY,
                spoilage_expected_date=DAY + timedelta(days=5),
                status="available",
            ),
        ]
    )
    await db.commit()
    await configure(EODService(db, 1, "full")).finalize_end_of_day_summary(DAY)
    ledger, quantity, _ = await durable(db)
    assert ledger.finalized and ledger.sales_deducted and quantity == 8
    assert (
        await db.scalar(
            select(Inventory.quantity_on_hand).where(Inventory.inventory_id == 403)
        )
        == 0
    )
    assert await db.scalar(select(func.count()).select_from(InventoryUsageLog)) == 3


@pytest.mark.asyncio
async def test_po_restart_uses_saved_packs_after_recipe_and_supplier_changes(db):
    from app.db.models.ingredient_supplier_orm import IngredientSupplier

    await seed(db)
    service = configure(EODService(db, 1, "full"))
    service.orders.run = AsyncMock(side_effect=RuntimeError("Stop before writing"))
    with pytest.raises(RuntimeError):
        await service.finalize_end_of_day_summary(DAY)
    offer = await db.get(IngredientSupplier, 201)
    offer.pack_size = 9
    offer.quantity_per_pack_item = 10
    recipe = (await db.execute(select(RecipeIngredient))).scalar_one()
    recipe.quantity_used = 3
    await db.commit()
    restarted = configure(EODService(db, 1, "full"))
    await restarted.finalize_end_of_day_summary(DAY)
    restarted.reorder.recommendations.assemble.assert_not_awaited()
    item = (await db.execute(select(PurchaseOrderItem))).scalar_one()
    assert (
        item.quantity_ordered == D("0.5")
        and item.pack_count == 2
        and item.pack_quantity == D("0.25")
    )
    assert (await durable(db))[1] == 8


@pytest.mark.asyncio
@pytest.mark.parametrize("corruption", ["stock_balance", "foreign_inventory"])
async def test_expiry_refuses_inconsistent_physical_identity(db, corruption):
    from app.services.inventory.expiry_service import InventoryExpiryService

    await seed(db)
    if corruption == "stock_balance":
        inventory = await db.get(Inventory, 401)
        inventory.quantity_on_hand = 0
        message = "balance exceeds stock"
    else:
        lot = await db.get(InventoryLot, 501)
        lot.inventory_id = 402
        message = "missing stock identity"
    await db.commit()
    with pytest.raises(ValueError, match=message):
        await InventoryExpiryService(db, 1).write_off_expired_lots(DAY)
    assert await db.scalar(select(func.count()).select_from(InventoryUsageLog)) == 0
    assert (
        await db.scalar(select(InventoryLot.status).where(InventoryLot.lot_id == 501))
        == LotStatus.available
    )
    assert (
        await db.scalar(
            select(Inventory.quantity_on_hand).where(Inventory.inventory_id == 402)
        )
        == 90
    )


@pytest.mark.asyncio
async def test_summary_cannot_read_another_tenants_run(db):
    from fastapi import HTTPException
    from app.api.v1.eod_routes import get_eod_summary

    db.add(EODRunLedger(restaurant_id=1, run_date=DAY, finalized=True, running=False))
    await db.commit()
    query = EODQueryService(db, 2)
    assert await query.get_eod_run_summary(DAY) is None
    with pytest.raises(HTTPException) as failure:
        await get_eod_summary(DAY, query)
    assert failure.value.status_code == 404
