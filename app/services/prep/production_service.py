"""Atomic prep completion coordinating inventory consumption and output."""
from datetime import timedelta
from decimal import Decimal
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from app.repositories.catalog.ingredients_repo import IngredientRepository
from app.repositories.catalog.catalog_graph_repo import CatalogGraphRepository
from app.repositories.catalog.batch_recipes_repo import BatchRecipeRepository
from app.repositories.catalog.batch_recipe_ingredients_repo import BatchRecipeIngredientRepository
from app.repositories.prep.prep_schedule_repo import PrepScheduleRepository
from app.repositories.inventory.inventory_lot_repo import InventoryLotRepository
from app.services.catalog.graph_validation import normalize_batch_component_type
from app.utils.unit_conversion import convert_unit
from app.services.inventory.consumption_service import InventoryConsumption
from app.services.inventory.production_service import InventoryProductionService


class PrepProductionService:
    def __init__(self, db: AsyncSession, restaurant_id: int, subscription_tier: str, employee_id: Optional[int]):
        self.catalog_graph = CatalogGraphRepository(db, restaurant_id)
        self.db = db
        self.restaurant_id = restaurant_id
        self.subscription_tier = subscription_tier
        self.employee_id = employee_id
        self.ingredient_repo = IngredientRepository(db, restaurant_id)
        self.batch_recipe_repo = BatchRecipeRepository(db, restaurant_id)
        self.batch_recipe_ingredient_repo = BatchRecipeIngredientRepository(db, restaurant_id)
        self.prep_schedule_repo = PrepScheduleRepository(db, restaurant_id)
        self.inventory_lot_repo = InventoryLotRepository(db, restaurant_id)
        self.output_inventory = InventoryProductionService(db, restaurant_id, subscription_tier, employee_id)

    async def _locked_prep(self, prep_id):
        prep = await self.prep_schedule_repo.get_by_id(prep_id, for_update=True)
        if not prep:
            raise ValueError(f"Prep {prep_id} not found")
        return prep

    async def finalize_batch_recipe_production(self, prep_id: int) -> dict:
        async with self.db.begin_nested():
            await self.catalog_graph.lock_tenant()
            prep = await self._locked_prep(prep_id)
            previous = await self.inventory_lot_repo.get_by_prep_id(prep_id, for_update=True)
            if previous:
                return {"message": "Production already finalized", "deducted_ingredients": [],
                        "added_to_inventory": {"inventory_id": previous.inventory_id,
                            "quantity_added": float(previous.quantity), "unit": previous.unit}}
            if prep.status == "completed":
                raise ValueError("Legacy completed prep has no production provenance; reconcile before retrying")
            batch = await self.batch_recipe_repo.get_by_id(prep.batch_recipe_id, for_update=True)
            if not batch:
                raise ValueError("Batch recipe not found")
            count = Decimal(str(prep.prep_batch_count or 0))
            output = Decimal(str(batch.yield_quantity or 0)) * count
            if not count.is_finite() or count <= 0 or not output.is_finite() or output <= 0:
                raise ValueError("Production requires a positive finite batch count and yield")
            inputs = await self.batch_recipe_ingredient_repo.get_all_for_batch_ingredient(batch.batch_recipe_id, for_update=True)
            requirements = {}
            for component in inputs:
                kind = normalize_batch_component_type(component.ingredient_type)
                key = (kind, component.reference_id)
                if key not in requirements:
                    target = await (self.ingredient_repo if kind == "ingredient" else self.batch_recipe_repo).get_by_id(component.reference_id, for_update=True)
                    if not target:
                        raise ValueError(f"Missing production input {key}")
                    requirements[key] = [Decimal("0"), target.unit if kind == "ingredient" else target.yield_unit]
                amount = Decimal(str(component.quantity_used))
                if not amount.is_finite() or amount < 0:
                    raise ValueError("Production input quantity must be finite and nonnegative")
                requirements[key][0] += convert_unit(amount, component.unit, requirements[key][1]) * count
            consumption = InventoryConsumption(self.db, self.restaurant_id)
            deductions = []
            for (kind, item_id), (quantity, unit) in sorted(requirements.items()):
                if quantity == 0:
                    continue
                deductions.extend(await consumption.consume(item_kind=kind, item_id=item_id,
                    quantity=quantity, unit=unit, usage_type="batch_production",
                    reference_type="prep", reference_id=prep_id, business_date=prep.prep_date))
            expiry = prep.prep_date + timedelta(days=batch.shelf_life_days) if batch.shelf_life_days is not None else None
            received = await self.output_inventory.receive_production(batch_recipe_id=batch.batch_recipe_id,
                prep_id=prep_id, quantity=output, unit=batch.yield_unit, delivery_date=prep.prep_date,
                spoilage_expected_date=expiry, shelf_life_days=batch.shelf_life_days)
            prep.quantity_prepped, prep.status = output, "completed"
            await self.db.flush()
            return {"message": f"Batch '{batch.name}' finalized into inventory",
                    "added_to_inventory": {"inventory_id": received["inventory_id"],
                        "quantity_added": received["quantity_added"], "unit": received["unit"]},
                    "deducted_ingredients": deductions}
