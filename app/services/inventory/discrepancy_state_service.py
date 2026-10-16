"""Lifecycle of inventory review records linked to a tenant's alert."""

from datetime import datetime
from app.repositories.inventory.inventory_deduction_discrepancies_repo import (
    InventoryDeductionDiscrepancyRepository,
)


class InventoryDiscrepancyStateService:
    def __init__(self, db, restaurant_id, subscription_tier=None, employee_id=None):
        self.db = db
        self.discrepancy_repo = InventoryDeductionDiscrepancyRepository(
            db, restaurant_id
        )

    async def lock_for_alert(self, alert_id):
        # All linked rows, including historical duplicates, share the transition.
        return await self.discrepancy_repo.get_all_by_alert_id(
            alert_id, for_update=True
        )

    async def transition_for_alert(self, alert_id, status, resolved_at=None):
        records = await self.lock_for_alert(alert_id)
        for record in records:
            if record.status == "Resolved":
                continue
            record.status = status
            record.is_acknowledged = True
            if status == "Resolved":
                record.date_resolved = resolved_at or datetime.utcnow()
        await self.db.flush()
