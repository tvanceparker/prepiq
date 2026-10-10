import base64
import hashlib
import hmac
import json
from datetime import datetime
from unittest.mock import AsyncMock
import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select, func
from app.db.models.restaurants_orm import Restaurant
from app.db.models.pos_merchant_mappings_orm import POSMerchantMapping
from app.db.models.orders_orm import Order
from app.db.models.sales_orm import Sales
from app.integrations.pos.square_provider import SquareProvider
from app.integrations.pos.encryption_utils import encrypt_token
from app.services.integrations.webhook_service import POSWebhookService
from app.services.integrations.providers import provider_for_restaurant
from app.api.v1.pos_webhooks import router
from app.db.session import get_db

URL = "https://example.com/webhook"
KEY = "asdf1234"


def signature(body):
    return base64.b64encode(
        hmac.new(KEY.encode(), URL.encode() + body, hashlib.sha256).digest()
    ).decode()


def external_order():
    return {
        "id": "sq1",
        "location_id": "loc1",
        "created_at": "2026-04-20T01:00:00Z",
        "line_items": [
            {
                "catalog_object_id": "item1",
                "name": "Burger",
                "quantity": "2",
                "base_price_money": {"amount": 1000},
            }
        ],
        "total_money": {"amount": 2200},
        "total_tax_money": {"amount": 200},
    }


def payload():
    return {
        "merchant_id": "merchant1",
        "type": "order.created",
        "event_id": "event1",
        "data": {
            "type": "order",
            "id": "sq1",
            "object": {"order_created": {"order_id": "sq1"}},
        },
    }


@pytest.fixture
def square_env(monkeypatch):
    monkeypatch.setenv("SQUARE_WEBHOOK_SIGNATURE_KEY", KEY)
    monkeypatch.setenv("SQUARE_WEBHOOK_NOTIFICATION_URL", URL)


def test_signature_matches_official_vector_and_rejects_tampering(
    square_env, monkeypatch
):
    provider = SquareProvider()
    # Published Square example uses the exact notification URL, key and body.
    assert provider.verify_webhook_signature(
        b'{"hello":"world"}', "2kRE5qRU2tR+tBGlDwMEw2avJ7QM4ikPYD/PJ3bd9Og="
    )
    body = json.dumps(payload()).encode()
    assert provider.verify_webhook_signature(body, signature(body))
    assert not provider.verify_webhook_signature(body + b" ", signature(body))
    assert not provider.verify_webhook_signature(body, "wrong")
    monkeypatch.delenv("SQUARE_WEBHOOK_NOTIFICATION_URL")
    assert not SquareProvider().verify_webhook_signature(body, signature(body))


@pytest.mark.asyncio
async def test_square_order_retrieval_and_normalization(square_env, monkeypatch):
    requests = []

    async def respond(request):
        requests.append(request)
        return httpx.Response(200, json={"order": external_order()})

    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        "app.integrations.pos.square_provider.httpx.AsyncClient",
        lambda: real_client(transport=httpx.MockTransport(respond)),
    )
    provider = SquareProvider(access_token="token")
    event = provider.parse_webhook_event(payload())
    raw_order = await provider.get_webhook_order(event)
    normalized = provider.transform_order(raw_order)
    assert requests[0].url.path == "/v2/orders/sq1"
    assert requests[0].headers["authorization"] == "Bearer token"
    assert (
        normalized["items"][0]["quantity"] == 2
        and normalized["items"][0]["unit_price"] == 10
    )
    assert (
        normalized["subtotal"] == 20 and normalized["metadata"]["provider"] == "square"
    )
    assert (
        await provider.get_webhook_order({"object": external_order()})
        == external_order()
    )


@pytest.mark.asyncio
async def test_dispatch_uses_real_tier_verifies_before_writes_and_replays(
    sales_db, square_env, monkeypatch
):
    restaurant = await sales_db.get(Restaurant, 1)
    restaurant.pos_merchant_id = "merchant1"
    restaurant.pos_location_id = "loc1"
    restaurant.pos_access_token = encrypt_token("token")
    sales_db.add(
        POSMerchantMapping(
            restaurant_id=1,
            merchant_id="merchant1",
            pos_provider="square",
            location_id="loc1",
        )
    )
    await sales_db.commit()
    assert provider_for_restaurant("square", restaurant).access_token == "token"
    provider = SquareProvider(access_token="token")
    provider.get_webhook_order = AsyncMock(return_value=external_order())
    monkeypatch.setattr(
        "app.services.integrations.webhook_service.provider_for_restaurant",
        lambda *args: provider,
    )
    deduction = AsyncMock(return_value=True)
    monkeypatch.setattr(
        "app.services.inventory.deduction_service.InventoryDeductionHelper.is_real_time_enabled",
        deduction,
    )
    data = payload()
    body = json.dumps(data).encode()
    with pytest.raises(ValueError, match="signature"):
        await POSWebhookService.dispatch(sales_db, "square", data, "wrong", body)
    assert await sales_db.scalar(select(func.count()).select_from(Order)) == 0
    provider.get_webhook_order.assert_not_awaited()
    result = await POSWebhookService.dispatch(
        sales_db, "square", data, signature(body), body
    )
    assert result["action"] == "order_ingested"
    deduction.assert_not_awaited()  # Basic restaurant is not hardcoded to Full.
    replay = await POSWebhookService.dispatch(
        sales_db, "square", data, signature(body), body
    )
    assert replay["action"] == "duplicate_ignored"
    assert await sales_db.scalar(select(func.count()).select_from(Sales)) == 1
    assert (await sales_db.scalars(select(Order.employee_id))).one() is None
    provider.get_webhook_order.return_value = {
        **external_order(),
        "id": "sq2",
        "location_id": "other",
    }
    ignored = await POSWebhookService.dispatch(
        sales_db, "square", data, signature(body), body
    )
    assert ignored["reason"] == "location_mismatch"


@pytest.mark.asyncio
async def test_square_route_uses_official_header_and_handles_payload_errors(
    sales_db, square_env
):
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")

    async def database():
        yield sales_db

    app.dependency_overrides[get_db] = database
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        assert (
            await client.post("/api/v1/webhooks/pos/square", json=payload())
        ).status_code == 401
        headers = {"x-square-hmacsha256-signature": "test"}
        assert (
            await client.post(
                "/api/v1/webhooks/pos/square", content="invalid", headers=headers
            )
        ).status_code == 400
        assert (
            await client.post("/api/v1/webhooks/pos/square", json=[], headers=headers)
        ).status_code == 400
        assert (
            await client.post("/api/v1/webhooks/pos/square", json={}, headers=headers)
        ).status_code == 400
        assert (
            await client.post(
                "/api/v1/webhooks/pos/square", json=payload(), headers=headers
            )
        ).status_code == 404
        assert (await client.post("/api/v1/webhooks/pos/toast", json={})).json() == {
            "status": "not_implemented",
            "provider": "toast",
        }


@pytest.mark.asyncio
async def test_ignored_payment_and_mismatched_provider(
    sales_db, square_env, monkeypatch
):
    provider = SquareProvider()
    monkeypatch.setattr(
        "app.services.integrations.webhook_service.provider_for_restaurant",
        lambda *args: provider,
    )
    service = POSWebhookService(sales_db, 1, "basic", None)
    for kind, expected in [
        ("payment.created", "processed"),
        ("customer.created", "ignored"),
    ]:
        data = {"type": kind}
        body = json.dumps(data).encode()
        result = await service.handle_webhook_event(
            "square", data, signature(body), body
        )
        assert result["status"] == expected
    with pytest.raises(ValueError, match="mismatch"):
        await service.handle_webhook_event("toast", {}, "test", b"{}")
