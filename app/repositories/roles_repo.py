# app/repositories/roles_repo.py

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from app.repositories.base_repository import BaseRepository
from app.db.models.roles_orm import Role
from app.db.models.employees_orm import Employee
from app.db.models.role_permissions_orm import RolePermission
from typing import Optional

class RoleRepository(BaseRepository):
    def __init__(self, db: AsyncSession, restaurant_id: int):
        self.db = db
        self.restaurant_id = restaurant_id
        super().__init__(db, Role, restaurant_id, pk_field="role_id")
    
    async def get_by_name(self, name: str, *, for_update: bool = False) -> Optional[Role]:
        """Get a role by its name and restaurant_id."""
        stmt = select(Role).filter_by(name=name, restaurant_id=self.restaurant_id)
        if for_update:
            stmt = stmt.with_for_update().execution_options(populate_existing=True)
        result = await self.db.execute(stmt)
        return result.scalars().first()
    
    async def exists(self, role_name: str) -> bool:
        stmt = select(Role).filter_by(name=role_name)
        if self.restaurant_id:
            stmt = stmt.filter_by(restaurant_id=self.restaurant_id)  # if you have restaurant ID in your role model
        result = await self.db.execute(stmt)
        return result.scalars().first() is not None

    async def has_cross_tenant_references(self, role_id: int) -> bool:
        """Inspect references to an owned role without returning another tenant's records."""
        for model, key in [(Employee, Employee.employee_id), (RolePermission, RolePermission.permission_id)]:
            stmt = (select(key).join(Role, Role.role_id == model.role_id).where(
                Role.role_id == role_id, Role.restaurant_id == self.restaurant_id,
                model.restaurant_id != self.restaurant_id,
            ).limit(1).with_for_update())
            if (await self.db.execute(stmt)).first() is not None:
                return True
        return False
