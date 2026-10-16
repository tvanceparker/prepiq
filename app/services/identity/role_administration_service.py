"""Tenant-scoped role administration with atomic sync and canonical cleanup."""

from fastapi import HTTPException
from app.repositories.platform.activity_logs_repo import ActivityLogRepository
from app.repositories.identity.employees_repo import EmployeeRepository
from app.repositories.identity.permissions_repo import PermissionRepository
from app.repositories.restaurant.restaurants_repo import RestaurantRepository
from app.repositories.identity.role_permissions_repo import RolePermissionRepository
from app.repositories.identity.roles_repo import RoleRepository
from app.schemas.identity.administration_dto import DeleteRoleResponseDTO, PermissionDTO, PermissionOut, RoleOutDTO, RoleSyncDTO, RoleWithPermissionsDTO
from app.utils.activity_logging import record_activity
from app.utils.logger_helpers import log_method


class RoleAdministrationService:
    def __init__(self, db, restaurant_id, subscription_tier=None, employee_id=None):
        self.db = db
        self.restaurant_repo = RestaurantRepository(db, restaurant_id)
        self.role_repo = RoleRepository(db, restaurant_id)
        self.permission_repo = PermissionRepository(db, restaurant_id)
        self.role_permission_repo = RolePermissionRepository(db, restaurant_id)
        self.employee_repo = EmployeeRepository(db, restaurant_id)
        self.activity_log_repo = ActivityLogRepository(db, restaurant_id, employee_id)

    @log_method("Get All Roles with Permissions")
    async def get_all_roles_with_permissions(self):
        result = []
        for role in await self.role_repo.get_all():
            permissions = []
            for mapping in await self.role_permission_repo.get_by_role_id(role.role_id):
                permission = await self.permission_repo.get_by_id(mapping.permission_id)
                if permission is not None:
                    permissions.append(
                        PermissionDTO(
                            permission_id=permission.permission_id,
                            name=permission.name,
                            description=permission.description or "",
                        )
                    )
            result.append(
                RoleWithPermissionsDTO(
                    role_id=role.role_id,
                    name=role.name,
                    description=role.description or "",
                    permissions=permissions,
                )
            )
        return result

    @log_method("List All Permissions")
    async def list_all_permissions(self):
        return [
            PermissionOut.model_validate(permission)
            for permission in await self.permission_repo.get_all()
        ]

    @log_method("List Roles")
    async def get_roles(self):
        return [
            RoleOutDTO.model_validate(role) for role in await self.role_repo.get_all()
        ]

    async def _replace_permissions(self, role_id, permission_ids):
        current = {
            mapping.permission_id
            for mapping in await self.role_permission_repo.get_by_role_id(
                role_id, for_update=True
            )
        }
        desired = set(permission_ids)
        for permission_id in sorted(current - desired):
            await self.role_permission_repo.delete_by_role_and_permission(
                role_id, permission_id
            )
        for permission_id in sorted(desired - current):
            await self.role_permission_repo.create(
                {"role_id": role_id, "permission_id": permission_id}
            )
        await record_activity(
            self.activity_log_repo,
            "set_permissions_for_role",
            {
                "role_id": role_id,
                "added_permissions": sorted(desired - current),
                "removed_permissions": sorted(current - desired),
            },
        )

    async def _delete_role(self, role):
        if await self.role_repo.has_cross_tenant_references(role.role_id):
            raise HTTPException(409, "Role has inconsistent tenant references")
        await self.role_permission_repo.delete_all_for_role(role.role_id)
        for employee in await self.employee_repo.get_by_role_id(
            role.role_id, for_update=True
        ):
            await self.employee_repo.update(
                employee.employee_id, {"role_id": None}, for_update=True
            )
        await self.role_repo.delete(role.role_id, for_update=True)
        await self.db.flush()
        await record_activity(
            self.activity_log_repo, "deleted_role_cleanup", {"role_id": role.role_id}
        )

    @log_method("Sync Roles and Permissions")
    async def sync_roles_and_permissions(
        self, roles: list[RoleSyncDTO], deleted_role_names=None
    ):
        names = [role.name for role in roles]
        deleted_names = set(deleted_role_names or [])
        if len(names) != len(set(names)) or set(names) & deleted_names:
            raise HTTPException(
                400, "Role names must be unique and cannot be both updated and deleted"
            )
        async with self.db.begin_nested():
            await self.restaurant_repo.lock_tenant()
            # Current locking reads work even when the caller previously established a snapshot.
            existing = {
                name: await self.role_repo.get_by_name(name, for_update=True)
                for name in sorted(set(names) | deleted_names)
            }
            permissions = {}
            for name in sorted(
                {name for role in roles for name in role.permission_names}
            ):
                permission = await self.permission_repo.get_by_name(
                    name, for_update=True
                )
                if permission is None:
                    raise HTTPException(400, f"Permission '{name}' does not exist")
                permissions[name] = permission.permission_id
            for data in roles:
                old = existing[data.name]
                if data.role_id is not None and (
                    old is None or old.role_id != data.role_id
                ):
                    raise HTTPException(
                        400, "Role ID does not match this restaurant's role"
                    )
            for name in sorted(deleted_names):
                if existing[name] is not None:
                    await self._delete_role(existing[name])
            for data in roles:
                role = existing[data.name]
                if role is None:
                    role = await self.role_repo.create(
                        {"name": data.name, "description": data.description}
                    )
                else:
                    await self.role_repo.update(
                        role.role_id, {"description": data.description}, for_update=True
                    )
                await self._replace_permissions(
                    role.role_id, [permissions[name] for name in data.permission_names]
                )
            await record_activity(self.activity_log_repo, "synced_roles_permissions")
        return {"detail": "Roles and permissions synced"}

    @log_method("Delete Role Cleanup")
    async def delete_role_cleanup(self, role_id):
        async with self.db.begin_nested():
            await self.restaurant_repo.lock_tenant()
            role = await self.role_repo.get_by_id(role_id, for_update=True)
            if role is None:
                raise HTTPException(404, "Role not found")
            await self._delete_role(role)
        return DeleteRoleResponseDTO(
            detail=f"Role {role_id} deleted with cleanup: permissions removed, employees unassigned"
        )
