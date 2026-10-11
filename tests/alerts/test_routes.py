from types import SimpleNamespace
from unittest.mock import AsyncMock
import httpx
import pytest
from fastapi import FastAPI
from app.api.dependencies import (
    get_current_user,
    get_alert_recovery_service,
    get_alert_service,
)
from app.api.v1.alert_routes import router
from app.db.session import get_db
from tests.alerts.helpers import alert, sale


@pytest.mark.asyncio
async def test_existing_alert_urls_shapes_and_domain_dependencies(sales_db):
    db = sales_db
    application = FastAPI()
    application.include_router(router, prefix="/api/v1")

    async def database():
        yield db

    application.dependency_overrides[get_db] = database
    application.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        username="chef",
        restaurant_id=1,
        subscription_tier="full",
        employee_id=None,
        role_id=None,
    )
    recorded = await sale(db)
    repair = await alert(
        db, "DataQuality:MissingChannel", meta={"sale_id": recorded.sale_id}
    )
    foreign = await alert(db, tenant=2)
    foreign_id, repair_id = foreign.alert_id, repair.alert_id
    await db.commit()
    transport = httpx.ASGITransport(app=application)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://test/api/v1/alerts"
    ) as client:
        created = await client.post(
            "/create",
            json={
                "alert_type": "Custom:Notice",
                "message": "Notice",
                "severity": "info",
            },
        )
        assert created.status_code == 200, created.text
        payload = created.json()
        assert {
            "alert_id",
            "restaurant_id",
            "title",
            "action_label",
            "description",
            "status",
            "severity",
        } <= payload.keys()
        identity = payload["alert_id"]
        acknowledged = await client.post(f"/{identity}/acknowledge")
        assert (
            acknowledged.status_code == 200
            and acknowledged.json()["status"] == "Acknowledged"
        )
        active = await client.get("/active")
        assert active.status_code == 200 and len(active.json()) == 2
        assert (await client.get("/active_count")).json() == {"count": 1}
        assert (
            len((await client.get("/get_all", params={"skip": 1, "limit": 1})).json())
            == 1
        )
        assert (await client.get("/get_all", params={"limit": 201})).status_code == 422
        resolved = await client.post(f"/{identity}/resolve")
        assert (
            resolved.status_code == 200 and resolved.json()["date_resolved"] is not None
        )
        assert (await client.post(f"/{identity}/acknowledge")).json()[
            "status"
        ] == "Resolved"
        for action in ["resolve", "acknowledge"]:
            assert (await client.post(f"/{foreign_id}/{action}")).status_code == 404
        invalid = await client.post(f"/{repair_id}/fix", json={})
        assert invalid.status_code == 400
        fixed = await client.post(
            f"/{repair_id}/fix", json={"sales_channel": "Delivery"}
        )
        assert fixed.status_code == 200 and fixed.json() == {
            "status": "success",
            "alert_id": str(repair_id),
        }
        assert (await client.post(f"/{foreign_id}/fix", json={})).status_code == 400
        assert (await client.post("/invalid/fix", json={})).status_code == 400
        application.dependency_overrides[get_alert_recovery_service] = (
            lambda: SimpleNamespace(
                fix_alert=AsyncMock(side_effect=RuntimeError("Recovery unavailable"))
            )
        )
        assert (await client.post(f"/{repair_id}/fix", json={})).status_code == 500
        application.dependency_overrides[get_alert_service] = lambda: SimpleNamespace(
            get_active_alert_count=AsyncMock(
                side_effect=RuntimeError("Read unavailable")
            )
        )
        assert (await client.get("/active_count")).status_code == 500
