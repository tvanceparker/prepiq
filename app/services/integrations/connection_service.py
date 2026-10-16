from typing import Dict, Any
from fastapi import HTTPException
from app.core.logging import logger
from app.utils.logger_helpers import log_method
from app.repositories.restaurant.restaurants_repo import RestaurantRepository
from app.integrations.pos.encryption_utils import encrypt_token
from app.services.integrations.providers import PROVIDERS, provider_for_restaurant
from app.repositories.integrations.pos_merchant_mappings_repo import POSMerchantMappingsRepository
from app.repositories.platform.activity_logs_repo import ActivityLogRepository
from app.utils.activity_logging import record_activity


class POSConnectionService:
    """Credentials, merchant routing and connection configuration."""

    def __init__(self, db, restaurant_id, subscription_tier, employee_id):
        self.db = db
        self.restaurant_id = restaurant_id
        self.subscription_tier = subscription_tier
        self.employee_id = employee_id
        self.restaurant_repo = RestaurantRepository(db, restaurant_id)
        self.pos_merchant_mappings_repo = POSMerchantMappingsRepository(
            db, restaurant_id
        )
        self.activity_log_repo = ActivityLogRepository(db, restaurant_id, employee_id)

    async def log_activity(self, action, details=None):
        await record_activity(self.activity_log_repo, action, details)

    async def _get_restaurant(self):
        """Fetch restaurant record."""
        restaurant = await self.restaurant_repo.get_by_id(self.restaurant_id)
        if not restaurant:
            raise ValueError("Restaurant not found")
        return restaurant

    @log_method("POS Integration: Get OAuth URL")
    async def get_oauth_authorization_url(
        self, provider: str, redirect_uri: str, state: str
    ) -> str:
        """
        Generate OAuth authorization URL for provider connection.

        Args:
            provider: Provider name ('square', 'toast', 'clover')
            redirect_uri: OAuth callback URL
            state: CSRF protection state token

        Returns:
            OAuth authorization URL
        """
        provider_class = PROVIDERS.get(provider)
        if not provider_class:
            raise ValueError(f"Unsupported provider: {provider}")

        # Initialize provider without credentials (just for URL generation)
        provider_instance = provider_class()
        return provider_instance.get_oauth_url(redirect_uri, state)

    @log_method("POS Integration: Complete OAuth")
    async def complete_oauth_flow(
        self, provider: str, code: str, redirect_uri: str
    ) -> Dict[str, Any]:
        """
        Complete OAuth flow by exchanging code for tokens and storing them.

        Args:
            provider: Provider name
            code: Authorization code from OAuth callback
            redirect_uri: Same redirect URI used in authorization

        Returns:
            Connection status and location info
        """
        provider_class = PROVIDERS.get(provider)
        if not provider_class:
            raise ValueError(f"Unsupported provider: {provider}")

        # Initialize provider
        provider_instance = provider_class()

        # Exchange code for tokens
        token_data = await provider_instance.exchange_code_for_token(code, redirect_uri)

        # For Square, fetch locations to get location_id
        location_id = token_data.get("location_id")
        if not location_id and provider == "square":
            # Update provider with access token
            provider_instance.access_token = token_data["access_token"]
            locations = await provider_instance.get_locations()
            if locations:
                location_id = locations[0]["id"]  # Use first location by default

        # Encrypt tokens before storage
        encrypted_access = encrypt_token(token_data["access_token"])
        encrypted_refresh = encrypt_token(token_data.get("refresh_token"))

        merchant_id = token_data.get("merchant_id")

        async with self.db.begin_nested():
            previous = await self.restaurant_repo.lock_tenant()
            if previous.pos_provider and previous.pos_provider != "none":
                await self.pos_merchant_mappings_repo.delete_by_restaurant(
                    self.restaurant_id, previous.pos_provider
                )
            # Update restaurant record
            await self.restaurant_repo.update(
                self.restaurant_id,
                {
                    "pos_provider": provider,
                    "pos_connected": True,
                    "pos_access_token": encrypted_access,
                    "pos_refresh_token": encrypted_refresh,
                    "pos_location_id": location_id,
                    "pos_merchant_id": merchant_id,
                    "pos_last_sync": None,  # Will be set on first sync
                },
            )

            # Store merchant mapping for webhook routing
            if merchant_id:
                await self.pos_merchant_mappings_repo.upsert_mapping(
                    merchant_id=merchant_id,
                    pos_provider=provider,
                    restaurant_id=self.restaurant_id,
                    location_id=location_id,
                )
                logger.info(
                    f"[POS Integration] Merchant mapping created: "
                    f"{merchant_id} → restaurant {self.restaurant_id}"
                )

        logger.info(
            f"[POS Integration] {provider} connected for restaurant {self.restaurant_id}"
        )

        return {
            "status": "connected",
            "provider": provider,
            "location_id": location_id,
            "merchant_id": merchant_id,
        }

    @log_method("POS Integration: Disconnect")
    async def disconnect_provider(self) -> Dict[str, Any]:
        """Disconnect current POS provider and revoke tokens."""
        async with self.db.begin_nested():
            restaurant = await self.restaurant_repo.lock_tenant()

            if not restaurant.pos_connected or restaurant.pos_provider == "none":
                return {"status": "not_connected"}

            provider_name = restaurant.pos_provider

            # Try to revoke token with provider
            try:
                provider = provider_for_restaurant(provider_name, restaurant)
                await provider.revoke_token()
            except Exception as e:
                logger.warning(f"[POS Integration] Token revocation failed: {e}")

            # Delete merchant mapping
            await self.pos_merchant_mappings_repo.delete_by_restaurant(
                restaurant_id=self.restaurant_id, pos_provider=provider_name
            )

            # Clear credentials from database
            await self.restaurant_repo.update(
                self.restaurant_id,
                {
                    "pos_provider": "none",
                    "pos_connected": False,
                    "pos_access_token": None,
                    "pos_refresh_token": None,
                    "pos_location_id": None,
                    "pos_merchant_id": None,
                    "pos_webhook_secret": None,
                },
            )

        logger.info(
            f"[POS Integration] {provider_name} disconnected for restaurant {self.restaurant_id}"
        )

        return {
            "status": "disconnected",
            "provider": provider_name,
        }

    @log_method("POS Integration: Get Sync Status")
    async def get_sync_status(self) -> Dict[str, Any]:
        """Get current POS integration status and sync info."""
        restaurant = await self._get_restaurant()

        return {
            "connected": restaurant.pos_connected,
            "provider": restaurant.pos_provider,
            "location_id": restaurant.pos_location_id,
            "merchant_id": restaurant.pos_merchant_id,
            "last_sync": (
                restaurant.pos_last_sync.isoformat()
                if restaurant.pos_last_sync
                else None
            ),
            "sync_enabled": restaurant.pos_sync_enabled,
            "sync_orders": restaurant.pos_sync_orders,
            "sync_payments": restaurant.pos_sync_payments,
            "sync_menu": restaurant.pos_sync_menu,
        }

    @log_method("Get POS Mode Settings")
    async def get_pos_mode_settings(self) -> dict:
        """Get the current POS mode configuration for the restaurant."""
        restaurant = await self.restaurant_repo.get_by_id(self.restaurant_id)
        if not restaurant:
            raise HTTPException(status_code=404, detail="Restaurant not found")

        return {
            "pos_mode": restaurant.pos_mode or "none",
            "pos_provider": restaurant.pos_provider or "none",
        }

    @log_method("Update POS Mode Settings")
    async def update_pos_mode_settings(
        self,
        pos_mode: str,
        pos_provider: str = None,
    ) -> dict:
        """
        Update the POS mode configuration.

        Args:
            pos_mode: 'none' or 'external'
            pos_provider: For external mode, the provider name (square, toast, clover)
        """
        if pos_mode not in ("none", "external"):
            raise HTTPException(
                status_code=400, detail="Invalid pos_mode. Must be 'none' or 'external'"
            )

        if pos_mode == "external" and pos_provider not in ("square", "toast", "clover"):
            raise HTTPException(
                status_code=400,
                detail="For external mode, pos_provider must be 'square', 'toast', or 'clover'",
            )

        update_data = {
            "pos_mode": pos_mode,
        }

        # Only set provider if external mode
        if pos_mode == "external":
            update_data["pos_provider"] = pos_provider
        else:
            # Clear provider when switching back to no provider configured.
            update_data["pos_provider"] = "none"

        async with self.db.begin_nested():
            await self.restaurant_repo.lock_tenant()
            await self.restaurant_repo.update(self.restaurant_id, update_data)
            await self.log_activity(
                "pos_mode_updated",
                {
                    "pos_mode": pos_mode,
                    "pos_provider": pos_provider,
                },
            )

        return await self.get_pos_mode_settings()
