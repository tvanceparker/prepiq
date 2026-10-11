from types import SimpleNamespace
import httpx
import pytest
from fastapi import FastAPI
from app.api.dependencies import get_current_user
from app.db.session import get_db
from app.api.v1 import admin_routes, settings_routes, auth_routes


@pytest.mark.asyncio
async def test_existing_configuration_urls_use_focused_owners_and_safe_responses(
    configuration_db,
):
    app = FastAPI()
    for module in [admin_routes, settings_routes, auth_routes]:
        app.include_router(module.router, prefix="/api/v1")

    async def database():
        yield configuration_db

    app.dependency_overrides[get_db] = database
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        restaurant_id=1,
        employee_id=1,
        subscription_tier="full",
        role_id=None,
        username="chef",
        name="Chef",
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        profile = await client.get("/api/v1/admin/tenant_info")
        assert (
            profile.status_code == 200 and profile.json()["subscription_tier"] == "full"
        )
        payload = {
            key: value
            for key, value in profile.json().items()
            if key
            in {
                "name",
                "email",
                "phone",
                "address",
                "city",
                "state",
                "zip_code",
                "hours_of_operation",
            }
        }
        payload["name"] = "Renamed"
        assert (await client.put("/api/v1/admin/tenant_info", json=payload)).json()[
            "name"
        ] == "Renamed"
        settings = await client.get("/api/v1/settings/restaurant_settings")
        assert (
            settings.status_code == 200
            and settings.json()["inventory_deduction_mode"] == "eod"
        )
        assert (
            await client.put(
                "/api/v1/settings/restaurant_settings",
                json={"inventory_deduction_mode": "real_time"},
            )
        ).json()["inventory_deduction_mode"] == "real_time"
        assert (await client.get("/api/v1/settings/account-info")).json()[
            "name"
        ] == "Chef"
        preferences = await client.put(
            "/api/v1/settings/preferences",
            json={"auto_logout_minutes": 60, "theme": "system"},
        )
        assert preferences.json() == {"auto_logout_minutes": 60, "theme": "system"}
        assert (
            await client.post(
                "/api/v1/settings/change_password",
                json={
                    "current_password": "old-password",
                    "new_password": "updated-password",
                },
            )
        ).status_code == 200
        assert (
            await client.post(
                "/api/v1/settings/change_email",
                json={
                    "current_password": "updated-password",
                    "new_email": "updated@example.com",
                },
            )
        ).json() == {"detail": "Email updated successfully"}
        assert (
            await client.post(
                "/api/v1/settings/change_phone",
                json={
                    "current_password": "updated-password",
                    "new_phone": "5551234567",
                },
            )
        ).json() == {"detail": "Phone number updated successfully"}
        assert (await client.get("/api/v1/admin/activity_logs")).status_code == 200
        assert (
            await client.get(
                "/api/v1/admin/check_end_of_day_writes",
                params={"check_date": "2026-10-10"},
            )
        ).json()["overall_status"] == "MISSING_DATA"
        assert (
            await client.get("/api/v1/admin/roles-with-permissions")
        ).status_code == 200
        assert (await client.get("/api/v1/admin/permissions")).status_code == 200
        assert (await client.get("/api/v1/admin/roles")).status_code == 200
        assert (
            await client.put(
                "/api/v1/admin/roles/sync",
                json={
                    "roles": [
                        {
                            "role_id": 2,
                            "name": "Cashier",
                            "permission_names": ["employees"],
                        }
                    ],
                    "deleted_roles": [],
                },
            )
        ).status_code == 200
        create = await client.post(
            "/api/v1/admin/employees",
            json={
                "name": "New",
                "email": "new@example.com",
                "username": "new",
                "phone": None,
                "password": "new-password",
                "role_id": 2,
                "pay_rate": 12.5,
            },
        )
        assert (
            create.status_code == 200 and "password_hash" not in create.json()
        ), create.text
        assert create.json()["pay_rate"] == 12.5
        employee_id = create.json()["employee_id"]
        updated = await client.patch(
            f"/api/v1/admin/employees/{employee_id}", json={"phone": "5559999999"}
        )
        assert updated.status_code == 200 and "password_hash" not in updated.json()
        assert (await client.get("/api/v1/admin/employees")).status_code == 200
        disabled = await client.delete(f"/api/v1/admin/employees/{employee_id}")
        assert disabled.status_code == 200 and disabled.json()["is_active"] is False
        assert (await client.delete("/api/v1/admin/roles/2")).status_code == 200
        assert (await client.delete("/api/v1/admin/roles/3")).status_code == 404
        assert (
            await client.patch("/api/v1/admin/employees/2", json={"name": "stolen"})
        ).status_code == 404


@pytest.mark.asyncio
async def test_configuration_routes_require_authentication():
    app = FastAPI()
    app.include_router(settings_routes.router, prefix="/api/v1")
    app.include_router(admin_routes.router, prefix="/api/v1")
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        assert (
            await client.get("/api/v1/settings/restaurant_settings")
        ).status_code == 401
        assert (await client.get("/api/v1/admin/employees")).status_code == 401
