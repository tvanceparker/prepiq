import json
from unittest.mock import AsyncMock
import pytest
from fastapi import HTTPException
from sqlalchemy import select
from app.db.models.employees_orm import Employee
from app.db.models.activity_logs_orm import ActivityLog
from app.services.identity.account_service import AccountService
from app.services.identity.auth_service import AuthService
from app.utils.security import verify_password, decode_token_claims

pytestmark = pytest.mark.asyncio


async def test_credentials_require_current_password_and_do_not_record_secrets(
    configuration_db,
):
    db = configuration_db
    service = AccountService(db, 1, "full", 1)
    with pytest.raises(HTTPException) as denied:
        await service.change_password("wrong", "new-password")
    assert denied.value.status_code == 403
    assert verify_password(
        "old-password",
        await db.scalar(
            select(Employee.password_hash).where(Employee.employee_id == 1)
        ),
    )
    assert await service.change_password("old-password", "new-password") == {
        "detail": "Password updated successfully"
    }
    assert await service.change_email("new-password", "changed@example.com") == {
        "email": "changed@example.com"
    }
    assert await service.change_phone("new-password", "5551234567") == {
        "phone": "5551234567"
    }
    logs = (await db.scalars(select(ActivityLog))).all()
    assert [log.action for log in logs] == [
        "password_changed",
        "email_changed",
        "phone_changed",
    ]
    assert "new-password" not in json.dumps([log.details for log in logs])
    await db.rollback()
    assert (
        await db.scalar(select(Employee.email).where(Employee.employee_id == 1))
        == "chef@example.com"
    )


@pytest.mark.parametrize(
    "method,args",
    [
        ("change_email", ("wrong", "new@example.com")),
        ("change_phone", ("wrong", "1234567890")),
    ],
)
async def test_other_credential_changes_reject_wrong_password(
    configuration_db, method, args
):
    with pytest.raises(HTTPException) as denied:
        await getattr(AccountService(configuration_db, 1, "full", 1), method)(*args)
    assert denied.value.status_code == 403


async def test_account_preferences_preserve_other_values_and_reject_unowned_keys(
    configuration_db,
):
    service = AccountService(configuration_db, 1, "full", 1)
    assert await service.update_preferences({"theme": "dark"}) == {
        "theme": "dark",
        "auto_logout_minutes": 30,
        "retained": "keep",
    }
    for payload in [
        {"restaurant_id": 2},
        {"theme": "bogus"},
        {"auto_logout_minutes": -1},
        {"auto_logout_minutes": True},
    ]:
        with pytest.raises(HTTPException):
            await service.update_preferences(payload)
    assert (await service.get_employee_account_info())["preferences"]["theme"] == "dark"


async def test_account_without_role_or_restaurant_uses_nullable_contract(
    configuration_db,
):
    db = configuration_db
    await db.execute(
        Employee.__table__.update()
        .where(Employee.employee_id == 1)
        .values(role_id=None)
    )
    db.expire_all()
    info = await AccountService(db, 1, "full", 1).get_employee_account_info()
    assert info["role"] is None and info["restaurant_name"] == "Kitchen"
    service = AccountService(db, 1, "full", 1)
    service.restaurant_repo.get_by_id = AsyncMock(return_value=None)
    info = await service.get_employee_account_info()
    assert info["restaurant_name"] is None and info["restaurant_latitude"] is None


async def test_missing_foreign_and_disabled_accounts_do_not_mutate(configuration_db):
    for employee_id in [2, 999]:
        service = AccountService(configuration_db, 1, "full", employee_id)
        with pytest.raises(HTTPException) as missing:
            await service.change_password("other-password", "new-password")
        assert missing.value.status_code == 404
    await configuration_db.execute(
        Employee.__table__.update()
        .where(Employee.employee_id == 1)
        .values(is_active=False)
    )
    configuration_db.expire_all()
    with pytest.raises(HTTPException) as disabled:
        await AccountService(configuration_db, 1, "full", 1).get_employee_account_info()
    assert disabled.value.status_code == 403


async def test_login_me_and_logout_use_tenant_account_and_current_role(
    configuration_db,
):
    db = configuration_db
    auth = AuthService(db)
    user, token, tier, expires = await auth.authenticate_and_create_token(
        " chef ", "old-password"
    )
    assert user.employee_id == 1 and tier == "full" and expires > 0
    assert decode_token_claims(token)["restaurant_id"] == 1
    assert (await auth.get_current_user_info(1, 2)) == (None, [])
    current, permissions = await auth.get_current_user_info(1, 1)
    assert current.employee_id == 1 and permissions == ["employees"]
    await db.execute(
        Employee.__table__.update()
        .where(Employee.employee_id == 1)
        .values(role_id=None)
    )
    db.expire_all()
    current, permissions = await auth.get_current_user_info(1, 1)
    assert current.role_id is None and permissions == []
    await auth.logout(1, 1, "chef")
    assert (await db.scalars(select(ActivityLog.details))).all() == [
        "User chef logged in",
        "User chef logged out",
    ]


async def test_disabled_login_and_me_reject_accounts_and_bad_hash_is_safe(
    configuration_db,
):
    db = configuration_db
    auth = AuthService(db)
    assert await auth.authenticate_and_create_token("", "anything") == (
        None,
        None,
        None,
        None,
    )
    assert await auth.authenticate_and_create_token("chef", "wrong") == (
        None,
        None,
        None,
        None,
    )
    await db.execute(
        Employee.__table__.update()
        .where(Employee.employee_id == 1)
        .values(password_hash="invalid-hash")
    )
    db.expire_all()
    assert await auth.authenticate_and_create_token("chef", "anything") == (
        None,
        None,
        None,
        None,
    )
    await db.execute(
        Employee.__table__.update()
        .where(Employee.employee_id == 1)
        .values(is_active=False)
    )
    db.expire_all()
    assert await auth.authenticate_and_create_token("chef", "anything") == (
        None,
        None,
        None,
        None,
    )
    assert await auth.get_current_user_info(1, 1) == (None, [])
