"""Waste retry identities and the stock locks protecting their movements."""
from sqlalchemy import select
from app.repositories.base_repository import BaseRepository
from app.db.models.inventory_orm import Inventory
from app.db.models.inventory_lot_orm import InventoryLot
from app.db.models.waste_report_orm import WasteReport


class InventoryWasteRepository(BaseRepository):
    def __init__(self, db, restaurant_id):
        super().__init__(db, WasteReport, restaurant_id, pk_field="report_id")

    async def lock_stock(self, ingredient_id=None, batch_recipe_id=None):
        predicate = Inventory.ingredient_id == ingredient_id if ingredient_id else Inventory.inventory_id.in_(
            select(InventoryLot.inventory_id).where(
                InventoryLot.restaurant_id == self.restaurant_id,
                InventoryLot.batch_recipe_id == batch_recipe_id))
        await self.db.execute(select(Inventory).where(
            Inventory.restaurant_id == self.restaurant_id, predicate,
        ).order_by(Inventory.inventory_id).with_for_update().execution_options(populate_existing=True))

    async def get_by_request_key(self, key):
        return (await self.db.execute(select(WasteReport).where(
            WasteReport.restaurant_id == self.restaurant_id, WasteReport.request_key == key,
        ).with_for_update().execution_options(populate_existing=True))).scalar_one_or_none()
