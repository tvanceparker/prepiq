"""The extracted handlers preserve client URLs, response schemas and error mapping."""
from collections import Counter

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.api.dependencies import get_purchase_order_service
from app.api.v1.purchasing_routes import router
from tests.purchasing.helpers import draft, item


@pytest_asyncio.fixture
async def client(service):
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    app.dependency_overrides[get_purchase_order_service] = lambda: service
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client


@pytest.mark.asyncio
async def test_api_draft_lifecycle_and_all_seven_endpoints(client):
    root = "/api/v1/inventory/purchase_orders"
    created = await client.post(root, json={"supplier_id": 301, "expected_delivery_date": "2026-04-08",
                                           "items": [item()], "notes": "Operator note"})
    assert created.status_code == 200
    order_id = created.json()["order_id"]
    assert created.json()["total_order_price"] == 14
    listed = await client.get(root, params={"status": "cart", "supplier_id": 301})
    detail = await client.get(f"{root}/{order_id}")
    assert listed.status_code == detail.status_code == 200
    assert listed.json() == [detail.json()]
    assert detail.json()["notes"] == "Operator note"
    assert detail.json()["items"][0]["pack_count"] == 2
    added = await client.post(f"{root}/{order_id}/items", json=item(quantity_ordered=2))
    assert added.status_code == 200
    assert added.json()["order_total_price"] == 21
    item_id = added.json()["order_item_id"]
    updated = await client.patch(f"{root}/{order_id}/items/{item_id}", json={"unit_price": 4})
    assert updated.status_code == 200
    assert updated.json()["order_total_price"] == 22
    removed = await client.delete(f"{root}/{order_id}/items/{item_id}")
    assert removed.status_code == 200
    assert removed.json()["order_total_price"] == 14
    deleted = await client.delete(f"{root}/{order_id}")
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
    assert (await client.get(f"{root}/{order_id}")).status_code == 404


@pytest.mark.asyncio
@pytest.mark.parametrize("method,path,payload,expected", [
    ("GET", "/999", None, 404),
    ("POST", "/999/items", item(), 400),
    ("PATCH", "/999/items/999", {"unit_price": 1}, 404),
    ("DELETE", "/999/items/999", None, 400),
    ("DELETE", "/999", None, 400),
])
async def test_missing_entities_keep_http_error_contract(client, method, path, payload, expected):
    response = await client.request(method, "/api/v1/inventory/purchase_orders" + path, json=payload)
    assert response.status_code == expected
    assert "not found" in response.json()["detail"]


@pytest.mark.asyncio
@pytest.mark.parametrize("operation", ["add", "update", "remove", "delete"])
async def test_api_rejects_non_draft_mutations(client, service, operation):
    created = await draft(service)
    order_id = created["order_id"]
    detail = await service.get_purchase_order_detail(order_id)
    item_id = detail["items"][0]["order_item_id"]
    await service.update_purchase_order_status(order_id, "pending")
    root = f"/api/v1/inventory/purchase_orders/{order_id}"
    requests = {
        "add": ("POST", f"{root}/items", item()),
        "update": ("PATCH", f"{root}/items/{item_id}", {"unit_price": 99}),
        "remove": ("DELETE", f"{root}/items/{item_id}", None),
        "delete": ("DELETE", root, None),
    }
    method, path, payload = requests[operation]
    response = await client.request(method, path, json=payload)
    assert response.status_code == 400
    assert "only draft purchase orders" in response.json()["detail"]


def test_main_registers_each_extracted_endpoint_once():
    from main import app

    registrations = Counter((method, route.path) for route in app.routes
                            for method in getattr(route, "methods", []))
    root = "/api/v1/inventory/purchase_orders"
    for key in [("POST", root), ("GET", root), ("GET", root + "/{order_id}"),
                ("POST", root + "/{order_id}/items"),
                ("PATCH", root + "/{order_id}/items/{order_item_id}"),
                ("DELETE", root + "/{order_id}/items/{order_item_id}"),
                ("DELETE", root + "/{order_id}"),
                ("POST", root + "/{order_id}/receive"),
                ("PATCH", root + "/{order_id}/status")]:
        assert registrations[key] == 1
