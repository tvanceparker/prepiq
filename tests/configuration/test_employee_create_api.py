"""Normal account creation does not require a legacy POS login code."""

from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select

from app.api.dependencies import get_current_user
from app.api.v1.admin_routes import router
from app.db.models.employees_orm import Employee
from app.db.session import get_db
from app.utils.security import verify_password


@pytest.mark.asyncio
async def test_create_employee_without_login_code_persists_through_real_request_boundary(
    configuration_db,
):
    application = FastAPI()
    application.include_router(router, prefix="/api/v1")

    async def database():
        try:
            yield configuration_db
            await configuration_db.commit()
        except Exception:
            await configuration_db.rollback()
            raise

    application.dependency_overrides[get_db] = database
    application.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        restaurant_id=1,
        employee_id=1,
        subscription_tier="full",
        role_id=1,
        username="chef",
        name="Chef",
    )
    payload = {
        "name": "New Operator",
        "email": "operator@example.com",
        "username": "new-operator",
        "phone": None,
        "password": "synthetic-account-password",
        "role_id": 2,
        "pay_rate": 12.5,
    }
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=application), base_url="http://test"
    ) as client:
        response = await client.post("/api/v1/admin/employees", json=payload)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["login_code"] is None
    assert body["restaurant_id"] == 1 and body["role_id"] == 2
    assert "password" not in body and "password_hash" not in body
    employee = await configuration_db.scalar(
        select(Employee).where(Employee.employee_id == body["employee_id"])
    )
    assert employee.login_code is None and employee.username == payload["username"]
    assert verify_password(payload["password"], employee.password_hash)
    assert (await configuration_db.get(Employee, 2)).name == "Other Chef"
