from sqlalchemy import and_, select
from app.db.models.employees_orm import Employee
# app/repositories/activity_logs_repo.py

from sqlalchemy.ext.asyncio import AsyncSession
from app.db.models.activity_logs_orm import ActivityLog
from app.repositories.base_repository import BaseRepository


class ActivityLogRepository(BaseRepository):
    def __init__(self, db: AsyncSession, restaurant_id: int, employee_id: int = None):
        super().__init__(db, ActivityLog, restaurant_id, pk_field="activity_id")
        self.employee_id = employee_id

    async def create(self, obj_data: dict):
        obj_dict = self._to_dict(obj_data)
        obj_dict["restaurant_id"] = self.restaurant_id
        obj_dict["employee_id"] = self.employee_id
        obj_dict.pop("created_at", None)

        obj = self.model(**obj_dict)
        self.db.add(obj)

        await self.db.flush()
        await self.db.refresh(obj)
        return obj

    async def get_with_employee_names(self, skip=0, limit=0):
        stmt = (select(self.model, Employee.name)
            .outerjoin(Employee, and_(Employee.employee_id == self.model.employee_id,
                                    Employee.restaurant_id == self.restaurant_id))
            .where(self.model.restaurant_id == self.restaurant_id)
            .order_by(self.model.activity_id).offset(skip))
        if limit > 0:
            stmt = stmt.limit(limit)
        return (await self.db.execute(stmt)).all()
