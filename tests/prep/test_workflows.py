from datetime import date, datetime, timedelta
from decimal import Decimal as D

import pytest
from sqlalchemy import select, func

from app.db.models.batch_recipes_orm import BatchRecipe
from app.db.models.batch_recipe_ingredients_orm import BatchRecipeIngredient
from app.db.models.employees_orm import Employee
from app.db.models.inventory_orm import Inventory
from app.db.models.inventory_lot_orm import InventoryLot
from app.db.models.inventory_usage_log_orm import InventoryUsageLog
from app.db.models.prep_schedule_orm import PrepSchedule
from app.db.models.restaurants_orm import Restaurant
from app.db.models.forecast_run_ledger_orm import ForecastRunLedger
from app.services.prep.schedule_service import PrepScheduleService
from app.services.prep.production_service import PrepProductionService
from app.services.prep.planning_service import PrepPlanningService
from app.services.inventory.production_service import InventoryProductionService
from app.services.utils.forecast_snapshot import encode

pytestmark = pytest.mark.asyncio
DAY = date(2026, 10, 5)


async def test_schedule_filters_employee_assignment_and_precise_prep_expiry(db):
    db.add(Restaurant(restaurant_id=1, name="Main"))
    db.add_all([BatchRecipe(batch_recipe_id=1, restaurant_id=1, name="Sauce", yield_quantity=4, yield_unit="kg", shelf_life_days=2),
        BatchRecipe(batch_recipe_id=2, restaurant_id=2, name="Other", yield_quantity=4, yield_unit="kg"),
        Employee(employee_id=7, restaurant_id=1, name="Chef", email="chef@test", username="chef", password_hash="unused"),
        Employee(employee_id=8, restaurant_id=2, name="Other", email="other@test", username="other", password_hash="unused")])
    await db.commit()
    service = PrepScheduleService(db, 1, "full", None)
    for data in [{"batch_recipe_id": 2}, {"assigned_employee_id": 8}, {"quantity_needed": -1}, {"prep_batch_count": 0}]:
        with pytest.raises(ValueError):
            await service.create_prep_schedule({"batch_recipe_id": 1, "prep_date": DAY, "quantity_needed": 2, **data})
    first = await service.create_prep_schedule({"batch_recipe_id": 1, "prep_date": DAY.isoformat(),
        "quantity_needed": 2, "assigned_employee_id": 7, "prep_id": 999, "restaurant_id": 2, "status": "completed"})
    first_id = first["prep_id"]
    assert first_id != 999 and first["status"] == "scheduled" and first["prep_batch_count"] == D("0.5")
    await service.update_prep_schedule(first_id, "completed", prep_time_minutes_actual=12)
    second = await service.create_prep_schedule({"batch_recipe_id": 1, "prep_date": DAY + timedelta(days=1), "quantity_needed": 4})
    await service.update_prep_schedule(second["prep_id"], "completed")
    # The first log must use the first prep's lot, not the latest lot for its recipe.
    logs = await service.get_prep_logs(start_date=DAY, end_date=DAY, status="completed", batch_recipe_id=1)
    assert len(logs) == 1 and logs[0].assigned_employee_name == "Chef"
    assert logs[0].expiry_date == DAY + timedelta(days=2)
    assert logs[0].quantity_prepped == D("2")
    assert len(await service.get_prep_schedule(DAY)) == 1
    assert len(await service.get_prep_schedule()) == 2
    with pytest.raises(ValueError, match="cannot be deleted"):
        await service.delete_prep_schedule(first_id)
    for status, count in [("scheduled", None), ("completed", D("2"))]:
        with pytest.raises(ValueError, match="explicit correction"):
            await service.update_prep_schedule(first_id, status, prep_batch_count=count)
    third = await service.create_prep_schedule({"batch_recipe_id": 1, "prep_date": DAY, "quantity_needed": 1})
    await service.update_prep_schedule(third["prep_id"], "in_progress", prep_batch_count=D("0.25"), prep_time_minutes_actual=4)
    await service.delete_prep_schedule(third["prep_id"])
    with pytest.raises(ValueError, match="not found"):
        await service.delete_prep_schedule(999)
    assert await db.scalar(select(func.count()).select_from(PrepSchedule)) == 2


async def test_production_converts_output_into_existing_stock_unit_and_replays_once(db):
    db.add(Restaurant(restaurant_id=1, name="Main"))
    db.add_all([
        BatchRecipe(batch_recipe_id=1, restaurant_id=1, name="Sauce", yield_quantity=1, yield_unit="kg", shelf_life_days=2),
        BatchRecipeIngredient(restaurant_id=1, batch_recipe_id=1, reference_id=101, ingredient_type="ingredient", quantity_used=0, unit="kg"),
        Inventory(inventory_id=10, restaurant_id=1, ingredient_id=None, quantity_on_hand=500, unit="g"),
        InventoryLot(lot_id=10, restaurant_id=1, inventory_id=10, batch_recipe_id=1, quantity=500,
                     total_received=500, unit="g", delivery_date=DAY),
        PrepSchedule(prep_id=1, restaurant_id=1, batch_recipe_id=1, prep_date=DAY, quantity_needed=1, prep_batch_count=1),
    ])
    await db.commit()
    service = PrepProductionService(db, 1, "full", None)
    result = await service.finalize_batch_recipe_production(1)
    assert result["added_to_inventory"] == {"inventory_id": 10, "quantity_added": 1000, "unit": "g"}
    assert result["deducted_ingredients"] == []
    await db.commit()
    replay = await service.finalize_batch_recipe_production(1)
    assert replay["message"] == "Production already finalized"
    assert replay["added_to_inventory"] == result["added_to_inventory"]
    assert await db.scalar(select(Inventory.quantity_on_hand)) == D("1500")
    lot = (await db.execute(select(InventoryLot).where(InventoryLot.prep_id == 1))).scalar_one()
    assert lot.unit == "g" and lot.quantity == lot.total_received == D("1000")
    assert await db.scalar(select(func.count()).select_from(InventoryUsageLog)) == 0
    await db.rollback()
    assert await db.scalar(select(PrepSchedule.status)) == "completed"


@pytest.mark.parametrize("quantity", [D("0"), D("-1"), D("NaN"), D("Infinity"), D("0.0000001")])
async def test_invalid_production_output_leaves_no_stock(db, quantity):
    db.add(BatchRecipe(batch_recipe_id=1, restaurant_id=1, name="Sauce", yield_quantity=1, yield_unit="kg"))
    await db.commit()
    with pytest.raises(ValueError):
        await InventoryProductionService(db, 1, "full", None).receive_production(
            batch_recipe_id=1, prep_id=1, quantity=quantity, unit="kg", delivery_date=DAY,
            spoilage_expected_date=None)
    assert await db.scalar(select(func.count()).select_from(Inventory)) == 0
    assert await db.scalar(select(func.count()).select_from(InventoryLot)) == 0


async def test_recommendations_use_frozen_demand_and_mark_changed_recipes_for_review(db):
    db.add(Restaurant(restaurant_id=1, name="Main", timezone="UTC"))
    db.add(BatchRecipe(batch_recipe_id=1, restaurant_id=1, name="Sauce", yield_quantity=2, yield_unit="kg"))
    await db.commit()
    planner = PrepPlanningService(db, 1)
    assert (await planner.get_prep_recommendations())["status"] == "missing"
    today = datetime.utcnow().date()
    gross = [{"forecast_date": today, "batch_recipe_id": 1, "required_quantity": D("4"), "unit": "kg"}]
    current = await planner.build(gross, [])
    snapshot = encode({"batches": gross, "ingredients": [], "material_plan": {"recipe_graph": current["recipe_graph"]},
                       "history_quality": {"review_required": False}})
    db.add(ForecastRunLedger(restaurant_id=1, run_date=today, finalized=True, result_snapshot=snapshot))
    await db.commit()
    result = await planner.get_prep_recommendations()
    assert result["status"] == "ready" and result["batches"][0]["additional_batch_count"] == D("2")
    batch = await db.get(BatchRecipe, 1)
    batch.yield_quantity = D("4")
    await db.flush()
    result = await planner.get_prep_recommendations()
    assert result["status"] == "review" and result["warnings"]
    ledger = (await db.execute(select(ForecastRunLedger))).scalar_one()
    assert ledger.result_snapshot == snapshot
