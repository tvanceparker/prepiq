"""Composite role-permission persistence; the caller owns commit/rollback."""

from sqlalchemy import delete, select
from app.repositories.base_repository import BaseRepository
from app.db.models.role_permissions_orm import RolePermission
from app.db.models.roles_orm import Role


class RolePermissionRepository(BaseRepository):
    def __init__(self, db, restaurant_id=None):
        super().__init__(db, RolePermission, restaurant_id, pk_field="role_id")

    def _query(self):
        stmt = select(RolePermission)
        if self.restaurant_id is not None:
            stmt = stmt.join(RolePermission.role).where(
                RolePermission.restaurant_id == self.restaurant_id,
                Role.restaurant_id == self.restaurant_id,
            )
        return stmt

    async def get_by_role_id(self, role_id, *, for_update=False):
        stmt = self._query().where(RolePermission.role_id == role_id)
        if for_update:
            stmt = stmt.with_for_update().execution_options(populate_existing=True)
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_by_permission_id(self, permission_id):
        return list(
            (
                await self.db.execute(
                    self._query().where(RolePermission.permission_id == permission_id)
                )
            )
            .scalars()
            .all()
        )

    async def delete_by_role_and_permission(self, role_id, permission_id):
        mapping = (
            (
                await self.db.execute(
                    self._query()
                    .where(
                        RolePermission.role_id == role_id,
                        RolePermission.permission_id == permission_id,
                    )
                    .with_for_update()
                    .execution_options(populate_existing=True)
                )
            )
            .scalars()
            .first()
        )
        if mapping is not None:
            await self.db.delete(mapping)
            await self.db.flush()

    async def delete_all_for_role(self, role_id):
        # Retained for the supported permission maintenance caller, without a mid-workflow commit.
        await self.db.execute(
            delete(RolePermission).where(
                RolePermission.role_id == role_id,
                RolePermission.restaurant_id == self.restaurant_id,
                RolePermission.role_id.in_(
                    select(Role.role_id).where(Role.restaurant_id == self.restaurant_id)
                ),
            )
        )
        await self.db.flush()

    async def exists(self, role_id, permission_id):
        return (
            await self.db.execute(
                self._query().where(
                    RolePermission.role_id == role_id,
                    RolePermission.permission_id == permission_id,
                )
            )
        ).scalars().first() is not None
