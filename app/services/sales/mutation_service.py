"""Canonical actual-sales edits and order-derived sales recording."""

from fastapi import HTTPException
from app.repositories.sales.sales_repo import SalesRepository
from app.repositories.catalog.menu_items_repo import MenuItemRepository
from app.repositories.sales.orders_repo import OrdersRepository
from app.repositories.restaurant.restaurants_repo import RestaurantRepository
from app.services.sales.validation import sales_quantity, sales_timestamp, sales_channel
from app.utils.logger_helpers import log_method


class SalesMutationService:
    def __init__(self, db, restaurant_id, subscription_tier, employee_id):
        self.db = db
        self.restaurant_id = restaurant_id
        self.sales_repo = SalesRepository(db, restaurant_id)
        self.menu_repo = MenuItemRepository(db, restaurant_id)
        self.order_repo = OrdersRepository(db, restaurant_id)
        self.restaurant_repo = RestaurantRepository(db, restaurant_id)

    async def _validated_row(self, data):
        item = await self.menu_repo.get_by_id(data["menu_item_id"], for_update=True)
        if not item:
            raise HTTPException(
                status_code=400, detail="Menu item not found for this restaurant"
            )
        restaurant = await self.restaurant_repo.get_by_id(self.restaurant_id)
        try:
            timestamp, day = sales_timestamp(data.get("sale_timestamp"), restaurant)
            quantity = sales_quantity(data["quantity_sold"])
            channel = sales_channel(data.get("sales_channel"))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {
            "menu_item_id": item.menu_item_id,
            "quantity_sold": quantity,
            "sales_channel": channel,
            "sale_timestamp": timestamp,
            "business_date": day,
        }

    @log_method("Create Sale")
    async def create_sale(self, dto):
        async with self.db.begin_nested():
            await self.restaurant_repo.lock_tenant()
            row = await self._validated_row(dto.model_dump(exclude_unset=True))
            return await self.sales_repo.create(row)

    @log_method("Update Sales Data")
    async def update_sale(self, sale_id, dto):
        async with self.db.begin_nested():
            await self.restaurant_repo.lock_tenant()
            sale = await self.sales_repo.get_by_id_for_update(sale_id)
            if not sale:
                return None
            fields = {
                "menu_item_id",
                "quantity_sold",
                "sales_channel",
                "sale_timestamp",
            }
            updates = {
                key: value
                for key, value in dto.model_dump(exclude_unset=True).items()
                if key in fields
            }
            merged = {key: updates.get(key, getattr(sale, key)) for key in fields}
            if merged["sale_timestamp"] is None:
                raise HTTPException(
                    status_code=400, detail="sale_timestamp cannot be null"
                )
            row = await self._validated_row(merged)
            # Quantity/channel edits preserve a manually asserted business date.
            if "sale_timestamp" not in updates and sale.business_date is not None:
                row["business_date"] = sale.business_date
            return await self.sales_repo.update(sale_id, row, for_update=True)

    @log_method("Record Order Sales")
    async def record_order_sales(self, order_id, items, timestamp):
        """Record once per order, atomically with a durable metadata marker.

        External order identity remains tenant/external_id, as in the existing API.
        """
        async with self.db.begin_nested():
            await self.restaurant_repo.lock_tenant()
            order = await self.order_repo.get_by_id_for_update(order_id)
            if not order:
                raise ValueError("Order not found")
            metadata = dict(order.order_metadata or {})
            if metadata.get("sales_recorded"):
                return []
            rows = [
                await self._validated_row(
                    {
                        "menu_item_id": item.menu_item_id,
                        "quantity_sold": item.quantity,
                        "sale_timestamp": timestamp,
                        "sales_channel": order.sales_channel,
                    }
                )
                for item in items
            ]
            sales = await self.sales_repo.create_many(rows)
            metadata["sales_recorded"] = True
            await self.order_repo.update(
                order_id, {"order_metadata": metadata}, for_update=True
            )
            return sales
