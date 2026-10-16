from typing import Dict, Optional, List
from datetime import datetime, timedelta
from uuid import uuid4
from app.core.logging import logger
from app.utils.logger_helpers import log_method
from app.repositories.restaurant.restaurants_repo import RestaurantRepository
from app.services.integrations.providers import provider_for_restaurant
from app.services.integrations.sync_summary import build_sync_summary
from app.services.integrations.mapping_service import POSMappingService
from app.services.sales.order_ingestion_service import OrderIngestionService
from app.schemas.sales.order_dto import OrderCreate, OrderItemCreate
from app.schemas.integrations.pos_dto import POSSyncSummaryOut


class POSSyncService:
    """Provider pagination and normalization; sales owns durable ingestion."""

    def __init__(self, db, restaurant_id, subscription_tier, employee_id):
        self.db = db
        self.restaurant_id = restaurant_id
        self.subscription_tier = subscription_tier
        self.restaurant_repo = RestaurantRepository(db, restaurant_id)
        self.mapping_service = POSMappingService(
            db, restaurant_id, subscription_tier, employee_id
        )
        self.ingestion = OrderIngestionService(
            db, restaurant_id, subscription_tier, employee_id
        )

    async def _get_restaurant(self):
        restaurant = await self.restaurant_repo.get_by_id(self.restaurant_id)
        if not restaurant:
            raise ValueError("Restaurant not found")
        return restaurant

    @log_method("POS Integration: Sync Orders")
    async def sync_orders(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        max_pages: int = 10,
    ) -> POSSyncSummaryOut:
        """
        Sync orders from POS provider.

        Args:
            start_date: Start of sync window (defaults to last sync or yesterday)
            end_date: End of sync window (defaults to now)
            max_pages: Maximum pagination pages to fetch

        Returns:
            Sync statistics
        """
        restaurant = await self._get_restaurant()

        if not restaurant.pos_connected or restaurant.pos_provider == "none":
            raise ValueError("No POS provider connected")

        # Default date range
        if not end_date:
            end_date = datetime.utcnow()

        if not start_date:
            if restaurant.pos_last_sync:
                start_date = restaurant.pos_last_sync
            else:
                start_date = end_date - timedelta(days=30)  # Initial sync: last 30 days

        if max_pages < 1 or max_pages > 1000:
            raise ValueError("max_pages must be between 1 and 1000")
        from datetime import timezone

        def utc_naive(value):
            return (
                value.astimezone(timezone.utc).replace(tzinfo=None)
                if value.tzinfo
                else value
            )

        start_date, end_date = utc_naive(start_date), utc_naive(end_date)
        if start_date > end_date:
            raise ValueError("start_date must not be after end_date")
        provider = provider_for_restaurant(restaurant.pos_provider, restaurant)
        sync_id = str(uuid4())

        total_orders_fetched = 0
        total_orders_ingested = 0
        total_items = 0
        duplicate_orders = 0
        failed_orders: List[Dict[str, Optional[str]]] = []
        unmapped_items: set[str] = set()
        deduction_failures: List[str] = []
        cursor = None
        fetch_method = getattr(
            provider, "fetch_orders_with_retry", provider.fetch_orders
        )

        for page in range(max_pages):
            try:
                result = await fetch_method(start_date, end_date, cursor)
            except Exception as exc:
                logger.error(
                    "[POS Integration] Order fetch failed: %s", exc, exc_info=True
                )
                failed_orders.append({"external_id": None, "reason": str(exc)})
                return build_sync_summary(
                    provider=restaurant.pos_provider,
                    sync_id=sync_id,
                    start_date=start_date,
                    end_date=end_date,
                    total_orders_fetched=total_orders_fetched,
                    total_orders_ingested=total_orders_ingested,
                    total_items_synced=total_items,
                    duplicate_orders=duplicate_orders,
                    failed_orders=failed_orders,
                    unmapped_items=sorted(unmapped_items),
                    deduction_failures=deduction_failures,
                    status_override="failed",
                )

            orders = result.get("orders", [])
            total_orders_fetched += len(orders)

            # Transform and insert orders
            for external_order in orders:
                try:
                    order_data = provider.transform_order(external_order)

                    ingest_result = await self.ingest_provider_order(order_data)
                    unmapped_items.update(ingest_result.get("unmapped_items", []))

                    if ingest_result.get("status") == "duplicate":
                        duplicate_orders += 1
                    elif ingest_result.get("status") == "failed":
                        failed_orders.append(
                            {
                                "external_id": ingest_result.get("external_id"),
                                "reason": ingest_result.get("reason", "unknown_error"),
                            }
                        )
                    else:
                        total_orders_ingested += 1
                        total_items += ingest_result.get("items_synced", 0)
                        if ingest_result.get("deduction_state") == "failed":
                            deduction_failures.append(
                                ingest_result.get("external_id") or "unknown"
                            )
                except Exception as e:
                    logger.error(
                        f"[POS Integration] Failed to ingest order: {e}", exc_info=True
                    )
                    failed_orders.append(
                        {
                            "external_id": external_order.get("id"),
                            "reason": str(e),
                        }
                    )

            cursor = result.get("cursor")
            if not cursor:
                break

        if cursor:
            failed_orders.append(
                {"external_id": None, "reason": "pagination_limit_reached"}
            )

        summary = build_sync_summary(
            provider=restaurant.pos_provider,
            sync_id=sync_id,
            start_date=start_date,
            end_date=end_date,
            total_orders_fetched=total_orders_fetched,
            total_orders_ingested=total_orders_ingested,
            total_items_synced=total_items,
            duplicate_orders=duplicate_orders,
            failed_orders=failed_orders,
            unmapped_items=sorted(unmapped_items),
            deduction_failures=deduction_failures,
        )

        # Never skip an unmapped/failed order or an unvisited page on the next sync.
        if summary.status == "success":
            async with self.db.begin_nested():
                current = await self.restaurant_repo.lock_tenant()
                if (
                    current.pos_connected
                    and current.pos_provider == restaurant.pos_provider
                ):
                    previous = current.pos_last_sync
                    if (previous is None or start_date <= previous) and (
                        previous is None or end_date > previous
                    ):
                        await self.restaurant_repo.update(
                            self.restaurant_id,
                            {"pos_last_sync": end_date},
                            for_update=True,
                        )

        logger.info(
            "[POS Integration] Sync summary restaurant=%s sync_id=%s status=%s fetched=%s ingested=%s failed=%s duplicates=%s",
            self.restaurant_id,
            summary.sync_id,
            summary.status,
            summary.total_orders_fetched,
            summary.total_orders_ingested,
            summary.total_orders_failed,
            summary.duplicate_orders,
        )

        return summary

    async def ingest_provider_order(self, order_data):
        """Normalize mappings within the same savepoint as order ingestion."""
        external_id = order_data.get("external_id")
        if not external_id:
            return {
                "status": "failed",
                "external_id": None,
                "reason": "missing_external_id",
                "items_synced": 0,
                "unmapped_items": [],
                "deduction_state": None,
            }
        async with self.db.begin_nested():
            current = await self.restaurant_repo.lock_tenant()
            provider = order_data.get("metadata", {}).get("provider", "square")
            if not current.pos_connected or current.pos_provider != provider:
                raise ValueError("Order provider does not match the active connection")
            duplicate = await self.ingestion.find_duplicate(external_id)
            if duplicate:
                return {**duplicate, "unmapped_items": []}
            provider = order_data.get("metadata", {}).get("provider", "square")
            items, unmapped = [], []
            for item in order_data.get("items", []):
                external_item_id = item.get("external_item_id")
                name = item.get("name")
                menu_item_id = await self.mapping_service.resolve_item(
                    external_item_id, name, provider
                )
                if not menu_item_id:
                    label = (
                        f"{name} ({external_item_id})"
                        if name and external_item_id
                        else name or external_item_id or "Unknown item"
                    )
                    unmapped.append(label)
                    continue
                items.append(
                    OrderItemCreate(
                        menu_item_id=menu_item_id,
                        quantity=item["quantity"],
                        unit_price=item["unit_price"],
                        instructions=item.get("instructions"),
                        modifiers=item.get("modifiers", []),
                    )
                )
            if unmapped or not items:
                return {
                    "status": "failed",
                    "external_id": external_id,
                    "reason": "unmapped_items" if items else "no_mappable_items",
                    "items_synced": 0,
                    "unmapped_items": unmapped,
                    "deduction_state": None,
                }
            order = OrderCreate(
                external_id=external_id,
                sales_channel=order_data.get("sales_channel", "in-house"),
                items=items,
                subtotal=order_data["subtotal"],
                tax=order_data["tax"],
                discount=order_data["discount"],
                total=order_data["total"],
            )
            result = await self.ingestion.ingest_order(
                order, order_data.get("order_timestamp"), provider
            )
            return {**result, "unmapped_items": unmapped}
