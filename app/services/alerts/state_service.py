"""Notification records and terminal lifecycle; domain repairs live elsewhere."""

from datetime import datetime
from fastapi import HTTPException
from app.repositories.alerts.alerts_repo import AlertRepository
from app.repositories.identity.employees_repo import EmployeeRepository
from app.repositories.platform.activity_logs_repo import ActivityLogRepository
from app.services.inventory.discrepancy_state_service import (
    InventoryDiscrepancyStateService,
)
from app.services.alerts.operator_copy import normalize_alert, normalize_severity
from app.utils.serialization import to_dict
from app.utils.activity_logging import record_activity
from app.utils.logger_helpers import log_method


class AlertStateService:
    def __init__(self, db, restaurant_id, subscription_tier=None, employee_id=None):
        self.db = db
        self.restaurant_id = restaurant_id
        self.alert_repo = AlertRepository(db, restaurant_id)
        self.employee_repo = EmployeeRepository(db, restaurant_id)
        self.activity_repo = ActivityLogRepository(db, restaurant_id, employee_id)
        self.discrepancy_state = InventoryDiscrepancyStateService(
            db, restaurant_id, subscription_tier, employee_id
        )

    @log_method("Create Alert")
    async def record_alert(
        self, alert_type, message, severity, employee_id=None, role=None, meta=None
    ):
        async with self.db.begin_nested():
            if employee_id is not None and not await self.employee_repo.get_by_id(
                employee_id
            ):
                raise HTTPException(400, "Employee not found for this restaurant")
            alert = await self.alert_repo.create(
                {
                    "alert_type": alert_type,
                    "message": message,
                    "severity": normalize_severity(severity),
                    "employee_id": employee_id,
                    "role": role or "system",
                    "meta": meta,
                    "status": "Active",
                    "is_acknowledged": False,
                }
            )
            return alert

    async def create_alert(
        self, alert_type, message, severity, employee_id=None, role=None, meta=None
    ):
        alert = await self.record_alert(
            alert_type, message, severity, employee_id, role, meta
        )
        return normalize_alert(to_dict(alert))

    async def resolve_low_stock_alerts(self, ingredient_id):
        async with self.db.begin_nested():
            count = 0
            for candidate in await self.alert_repo.get_open_low_stock_alerts(
                ingredient_id
            ):
                alert = await self.get_alert_for_update(candidate.alert_id)
                if alert and alert.status != "Resolved":
                    await self.resolve_alert(alert.alert_id)
                    count += 1
            return count

    async def get_active_alerts(self, skip=0, limit=50):
        alerts = await self.alert_repo.get_by_status(
            ["Active", "Acknowledged"], skip, limit
        )
        return [normalize_alert(to_dict(alert)) for alert in alerts]

    async def get_all_alerts(self, skip=0, limit=50):
        alerts = await self.alert_repo.get_all(skip=skip, limit=limit)
        return [normalize_alert(to_dict(alert)) for alert in alerts]

    async def get_active_alert_count(self):
        # The existing badge counts Active only; acknowledged alerts remain listed.
        return await self.alert_repo.count_by_status("Active")

    async def get_alert_for_update(self, alert_id):
        """Lock in the same discrepancy -> alert order as stock reconciliation."""
        known = await self.alert_repo.get_by_id(alert_id)
        # Type is immutable. Non-inventory notifications have no review lifecycle;
        # their current query may already hold the alert lock (low-stock dedup).
        if known is None or known.alert_type == "Inventory:DeductionFailed":
            await self.discrepancy_state.lock_for_alert(alert_id)
        return await self.alert_repo.get_by_id(alert_id, for_update=True)

    @log_method("Refresh Open Alert")
    async def refresh_open_alert(self, alert_id, *, message, meta, severity=None):
        async with self.db.begin_nested():
            alert = await self.get_alert_for_update(alert_id)
            if not alert or alert.status == "Resolved":
                return None
            alert.message = message
            alert.meta = meta
            if severity is not None:
                alert.severity = normalize_severity(severity)
            await self.db.flush()
            return normalize_alert(to_dict(alert))

    async def _transition(self, alert_id, status):
        async with self.db.begin_nested():
            alert = await self.get_alert_for_update(alert_id)
            if not alert:
                return None
            # Resolved is terminal, including late acknowledgments and retries.
            if alert.status == "Resolved" and (
                status != "Resolved" or alert.date_resolved
            ):
                return normalize_alert(to_dict(alert))
            if alert.status == status:
                if status == "Acknowledged":
                    return normalize_alert(to_dict(alert))
            alert.status = status
            if status == "Resolved":
                alert.date_resolved = datetime.utcnow()
            else:
                alert.is_acknowledged = True
            if alert.alert_type == "Inventory:DeductionFailed":
                await self.discrepancy_state.transition_for_alert(
                    alert_id, status, alert.date_resolved
                )
            await self.db.flush()
            # Return the persisted timestamp precision, so a retry is identical.
            await self.db.refresh(alert)
            await record_activity(
                self.activity_repo,
                "Resolve Alert" if status == "Resolved" else "Acknowledge Alert",
                {
                    "alert_id": alert_id,
                    "status": status,
                    "date_resolved": alert.date_resolved,
                },
            )
            return normalize_alert(to_dict(alert))

    @log_method("Resolve Alert")
    async def resolve_alert(self, alert_id):
        return await self._transition(alert_id, "Resolved")

    @log_method("Acknowledge Alert")
    async def acknowledge_alert(self, alert_id):
        return await self._transition(alert_id, "Acknowledged")
