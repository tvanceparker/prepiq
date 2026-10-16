"""Atomic physical write-off of the remainder after a lot's last usable day."""

from datetime import date, datetime
from decimal import Decimal
from app.repositories.inventory.inventory_lot_repo import InventoryLotRepository
from app.db.models.inventory_lot_orm import LotStatus
from app.utils.unit_conversion import convert_unit


class InventoryExpiryService:
    def __init__(self, db, restaurant_id, subscription_tier=None, employee_id=None):
        self.db = db
        self.restaurant_id = restaurant_id
        self.inventory_lot_repo = InventoryLotRepository(db, restaurant_id)

    async def write_off_expired_lots(self, target_date: date) -> None:
        """Expiry is the last usable day; atomically write off its EOD remainder."""
        from sqlalchemy import select
        from app.db.models.inventory_orm import Inventory
        from app.db.models.inventory_lot_orm import InventoryLot
        from app.db.models.inventory_usage_log_orm import InventoryUsageLog
        from app.services.inventory.consumption_service import remaining_quantity

        expired = await self.inventory_lot_repo.get_expired_available_lots(target_date)
        for candidate in sorted(
            expired, key=lambda lot: (lot.inventory_id, lot.lot_id)
        ):
            async with self.db.begin_nested():
                inventory = (
                    await self.db.execute(
                        select(Inventory)
                        .where(
                            Inventory.restaurant_id == self.restaurant_id,
                            Inventory.inventory_id == candidate.inventory_id,
                        )
                        .with_for_update()
                        .execution_options(populate_existing=True)
                    )
                ).scalar_one_or_none()
                lot = (
                    await self.db.execute(
                        select(InventoryLot)
                        .where(
                            InventoryLot.restaurant_id == self.restaurant_id,
                            InventoryLot.lot_id == candidate.lot_id,
                        )
                        .with_for_update()
                        .execution_options(populate_existing=True)
                    )
                ).scalar_one_or_none()
                if not inventory or not lot:
                    raise ValueError(
                        f"Expired lot {candidate.lot_id} has missing stock identity"
                    )
                if getattr(lot.status, "value", lot.status) != "available":
                    continue
                logs = (
                    (
                        await self.db.execute(
                            select(InventoryUsageLog)
                            .where(
                                InventoryUsageLog.restaurant_id == self.restaurant_id,
                                InventoryUsageLog.lot_id == lot.lot_id,
                            )
                            .with_for_update()
                            .execution_options(populate_existing=True)
                        )
                    )
                    .unique()
                    .scalars()
                    .all()
                )
                remaining = remaining_quantity(lot, logs)
                amount = convert_unit(remaining, lot.unit, inventory.unit)
                available = Decimal(str(inventory.quantity_on_hand or 0))
                if amount > available:
                    raise ValueError(
                        f"Expired lot {lot.lot_id} balance exceeds stock; reconcile before EOD"
                    )
                if amount > 0:
                    inventory.quantity_on_hand = available - amount
                    self.db.add(
                        InventoryUsageLog(
                            restaurant_id=self.restaurant_id,
                            inventory_id=inventory.inventory_id,
                            ingredient_id=lot.ingredient_id,
                            lot_id=lot.lot_id,
                            used_quantity=remaining,
                            unit=lot.unit,
                            usage_type="spoilage",
                            reference_type="lot",
                            reference_id=lot.lot_id,
                            used_date=datetime.utcnow(),
                            business_date=target_date,
                            notes=f"Auto-expired during EOD for {target_date.isoformat()}",
                        )
                    )
                lot.status = LotStatus.expired
                await self.db.flush()
