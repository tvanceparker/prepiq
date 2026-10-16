"""Order persistence and actual demand ingestion in caller-owned transactions."""

from decimal import Decimal
from app.repositories.sales.orders_repo import OrdersRepository
from app.repositories.sales.order_items_repo import OrderItemsRepository
from app.repositories.sales.order_item_modifiers_repo import OrderItemModifiersRepository
from app.repositories.catalog.menu_items_repo import MenuItemRepository
from app.repositories.restaurant.restaurants_repo import RestaurantRepository
from app.services.sales.mutation_service import SalesMutationService
from app.services.sales.validation import sales_timestamp, sales_quantity, sales_channel
from app.services.inventory.deduction_service import InventoryDeductionHelper
from app.utils.subscription_tiers import is_full_service_tier
from app.core.logging import logger
from app.utils.logger_helpers import log_method


class OrderIngestionService:
    def __init__(self, db, restaurant_id, subscription_tier, employee_id):
        self.db = db
        self.restaurant_id = restaurant_id
        self.subscription_tier = subscription_tier
        self.employee_id = employee_id
        self.order_repo = OrdersRepository(db, restaurant_id)
        self.item_repo = OrderItemsRepository(db, restaurant_id)
        self.modifier_repo = OrderItemModifiersRepository(db, restaurant_id)
        self.menu_repo = MenuItemRepository(db, restaurant_id)
        self.restaurant_repo = RestaurantRepository(db, restaurant_id)
        self.sales = SalesMutationService(
            db, restaurant_id, subscription_tier, employee_id
        )
        self.inventory = InventoryDeductionHelper(
            db, restaurant_id, subscription_tier, employee_id
        )

    async def find_duplicate(self, external_id):
        order = await self.order_repo.get_by_external_id(external_id, for_update=True)
        if not order:
            return None
        return {
            "status": "duplicate",
            "external_id": external_id,
            "reason": "already_processed",
            "order_id": order.order_id,
            "items_synced": 0,
            "deduction_state": order.inventory_deduction_state,
        }

    @log_method("Create Order")
    async def create_order(self, order, timestamp=None, provider=None):
        async with self.db.begin_nested():
            restaurant = await self.restaurant_repo.lock_tenant()
            timestamp, _ = sales_timestamp(timestamp, restaurant)
            if not order.items:
                raise ValueError("Order requires items")
            for item in order.items:
                if sales_quantity(item.quantity) <= 0:
                    raise ValueError("Order quantities must be positive")
                menu_item = await self.menu_repo.get_by_id(
                    item.menu_item_id, for_update=True
                )
                if not menu_item or not menu_item.is_active:
                    raise ValueError("Active menu item not found for this restaurant")
            for value in (order.subtotal, order.tax, order.discount, order.total):
                amount = Decimal(str(value))
                if not amount.is_finite() or amount < 0:
                    raise ValueError("Order totals must be finite and nonnegative")
            created = await self.order_repo.create(
                {
                    "external_id": order.external_id,
                    "employee_id": self.employee_id,
                    "order_timestamp": timestamp,
                    "order_status": "open",
                    "sales_channel": sales_channel(order.sales_channel),
                    "subtotal": order.subtotal,
                    "tax": order.tax,
                    "discount": order.discount,
                    "total": order.total,
                    "order_metadata": {"provider": provider} if provider else {},
                }
            )
            for item in order.items:
                unit_price = Decimal(str(item.unit_price))
                if not unit_price.is_finite() or unit_price < 0:
                    raise ValueError("Unit price must be finite and nonnegative")
                saved = await self.item_repo.create(
                    {
                        "order_id": created.order_id,
                        "menu_item_id": item.menu_item_id,
                        "quantity": item.quantity,
                        "unit_price": unit_price,
                        "line_total": unit_price * Decimal(str(item.quantity)),
                        "instructions": item.instructions,
                        "recipe_snapshot": {"menu_item_id": item.menu_item_id},
                    }
                )
                for mod in item.modifiers or []:
                    await self.modifier_repo.create(
                        {
                            "order_item_id": saved.order_item_id,
                            "mod_type": mod.mod_type,
                            "reference_id": mod.reference_id,
                            "quantity": mod.quantity,
                            "note": mod.note,
                        }
                    )
            return {
                "order_id": created.order_id,
                "status": "created",
                "message": "Order created",
            }

    @log_method("Ingest External Order")
    async def ingest_order(self, order, timestamp, provider):
        if not order.external_id:
            raise ValueError("External orders require an external_id")
        async with self.db.begin_nested():
            restaurant = await self.restaurant_repo.lock_tenant()
            duplicate = await self.find_duplicate(order.external_id)
            if duplicate:
                return duplicate
            timestamp, business_day = sales_timestamp(timestamp, restaurant)
            created = await self.create_order(order, timestamp, provider)
            order_id = created["order_id"]
            await self.sales.record_order_sales(order_id, order.items, timestamp)
            state = "pending"
            if (
                is_full_service_tier(self.subscription_tier)
                and await self.inventory.is_real_time_enabled()
            ):
                try:
                    async with self.db.begin_nested():
                        result = await self.inventory.deduct_for_menu_items(
                            menu_items=[
                                {
                                    "menu_item_id": item.menu_item_id,
                                    "quantity": float(item.quantity),
                                }
                                for item in order.items
                            ],
                            reference_id=order_id,
                            reference_type="order",
                            business_date=business_day,
                        )
                    state = (
                        "failed"
                        if not result or result.get("failures")
                        else "skipped" if result.get("skipped") else "succeeded"
                    )
                except Exception as exc:
                    logger.error(
                        "Order deduction failed order=%s error=%s",
                        order_id,
                        exc,
                        exc_info=True,
                    )
                    state = "failed"
            await self.order_repo.update(
                order_id, {"inventory_deduction_state": state}, for_update=True
            )
            return {
                "status": "ingested",
                "external_id": order.external_id,
                "order_id": order_id,
                "items_synced": len(order.items),
                "deduction_state": state,
            }
