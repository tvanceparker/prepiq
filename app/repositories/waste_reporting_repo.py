"""Bounded waste reads, with lot ownership checked without lazy relationship reads."""

from datetime import datetime, time, timedelta
from sqlalchemy import or_, select
from sqlalchemy.orm import lazyload
from app.repositories.base_repository import BaseRepository
from app.db.models.inventory_usage_log_orm import InventoryUsageLog
from app.db.models.inventory_lot_orm import InventoryLot
from app.db.models.ingredients_orm import Ingredient
from app.db.models.batch_recipes_orm import BatchRecipe
from app.db.models.inventory_orm import Inventory


class WasteReportingRepository(BaseRepository):
    def __init__(self, db, restaurant_id):
        super().__init__(db, InventoryUsageLog, restaurant_id, pk_field="usage_id")

    async def movements(self, start_date, end_date):
        query = (
            select(InventoryUsageLog)
            .options(lazyload(InventoryUsageLog.lot))
            .join(Inventory, Inventory.inventory_id == InventoryUsageLog.inventory_id)
            .where(
                InventoryUsageLog.restaurant_id == self.restaurant_id,
                Inventory.restaurant_id == self.restaurant_id,
                or_(
                    InventoryUsageLog.ingredient_id.is_(None),
                    InventoryUsageLog.ingredient_id.in_(
                        select(Ingredient.ingredient_id).where(
                            Ingredient.restaurant_id == self.restaurant_id
                        )
                    ),
                ),
                InventoryUsageLog.usage_type.in_(["waste", "spoilage"]),
                InventoryUsageLog.used_date >= datetime.combine(start_date, time.min),
                InventoryUsageLog.used_date
                < datetime.combine(end_date + timedelta(days=1), time.min),
            )
            .order_by(InventoryUsageLog.usage_id)
        )
        return (await self.db.scalars(query)).all()

    async def lots_for_movements(self, movements):
        query = (
            select(InventoryLot)
            .join(Inventory, Inventory.inventory_id == InventoryLot.inventory_id)
            .where(
                InventoryLot.restaurant_id == self.restaurant_id,
                Inventory.restaurant_id == self.restaurant_id,
                InventoryLot.lot_id.in_(
                    [m.lot_id for m in movements if m.lot_id is not None]
                ),
            )
        )
        # A malformed local movement cannot borrow another local inventory's lot price.
        lots = (await self.db.scalars(query)).all()
        references = {(m.lot_id, m.inventory_id) for m in movements}
        return {
            lot.lot_id: lot
            for lot in lots
            if (lot.lot_id, lot.inventory_id) in references
        }

    async def ingredient_labels(self, movements):
        query = select(Ingredient.ingredient_id, Ingredient.name).where(
            Ingredient.restaurant_id == self.restaurant_id,
            Ingredient.ingredient_id.in_(
                [m.ingredient_id for m in movements if m.ingredient_id is not None]
            ),
        )
        return dict((await self.db.execute(query)).all())

    async def batch_labels(self, lots):
        query = select(BatchRecipe.batch_recipe_id, BatchRecipe.name).where(
            BatchRecipe.restaurant_id == self.restaurant_id,
            BatchRecipe.batch_recipe_id.in_(
                [
                    lot.batch_recipe_id
                    for lot in lots.values()
                    if lot.batch_recipe_id is not None
                ]
            ),
        )
        return dict((await self.db.execute(query)).all())
