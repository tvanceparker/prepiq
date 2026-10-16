"""Activity reads with tenant-scoped employee names and system-entry support."""

from app.repositories.platform.activity_logs_repo import ActivityLogRepository
from app.schemas.platform.activity_dto import ActivityLogResponse
from app.utils.logger_helpers import log_method


class ActivityQueryService:
    def __init__(self, db, restaurant_id, subscription_tier=None, employee_id=None):
        self.activity_log_repo = ActivityLogRepository(db, restaurant_id, employee_id)

    @log_method("Get Activity Logs")
    async def get_activity_logs(self, skip=0, limit=0):
        rows = await self.activity_log_repo.get_with_employee_names(
            skip=skip, limit=limit
        )
        return [
            ActivityLogResponse(
                activity_id=log.activity_id,
                employee_id=log.employee_id,
                employee_name=name or "Unknown",
                action=log.action,
                details=log.details,
                created_at=log.created_at,
            )
            for log, name in rows
        ]
