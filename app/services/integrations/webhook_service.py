from typing import Dict, Any
from fastapi import HTTPException
from app.core.logging import logger
from app.utils.logger_helpers import log_method
from app.repositories.restaurant.restaurants_repo import RestaurantRepository
from app.services.integrations.providers import provider_for_restaurant
from app.services.integrations.sync_service import POSSyncService
from app.repositories.integrations.pos_merchant_mappings_repo import POSMerchantMappingsRepository


class POSWebhookService:
    """Explicit cross-tenant merchant routing, then tenant-scoped processing."""

    def __init__(self, db, restaurant_id, subscription_tier, employee_id):
        self.db = db
        self.restaurant_id = restaurant_id
        self.restaurant_repo = RestaurantRepository(db, restaurant_id)
        self.sync_service = POSSyncService(
            db, restaurant_id, subscription_tier, employee_id
        )

    async def _get_restaurant(self):
        restaurant = await self.restaurant_repo.get_by_id(self.restaurant_id)
        if not restaurant or not restaurant.pos_connected:
            raise ValueError("No POS provider connected")
        return restaurant

    @classmethod
    async def dispatch(cls, db, provider, payload, signature, raw_body):
        merchant_id = payload.get("merchant_id")
        if not merchant_id:
            raise HTTPException(
                status_code=400, detail="Missing merchant_id in payload"
            )
        # This named lookup is intentionally cross-tenant: the signature is verified
        # before any mapping, order, sales, or inventory write is permitted.
        mapping = await POSMerchantMappingsRepository(db).get_by_merchant_id(
            merchant_id, provider
        )
        if not mapping:
            raise HTTPException(
                status_code=404, detail="No restaurant found for merchant_id"
            )
        restaurant = await RestaurantRepository(db, mapping.restaurant_id).get_by_id(
            mapping.restaurant_id
        )
        if not restaurant:
            raise HTTPException(status_code=404, detail="Restaurant not found")
        service = cls(db, mapping.restaurant_id, restaurant.subscription_tier, None)
        return await service.handle_webhook_event(
            provider, payload, signature, raw_body
        )

    @log_method("POS Integration: Handle Webhook")
    async def handle_webhook_event(
        self, provider: str, payload: Dict[str, Any], signature: str, raw_body: bytes
    ) -> Dict[str, Any]:
        """
        Process incoming webhook event from POS provider.

        Args:
            provider: Provider name
            payload: Parsed JSON payload
            signature: Webhook signature header
            raw_body: Raw request body for signature verification

        Returns:
            Processing result
        """
        restaurant = await self._get_restaurant()

        if restaurant.pos_provider != provider:
            raise ValueError(
                f"Webhook provider mismatch: expected {restaurant.pos_provider}, got {provider}"
            )

        provider_instance = provider_for_restaurant(provider, restaurant)

        # Verify signature
        if not provider_instance.verify_webhook_signature(raw_body, signature):
            raise ValueError("Invalid webhook signature")

        # Parse event
        event = provider_instance.parse_webhook_event(payload)
        event_type = event.get("event_type", "")

        logger.info(f"[POS Integration] Processing webhook event: {event_type}")

        # Handle different event types
        if "order" in event_type.lower():
            # Order created/updated
            order_obj = await provider_instance.get_webhook_order(event)
            if (
                restaurant.pos_location_id
                and order_obj.get("location_id") != restaurant.pos_location_id
            ):
                return {
                    "status": "ignored",
                    "event_type": event_type,
                    "reason": "location_mismatch",
                }
            if order_obj:
                order_data = provider_instance.transform_order(order_obj)
                ingest_result = await self.sync_service.ingest_provider_order(
                    order_data
                )
                action = "order_ingested"
                if ingest_result.get("status") == "duplicate":
                    action = "duplicate_ignored"
                elif ingest_result.get("status") == "failed":
                    action = "order_skipped"
                return {
                    "status": "processed",
                    "event_type": event_type,
                    "action": action,
                    "ingest_result": ingest_result,
                }

        elif "payment" in event_type.lower():
            # Payment processed
            # Future: update payment records
            return {
                "status": "processed",
                "event_type": event_type,
                "action": "payment_logged",
            }

        return {"status": "ignored", "event_type": event_type}
