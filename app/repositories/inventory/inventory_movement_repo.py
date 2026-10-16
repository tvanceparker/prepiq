"""Tenant-scoped stock movement reporting queries."""
from sqlalchemy import select, func
from app.repositories.base_repository import BaseRepository
from app.db.models.inventory_lot_orm import InventoryLot
from app.db.models.inventory_usage_log_orm import InventoryUsageLog


class InventoryMovementRepository(BaseRepository):
    def __init__(self, db, restaurant_id):
        super().__init__(db, InventoryUsageLog, restaurant_id, pk_field="usage_id")

    async def list_receipts(self, start_date, end_date, ingredient_id=None):
        query = select(InventoryLot).where(
            InventoryLot.restaurant_id == self.restaurant_id,
            InventoryLot.delivery_date >= start_date, InventoryLot.delivery_date <= end_date,
        )
        if ingredient_id:
            query = query.where(InventoryLot.ingredient_id == ingredient_id)
        return (await self.db.execute(query)).scalars().all()

    async def list_usage(self, start_date, end_date, ingredient_id=None):
        query = select(InventoryUsageLog).where(
            InventoryUsageLog.restaurant_id == self.restaurant_id,
            func.date(InventoryUsageLog.used_date) >= start_date,
            func.date(InventoryUsageLog.used_date) <= end_date,
        )
        if ingredient_id:
            query = query.where(InventoryUsageLog.ingredient_id == ingredient_id)
        return (await self.db.execute(query)).scalars().all()

    async def list_usage_after(self, end_date, ingredient_id):
        return (await self.db.execute(select(InventoryUsageLog).where(
            InventoryUsageLog.restaurant_id == self.restaurant_id,
            InventoryUsageLog.ingredient_id == ingredient_id,
            func.date(InventoryUsageLog.used_date) > end_date,
        ))).scalars().all()
