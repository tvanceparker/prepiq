"""Physical prepared-stock output from a committed prep operation."""
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from app.repositories.catalog.batch_recipes_repo import BatchRecipeRepository
from app.repositories.inventory.inventory_repo import InventoryRepository
from app.repositories.inventory.inventory_lot_repo import InventoryLotRepository
from app.utils.unit_conversion import convert_unit


class InventoryProductionService:
    def __init__(self, db, restaurant_id, subscription_tier, employee_id):
        self.db = db
        self.restaurant_id = restaurant_id
        self.batch_repo = BatchRecipeRepository(db, restaurant_id)
        self.inventory_repo = InventoryRepository(db, restaurant_id)
        self.lot_repo = InventoryLotRepository(db, restaurant_id)

    async def receive_production(self, *, batch_recipe_id: int, prep_id: int,
                                 quantity: Decimal, unit: str, delivery_date: date,
                                 spoilage_expected_date: Optional[date], shelf_life_days=None):
        quantity = Decimal(str(quantity))
        if not quantity.is_finite() or quantity <= 0:
            raise ValueError("Production output must be finite and positive")
        async with self.db.begin_nested():
            batch = await self.batch_repo.get_by_id(batch_recipe_id, for_update=True)
            if batch is None:
                raise ValueError("Batch recipe not found")
            inventory = await self.inventory_repo.get_batch_inventory(batch_recipe_id)
            stock_unit = inventory.unit if inventory else unit
            physical = convert_unit(quantity, unit, stock_unit).quantize(
                Decimal("0.000001"), rounding=ROUND_HALF_UP)
            if physical <= 0:
                raise ValueError("Production output is below the supported six-decimal precision")
            if inventory is None:
                inventory = await self.inventory_repo.create({
                    "ingredient_id": None, "quantity_on_hand": Decimal("0"),
                    "unit": stock_unit, "shelf_life_days": shelf_life_days,
                    "last_delivery_date": delivery_date,
                })
            lot = await self.lot_repo.create({
                "inventory_id": inventory.inventory_id, "prep_id": prep_id,
                "batch_recipe_id": batch_recipe_id, "receipt_source": "batch_production",
                "delivery_date": delivery_date, "spoilage_expected_date": spoilage_expected_date,
                "quantity": physical, "total_received": physical, "unit": stock_unit,
            })
            await self.inventory_repo.increment_quantity(inventory.inventory_id, physical)
            return {"lot_id": lot.lot_id, "inventory_id": inventory.inventory_id,
                    "quantity_added": float(physical), "unit": stock_unit}
