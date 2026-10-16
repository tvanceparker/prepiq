"""Configuration writes must use current rows despite earlier REPEATABLE READ snapshots."""

import asyncio
import pytest
from fastapi import HTTPException
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import async_sessionmaker
from tests.food_waste.test_mysql_concurrency import mysql_engine
from app.db.models.restaurants_orm import Restaurant
from app.db.models.employees_orm import Employee
from app.db.models.roles_orm import Role
from app.db.models.permissions_orm import Permission
from app.db.models.role_permissions_orm import RolePermission
from app.schemas.identity.administration_dto import RoleSyncDTO, UpdateEmployeeDTO, CreateEmployeeDTO
from app.services.identity.account_service import AccountService
from app.services.identity.role_administration_service import RoleAdministrationService
from app.services.identity.user_administration_service import UserAdministrationService
from app.services.restaurant.settings_service import RestaurantSettingsService
from app.utils.security import get_password_hash, verify_password

__all__ = ["mysql_engine"]
pytestmark = [pytest.mark.mysql, pytest.mark.asyncio]


async def seed_identity(sessions):
    async with sessions() as db:
        db.add_all(
            [
                Restaurant(
                    restaurant_id=1,
                    name="Kitchen",
                    subscription_tier="full",
                    forecast_length=14,
                    settings={"integration_state": {"cursor": "keep"}},
                ),
                Role(role_id=1, restaurant_id=1, name="Admin"),
                Role(role_id=2, restaurant_id=1, name="Cashier"),
                Permission(permission_id=1, restaurant_id=1, name="employees"),
                Permission(permission_id=2, restaurant_id=1, name="roles"),
                Employee(
                    employee_id=1,
                    restaurant_id=1,
                    role_id=1,
                    name="Chef",
                    email="chef@example.com",
                    username="chef",
                    password_hash=get_password_hash("old-password"),
                    preferences={
                        "theme": "light",
                        "auto_logout_minutes": 30,
                        "retained": True,
                    },
                ),
            ]
        )
        await db.commit()


def repeatable_sessions(engine):
    return async_sessionmaker(
        engine.execution_options(isolation_level="REPEATABLE READ"),
        expire_on_commit=False,
    )


async def test_concurrent_restaurant_json_updates_preserve_other_domain_changes(
    mysql_engine,
):
    sessions = repeatable_sessions(mysql_engine)
    await seed_identity(sessions)
    ready = asyncio.Barrier(2)

    async def update(payload):
        async with sessions() as db:
            await db.execute(select(Restaurant.settings))
            await ready.wait()
            await RestaurantSettingsService(
                db, 1, "full", 1
            ).update_restaurant_settings(payload)
            await db.commit()

    await asyncio.wait_for(
        asyncio.gather(
            update({"inventory_deduction_mode": "real_time"}),
            update({"settings": {"sales_observations": {"2026-10-10": "stockout"}}}),
        ),
        timeout=15,
    )
    async with sessions() as db:
        settings = await db.scalar(select(Restaurant.settings))
        assert settings == {
            "integration_state": {"cursor": "keep"},
            "inventory_deduction_mode": "real_time",
            "sales_observations": {"2026-10-10": "stockout"},
        }


async def test_concurrent_account_preferences_merge_from_current_employee(mysql_engine):
    sessions = repeatable_sessions(mysql_engine)
    await seed_identity(sessions)
    ready = asyncio.Barrier(2)

    async def update(payload):
        async with sessions() as db:
            await db.execute(select(Employee.preferences))
            await ready.wait()
            await AccountService(db, 1, "full", 1).update_preferences(payload)
            await db.commit()

    await asyncio.wait_for(
        asyncio.gather(update({"theme": "dark"}), update({"auto_logout_minutes": 60})),
        timeout=15,
    )
    async with sessions() as db:
        assert await db.scalar(select(Employee.preferences)) == {
            "theme": "dark",
            "auto_logout_minutes": 60,
            "retained": True,
        }


async def test_concurrent_password_changes_cannot_both_verify_old_password(
    mysql_engine,
):
    sessions = repeatable_sessions(mysql_engine)
    await seed_identity(sessions)
    ready = asyncio.Barrier(2)

    async def change(password):
        async with sessions() as db:
            await db.execute(select(Employee.password_hash))
            await ready.wait()
            try:
                await AccountService(db, 1, "full", 1).change_password(
                    "old-password", password
                )
                await db.commit()
                return 200, password
            except HTTPException as error:
                await db.rollback()
                return error.status_code, password

    results = await asyncio.wait_for(
        asyncio.gather(change("first-password"), change("second-password")), timeout=15
    )
    assert sorted(status for status, _ in results) == [200, 403]
    password = next(password for status, password in results if status == 200)
    async with sessions() as db:
        assert verify_password(
            password, await db.scalar(select(Employee.password_hash))
        )


async def test_concurrent_role_creation_produces_one_role_and_one_complete_mapping_set(
    mysql_engine,
):
    sessions = repeatable_sessions(mysql_engine)
    await seed_identity(sessions)
    ready = asyncio.Barrier(2)

    async def sync(permission):
        async with sessions() as db:
            await db.execute(select(Role))
            await ready.wait()
            await RoleAdministrationService(
                db, 1, "full", 1
            ).sync_roles_and_permissions(
                [
                    RoleSyncDTO(
                        name="New",
                        description=permission,
                        permission_names=[permission],
                    )
                ]
            )
            await db.commit()

    await asyncio.wait_for(asyncio.gather(sync("employees"), sync("roles")), timeout=15)
    async with sessions() as db:
        assert (
            await db.scalar(
                select(func.count()).select_from(Role).where(Role.name == "New")
            )
            == 1
        )
        role = (await db.scalars(select(Role).where(Role.name == "New"))).one()
        expected = 1 if role.description == "employees" else 2
        assert (
            await db.scalars(
                select(RolePermission.permission_id).where(
                    RolePermission.role_id == role.role_id
                )
            )
        ).all() == [expected]


async def test_role_deletion_sees_account_assigned_after_earlier_snapshot(mysql_engine):
    sessions = repeatable_sessions(mysql_engine)
    await seed_identity(sessions)
    async with sessions() as deleting, sessions() as creating:
        await deleting.execute(select(Role))
        service = RoleAdministrationService(creating, 1, "full", 1)
        await service.sync_roles_and_permissions(
            [RoleSyncDTO(name="New", permission_names=["roles"])]
        )
        role_id = await creating.scalar(select(Role.role_id).where(Role.name == "New"))
        await UserAdministrationService(creating, 1, "full", 1).update_employee(
            1, UpdateEmployeeDTO(role_id=role_id)
        )
        await UserAdministrationService(creating, 1, "full", 1).create_employee(
            CreateEmployeeDTO(
                name="New",
                email="new@example.com",
                username="new",
                phone=None,
                password="new-password",
                role_id=role_id,
                pay_rate=None,
            )
        )
        await creating.commit()
        await RoleAdministrationService(deleting, 1, "full", 1).delete_role_cleanup(
            role_id
        )
        await deleting.commit()
    async with sessions() as db:
        assert (await db.scalars(select(Employee.role_id))).all() == [None, None]
        assert await db.scalar(select(func.count()).select_from(Employee)) == 2
        assert await db.scalar(select(Role.role_id).where(Role.name == "New")) is None
        assert (await db.scalars(select(RolePermission))).all() == []
