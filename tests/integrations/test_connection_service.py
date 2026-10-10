from unittest.mock import AsyncMock
import pytest
from sqlalchemy import select
from app.db.models.restaurants_orm import Restaurant
from app.db.models.pos_merchant_mappings_orm import POSMerchantMapping
from app.integrations.pos.encryption_utils import decrypt_token
from app.services.integrations.connection_service import POSConnectionService
from app.services.integrations.providers import provider_for_restaurant


class Provider:
    def get_oauth_url(self, redirect_uri, state):
        return f"https://provider.test/authorize?state={state}"

    async def exchange_code_for_token(self, code, redirect_uri):
        return {
            "access_token": "access-test",
            "refresh_token": "refresh-test",
            "merchant_id": "merchant1",
        }

    async def get_locations(self):
        return [{"id": "location1"}]

    async def revoke_token(self):
        return True


def service(db, tenant=1):
    return POSConnectionService(db, tenant, "basic", None)


@pytest.mark.asyncio
async def test_oauth_connection_encrypted_tokens_and_disconnect(sales_db, monkeypatch):
    monkeypatch.setitem(
        __import__(
            "app.services.integrations.providers", fromlist=["PROVIDERS"]
        ).PROVIDERS,
        "square",
        Provider,
    )
    svc = service(sales_db)
    assert (
        await svc.get_oauth_authorization_url(
            "square", "https://test/callback", "state1"
        )
        == "https://provider.test/authorize?state=state1"
    )
    result = await svc.complete_oauth_flow("square", "code", "https://test/callback")
    assert result["merchant_id"] == "merchant1" and result["location_id"] == "location1"
    restaurant = await sales_db.get(Restaurant, 1)
    assert restaurant.pos_access_token != "access-test"
    assert decrypt_token(restaurant.pos_access_token) == "access-test"
    assert decrypt_token(restaurant.pos_refresh_token) == "refresh-test"
    mapping = (await sales_db.scalars(select(POSMerchantMapping))).one()
    assert mapping.restaurant_id == 1 and mapping.location_id == "location1"
    assert (await svc.get_sync_status())["connected"]
    assert (await svc.get_pos_mode_settings())["pos_provider"] == "square"
    monkeypatch.setattr(
        "app.services.integrations.connection_service.provider_for_restaurant",
        lambda *args: Provider(),
    )
    assert (await svc.disconnect_provider())["status"] == "disconnected"
    assert (await svc.disconnect_provider())["status"] == "not_connected"
    assert (await sales_db.scalars(select(POSMerchantMapping))).all() == []
    assert restaurant.pos_access_token is None and not restaurant.pos_connected


@pytest.mark.asyncio
async def test_merchant_cannot_be_reassigned_and_connection_rolls_back(
    sales_db, monkeypatch
):
    monkeypatch.setitem(
        __import__(
            "app.services.integrations.providers", fromlist=["PROVIDERS"]
        ).PROVIDERS,
        "square",
        Provider,
    )
    await service(sales_db).complete_oauth_flow(
        "square", "code", "https://test/callback"
    )
    await sales_db.commit()
    with pytest.raises(ValueError, match="another restaurant"):
        await service(sales_db, 2).complete_oauth_flow(
            "square", "code", "https://test/callback"
        )
    restaurant = await sales_db.get(Restaurant, 2)
    assert not restaurant.pos_connected and restaurant.pos_access_token is None
    assert (await sales_db.scalars(select(POSMerchantMapping.restaurant_id))).all() == [
        1
    ]


@pytest.mark.asyncio
async def test_connection_mapping_failure_rolls_back_credentials(sales_db, monkeypatch):
    monkeypatch.setitem(
        __import__(
            "app.services.integrations.providers", fromlist=["PROVIDERS"]
        ).PROVIDERS,
        "square",
        Provider,
    )
    svc = service(sales_db)
    svc.pos_merchant_mappings_repo.upsert_mapping = AsyncMock(
        side_effect=RuntimeError("mapping insert failed")
    )
    with pytest.raises(RuntimeError):
        await svc.complete_oauth_flow("square", "code", "https://test/callback")
    restaurant = await sales_db.get(Restaurant, 1)
    assert restaurant.pos_access_token is None
    assert (await sales_db.scalars(select(POSMerchantMapping))).all() == []


@pytest.mark.asyncio
async def test_modes_and_unsupported_provider(sales_db):
    svc = service(sales_db)
    with pytest.raises(ValueError):
        await svc.get_oauth_authorization_url("bad", "url", "state")
    with pytest.raises(ValueError):
        await svc.complete_oauth_flow("bad", "code", "url")
    with pytest.raises(ValueError):
        provider_for_restaurant("bad", None)
    for mode, provider in [("internal", None), ("external", "bad")]:
        from fastapi import HTTPException

        with pytest.raises(HTTPException):
            await svc.update_pos_mode_settings(mode, provider)
    result = await svc.update_pos_mode_settings("external", "square")
    assert result == {"pos_mode": "external", "pos_provider": "square"}
    assert await svc.update_pos_mode_settings("none") == {
        "pos_mode": "none",
        "pos_provider": "none",
    }
