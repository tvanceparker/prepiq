from unittest.mock import AsyncMock
import pytest
from fastapi import HTTPException
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from app.db.models.employees_orm import Employee
from app.db.models.roles_orm import Role
from app.db.models.role_permissions_orm import RolePermission
from app.db.models.permissions_orm import Permission
from app.schemas.identity.administration_dto import CreateEmployeeDTO, UpdateEmployeeDTO, RoleSyncDTO
from app.services.identity.role_administration_service import RoleAdministrationService
from app.services.identity.user_administration_service import UserAdministrationService
from app.repositories.identity.role_permissions_repo import RolePermissionRepository
from app.utils.security import verify_password

pytestmark = pytest.mark.asyncio


def new_employee(**overrides):
    return CreateEmployeeDTO(
        name="New Chef",
        email="new@example.com",
        username="new-chef",
        phone=None,
        password="new-password",
        role_id=1,
        pay_rate=15,
        **overrides
    )


async def test_user_administration_preserves_account_contract_and_tenant(
    configuration_db,
):
    db = configuration_db
    service = UserAdministrationService(db, 1, "full", 1)
    created = await service.create_employee(new_employee())
    assert "password_hash" not in created
    employee_id = created["employee_id"]
    assert verify_password(
        "new-password",
        await db.scalar(
            select(Employee.password_hash).where(Employee.employee_id == employee_id)
        ),
    )
    updated = await service.update_employee(
        employee_id,
        UpdateEmployeeDTO(password="replacement-password", role_id=2, name="Updated"),
    )
    assert updated["role_id"] == 2 and updated["name"] == "Updated"
    assert verify_password(
        "replacement-password",
        await db.scalar(
            select(Employee.password_hash).where(Employee.employee_id == employee_id)
        ),
    )
    assert (
        await service.update_employee(employee_id, UpdateEmployeeDTO(role_id=None))
    )["role_id"] is None
    assert (await service.disable_employee(employee_id))["is_active"] is False
    assert {row.employee_id for row in await service.get_all_employees()} == {
        1,
        employee_id,
    }
    await db.rollback()
    assert await db.scalar(select(func.count()).select_from(Employee)) == 2


@pytest.mark.parametrize(
    "operation",
    [
        "create",
        "foreign_update",
        "foreign_disable",
        "foreign_role",
        "empty_password",
        "unsupported_update",
        "unsupported_create",
    ],
)
async def test_user_invalid_writes_are_rejected(configuration_db, operation):
    service = UserAdministrationService(configuration_db, 1, "full", 1)
    with pytest.raises(HTTPException):
        if operation == "create":
            data = new_employee().model_copy(update={"role_id": 3})
            await service.create_employee(data)
        elif operation == "foreign_update":
            await service.update_employee(2, UpdateEmployeeDTO(name="Taken"))
        elif operation == "foreign_disable":
            await service.disable_employee(2)
        elif operation == "foreign_role":
            await service.update_employee(1, UpdateEmployeeDTO(role_id=3))
        elif operation == "empty_password":
            await service.update_employee(1, UpdateEmployeeDTO(password=None))
        elif operation == "unsupported_update":
            await service.update_employee(1, {"restaurant_id": 2})
        else:
            await service.create_employee(
                {**new_employee().model_dump(), "restaurant_id": 2}
            )
    assert (
        await configuration_db.scalar(
            select(Employee.name).where(Employee.employee_id == 2)
        )
        == "Other Chef"
    )


async def test_role_queries_handle_nullable_descriptions_and_scope(configuration_db):
    service = RoleAdministrationService(configuration_db, 1, "full", 1)
    assert {row.name for row in await service.get_roles()} == {"Admin", "Cashier"}
    assert {row.name for row in await service.list_all_permissions()} == {
        "roles",
        "employees",
    }
    rows = await service.get_all_roles_with_permissions()
    assert rows[0].description == ""
    assert rows[0].permissions[0].description == ""
    assert [permission.name for permission in rows[0].permissions] == ["employees"]


async def test_role_sync_replaces_mappings_and_deletes_using_canonical_cleanup(
    configuration_db,
):
    db = configuration_db
    service = RoleAdministrationService(db, 1, "full", 1)
    result = await service.sync_roles_and_permissions(
        [
            RoleSyncDTO(
                role_id=2,
                name="Cashier",
                description="Can edit roles",
                permission_names=["roles", "roles"],
            ),
            RoleSyncDTO(name="New", permission_names=["employees"]),
        ],
        ["Admin"],
    )
    assert result == {"detail": "Roles and permissions synced"}
    assert (
        await db.scalar(select(Employee.role_id).where(Employee.employee_id == 1))
        is None
    )
    assert await db.scalar(select(Role.role_id).where(Role.role_id == 1)) is None
    assert (
        await db.scalar(
            select(RolePermission.permission_id).where(RolePermission.role_id == 2)
        )
        == 2
    )
    assert (
        await db.scalar(
            select(RolePermission.permission_id).where(RolePermission.role_id == 3)
        )
        == 3
    )
    await db.rollback()
    assert (
        await db.scalar(select(Employee.role_id).where(Employee.employee_id == 1)) == 1
    )
    assert (
        await db.scalar(
            select(RolePermission.permission_id).where(RolePermission.role_id == 1)
        )
        == 1
    )


@pytest.mark.parametrize(
    "roles,deleted",
    [
        ([RoleSyncDTO(name="New", permission_names=["foreign"])], ["Admin"]),
        ([RoleSyncDTO(role_id=3, name="Admin", permission_names=[])], []),
        ([RoleSyncDTO(name="Admin", permission_names=[])], ["Admin"]),
        (
            [
                RoleSyncDTO(name="Same", permission_names=[]),
                RoleSyncDTO(name="Same", permission_names=[]),
            ],
            [],
        ),
    ],
)
async def test_invalid_role_batch_changes_nothing(configuration_db, roles, deleted):
    with pytest.raises(HTTPException) as denied:
        await RoleAdministrationService(
            configuration_db, 1, "full", 1
        ).sync_roles_and_permissions(roles, deleted)
    assert denied.value.status_code == 400
    assert await configuration_db.scalar(select(func.count()).select_from(Role)) == 3
    assert (
        await configuration_db.scalar(
            select(Employee.role_id).where(Employee.employee_id == 1)
        )
        == 1
    )


async def test_late_role_batch_failure_rolls_back_earlier_deletion_and_mapping_changes(
    configuration_db,
):
    db = configuration_db
    service = RoleAdministrationService(db, 1, "full", 1)
    service.role_permission_repo.create = AsyncMock(
        side_effect=RuntimeError("mapping write failed")
    )
    # The caller's unrelated work must survive a failed service savepoint.
    chef = await db.get(Employee, 1)
    chef.phone = "caller-edit"
    await db.flush()
    with pytest.raises(RuntimeError, match="mapping write failed"):
        await service.sync_roles_and_permissions(
            [
                RoleSyncDTO(name="Cashier", permission_names=["roles"]),
            ],
            ["Admin"],
        )
    assert (
        await db.scalar(select(Employee.role_id).where(Employee.employee_id == 1)) == 1
    )
    assert (
        await db.scalar(select(Employee.phone).where(Employee.employee_id == 1))
        == "caller-edit"
    )
    assert (
        await db.scalar(
            select(RolePermission.permission_id).where(RolePermission.role_id == 1)
        )
        == 1
    )
    assert await db.scalar(select(func.count()).select_from(Role)) == 3
    await db.commit()


async def test_delete_role_preserves_loaded_employees_and_rejects_foreign_roles(
    configuration_db,
):
    db = configuration_db
    loaded_role = (
        await db.scalars(
            select(Role).where(Role.role_id == 1).options(selectinload(Role.employees))
        )
    ).one()
    assert [employee.employee_id for employee in loaded_role.employees] == [1]
    service = RoleAdministrationService(db, 1, "full", 1)
    with pytest.raises(HTTPException) as denied:
        await service.delete_role_cleanup(3)
    assert denied.value.status_code == 404
    response = await service.delete_role_cleanup(1)
    assert "employees unassigned" in response.detail
    assert await db.scalar(select(func.count()).select_from(Employee)) == 2
    assert (
        await db.scalar(select(Employee.role_id).where(Employee.employee_id == 1))
        is None
    )
    assert (
        await db.scalar(
            select(RolePermission.permission_id).where(RolePermission.role_id == 1)
        )
        is None
    )
    await db.rollback()
    assert (
        await db.scalar(select(Employee.role_id).where(Employee.employee_id == 1)) == 1
    )


async def test_mapping_removal_flushes_without_committing_other_work(configuration_db):
    db = configuration_db
    repository = RolePermissionRepository(db, 1)
    assert await repository.exists(1, 1)
    assert not await repository.exists(3, 3)
    assert [row.role_id for row in await repository.get_by_permission_id(1)] == [1]
    await repository.delete_by_role_and_permission(3, 3)
    await repository.delete_by_role_and_permission(1, 1)
    await db.rollback()
    assert await repository.exists(1, 1)
    await repository.delete_all_for_role(3)
    assert (
        await db.scalar(
            select(RolePermission.permission_id).where(RolePermission.role_id == 3)
        )
        == 3
    )


async def test_foreign_permission_is_not_reported_even_with_corrupt_mapping(
    configuration_db,
):
    db = configuration_db
    db.add(RolePermission(role_id=1, permission_id=3, restaurant_id=1))
    await db.flush()
    from app.services.identity.auth_service import AuthService

    _, permissions = await AuthService(db).get_current_user_info(1, 1)
    assert permissions == ["employees"]
    assert [
        p.name
        for p in (
            await RoleAdministrationService(
                db, 1, "full", 1
            ).get_all_roles_with_permissions()
        )[0].permissions
    ] == ["employees"]
    # Missing permissions are also tolerated on read; legacy data remains reviewable.
    await db.execute(Permission.__table__.delete().where(Permission.permission_id == 1))
    assert (
        await RoleAdministrationService(
            db, 1, "full", 1
        ).get_all_roles_with_permissions()
    )[0].permissions == []


async def test_mapping_replacement_failure_restores_previous_permissions(
    configuration_db,
):
    db = configuration_db
    service = RoleAdministrationService(db, 1, "full", 1)
    service.role_permission_repo.create = AsyncMock(
        side_effect=RuntimeError("new mapping failed")
    )
    with pytest.raises(RuntimeError, match="new mapping failed"):
        await service.sync_roles_and_permissions(
            [
                RoleSyncDTO(
                    role_id=1,
                    name="Admin",
                    description="Changed",
                    permission_names=["roles"],
                )
            ]
        )
    assert await db.scalar(select(Role.description).where(Role.role_id == 1)) is None
    assert (
        await db.scalars(
            select(RolePermission.permission_id).where(RolePermission.role_id == 1)
        )
    ).all() == [1]
    await db.commit()


async def test_delete_role_failure_restores_mappings_and_account_assignment(
    configuration_db,
):
    db = configuration_db
    service = RoleAdministrationService(db, 1, "full", 1)
    service.role_repo.delete = AsyncMock(
        side_effect=RuntimeError("role deletion failed")
    )
    with pytest.raises(RuntimeError, match="role deletion failed"):
        await service.delete_role_cleanup(1)
    assert (
        await db.scalar(select(Employee.role_id).where(Employee.employee_id == 1)) == 1
    )
    assert (
        await db.scalar(
            select(RolePermission.permission_id).where(RolePermission.role_id == 1)
        )
        == 1
    )
    await db.commit()


@pytest.mark.parametrize("kind", ["employee", "mapping"])
async def test_corrupt_foreign_references_block_role_deletion_without_cross_tenant_writes(
    configuration_db, kind
):
    db = configuration_db
    if kind == "employee":
        await db.execute(
            Employee.__table__.update()
            .where(Employee.employee_id == 2)
            .values(role_id=1)
        )
    else:
        db.add(RolePermission(role_id=1, permission_id=3, restaurant_id=2))
    await db.flush()
    with pytest.raises(HTTPException) as rejected:
        await RoleAdministrationService(db, 1, "full", 1).delete_role_cleanup(1)
    assert rejected.value.status_code == 409
    assert (
        await db.scalar(select(Employee.role_id).where(Employee.employee_id == 1)) == 1
    )
    assert (
        await db.scalar(
            select(RolePermission.permission_id).where(
                RolePermission.role_id == 1, RolePermission.restaurant_id == 1
            )
        )
        == 1
    )
    assert await db.scalar(select(Role.name).where(Role.role_id == 1)) == "Admin"
