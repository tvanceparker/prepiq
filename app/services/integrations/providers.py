"""Supported POS adapter construction and credential decryption."""

from app.integrations.pos import SquareProvider
from app.integrations.pos.encryption_utils import decrypt_token

PROVIDERS = {"square": SquareProvider}


def provider_for_restaurant(name, restaurant, environment="production"):
    provider = PROVIDERS.get(name)
    if provider is None:
        raise ValueError(f"Unsupported POS provider: {name}")
    return provider(
        access_token=decrypt_token(restaurant.pos_access_token),
        refresh_token=decrypt_token(restaurant.pos_refresh_token),
        location_id=restaurant.pos_location_id,
        merchant_id=restaurant.pos_merchant_id,
        environment=environment,
    )
