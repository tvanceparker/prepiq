"""Tenant-scoped purchase-order reads and draft management.

Mutations use savepoints; the request or background caller owns the final commit.
Physical receipt remains an inventory workflow and must not be a status-only write.
"""

from datetime import date, timedelta
from decimal import Decimal
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.purchasing.ingredient_supplier_repo import IngredientSupplierRepository
from app.repositories.catalog.ingredients_repo import IngredientRepository
from app.repositories.inventory.inventory_lot_repo import InventoryLotRepository
from app.repositories.purchasing.purchase_order_items_repo import PurchaseOrderItemRepository
from app.repositories.purchasing.purchase_orders_repo import PurchaseOrderRepository
from app.repositories.purchasing.supplier_repo import SupplierRepository
from app.services.purchasing.serialization import (
    UNSPECIFIED_SUPPLIER_NAME,
    serialize_purchase_order,
    serialize_purchase_order_item,
)
from app.services.purchasing.notes import serialize_purchase_order_notes


class PurchaseOrderService:
    def __init__(self, db: AsyncSession, restaurant_id: int, subscription_tier: str, employee_id: int):
        self.db = db
        self.restaurant_id = restaurant_id
        self.subscription_tier = subscription_tier
        self.employee_id = employee_id
        self.purchase_order_repo = PurchaseOrderRepository(db, restaurant_id)
        self.purchase_order_item_repo = PurchaseOrderItemRepository(db, restaurant_id)
        self.supplier_repo = SupplierRepository(db, restaurant_id)
        self.ingredient_repo = IngredientRepository(db, restaurant_id)
        self.ingredient_supplier_repo = IngredientSupplierRepository(db, restaurant_id)
        self.inventory_lot_repo = InventoryLotRepository(db, restaurant_id)

    async def _get_order_or_raise(self, order_id: int):
        order = await self.purchase_order_repo.get_by_id(order_id, for_update=True)
        if order is None:
            raise ValueError(f"Purchase order {order_id} not found.")
        return order

    @staticmethod
    def _ensure_draft(order, *, action: str) -> None:
        if order.status != "cart":
            raise ValueError(
                f"Cannot {action} purchase order {order.order_id}: only draft purchase orders can be modified."
            )

    @staticmethod
    def _line_total(quantity, unit_price) -> float:
        return float(quantity) * float(unit_price)

    def _build_item_data(self, order_id: int, item: dict) -> dict:
        return {
            "restaurant_id": self.restaurant_id,
            "order_id": order_id,
            "ingredient_id": item["ingredient_id"],
            "ingredient_supplier_id": item.get("ingredient_supplier_id"),
            "quantity_ordered": item["quantity_ordered"],
            "pack_quantity": item.get("pack_quantity"),
            "pack_count": item.get("pack_count"),
            "unit": item["unit"],
            "unit_price": item["unit_price"],
            "total_item_price": self._line_total(item["quantity_ordered"], item["unit_price"]),
        }

    async def _recalculate_order_total(self, order_id: int) -> float:
        items = await self.purchase_order_item_repo.list_for_order(order_id, for_update=True)
        total = float(sum((Decimal(str(item.total_item_price)) for item in items), Decimal("0")))
        await self.purchase_order_repo.update(order_id, {"total_order_price": total})
        return total

    async def _validate_references(self, supplier_id, items) -> None:
        """Reject foreign and mismatched references before creating any draft rows."""
        if supplier_id is not None and await self.supplier_repo.get_by_id(supplier_id) is None:
            raise ValueError(f"Supplier {supplier_id} not found.")
        for item in items:
            ingredient_id = item["ingredient_id"]
            if await self.ingredient_repo.get_by_id(ingredient_id) is None:
                raise ValueError(f"Ingredient {ingredient_id} not found.")
            offer_id = item.get("ingredient_supplier_id")
            if offer_id is not None:
                offer = await self.ingredient_supplier_repo.get_by_id(offer_id)
                if offer is None or offer.ingredient_id != ingredient_id or offer.supplier_id != supplier_id:
                    raise ValueError(f"Supplier offer {offer_id} does not match the ingredient and supplier.")

    async def create_purchase_order(
        self, supplier_id: Optional[int], expected_delivery_date, items: list,
        notes: Optional[str] = None, *, review_context: Optional[dict] = None,
        system_note: Optional[str] = None, order_date: Optional[date] = None,
    ) -> dict:
        async with self.db.begin_nested():
            await self._validate_references(supplier_id, items)
            order = await self.purchase_order_repo.create({
                "restaurant_id": self.restaurant_id,
                "supplier_id": supplier_id,
                "order_date": order_date or date.today(),
                "expected_delivery_date": expected_delivery_date,
                "status": "cart",
                "total_order_price": 0.0,
                "notes": serialize_purchase_order_notes(
                    user_note=notes, system_note=system_note, review_context=review_context,
                ),
            })
            for item in items:
                await self.purchase_order_item_repo.create(self._build_item_data(order.order_id, item))
            total = await self._recalculate_order_total(order.order_id)
        return {"order_id": order.order_id, "total_order_price": total, "status": "cart"}

    async def _serialize_order(self, order) -> dict:
        supplier = await self.supplier_repo.get_by_id(order.supplier_id) if order.supplier_id else None
        items = await self.purchase_order_item_repo.list_for_order(order.order_id)
        serialized_items = []
        for item in items:
            ingredient = await self.ingredient_repo.get_by_id(item.ingredient_id)
            received = item.quantity_received
            if received is None and order.status == "delivered":
                lot = await self.inventory_lot_repo.get_by_purchase_order_item_id(item.order_item_id)
                if lot is not None:
                    received = lot.total_received
            serialized_items.append(serialize_purchase_order_item(
                item, ingredient_name=ingredient.name if ingredient else "Unknown",
                quantity_received=float(received) if received is not None else None,
            ))
        return serialize_purchase_order(
            order, supplier_name=supplier.name if supplier else UNSPECIFIED_SUPPLIER_NAME,
            items=serialized_items, today=date.today(),
        )

    async def get_purchase_orders(self, status: Optional[str] = None, supplier_id: Optional[int] = None) -> list:
        orders = await self.purchase_order_repo.list_purchase_orders(status=status, supplier_id=supplier_id)
        return [await self._serialize_order(order) for order in orders]

    async def get_purchase_order_detail(self, order_id: int) -> Optional[dict]:
        order = await self.purchase_order_repo.get_by_id(order_id)
        return await self._serialize_order(order) if order is not None else None

    async def _calculate_expected_delivery_for_order(self, order_id: int) -> Optional[date]:
        items = await self.purchase_order_item_repo.list_for_order(order_id, for_update=True)
        if not items:
            return None
        max_lead_time = 0
        for item in items:
            if not item.ingredient_supplier_id:
                continue
            supplier = await self.ingredient_supplier_repo.get_by_id(item.ingredient_supplier_id)
            if supplier is not None:
                max_lead_time = max(max_lead_time, int(supplier.lead_time_days or 0))
        return date.today() + timedelta(days=max_lead_time)

    async def update_purchase_order_status(self, order_id: int, status: str) -> dict:
        """Update non-receipt statuses; PurchaseOrderReceivingService coordinates delivered."""
        if status == "delivered":
            raise ValueError("Delivered status requires receiving the purchase order into inventory.")
        async with self.db.begin_nested():
            order = await self._get_order_or_raise(order_id)
            payload = {"status": status}
            refreshed = False
            if status == "pending":
                delivery = await self._calculate_expected_delivery_for_order(order_id)
                if delivery and (order.expected_delivery_date is None or order.expected_delivery_date < date.today()):
                    payload["expected_delivery_date"] = delivery
                    refreshed = True
            await self.purchase_order_repo.update(order_id, payload)
            result = {
                "order_id": order_id,
                "status": status,
                "expected_delivery_date": payload.get("expected_delivery_date", order.expected_delivery_date),
                "expected_delivery_refreshed": refreshed,
            }
        return result

    async def add_item_to_purchase_order(self, order_id: int, item: dict) -> dict:
        async with self.db.begin_nested():
            order = await self._get_order_or_raise(order_id)
            self._ensure_draft(order, action="add items to")
            await self._validate_references(order.supplier_id, [item])
            created = await self.purchase_order_item_repo.create(self._build_item_data(order_id, item))
            total = await self._recalculate_order_total(order_id)
        return {"order_item_id": created.order_item_id, "order_total_price": total}

    async def update_purchase_order_item(self, order_id: int, order_item_id: int, updates: dict) -> Optional[dict]:
        async with self.db.begin_nested():
            order = await self.purchase_order_repo.get_by_id(order_id, for_update=True)
            if order is None:
                return None
            self._ensure_draft(order, action="update items in")
            item = await self.purchase_order_item_repo.get_by_id(order_item_id, for_update=True)
            if item is None or item.order_id != order_id:
                return None
            allowed_fields = {"quantity_ordered", "unit_price", "unit", "ingredient_supplier_id"}
            update_data = {key: value for key, value in updates.items() if key in allowed_fields and value is not None}
            if "ingredient_supplier_id" in update_data:
                await self._validate_references(order.supplier_id, [{
                    "ingredient_id": item.ingredient_id,
                    "ingredient_supplier_id": update_data["ingredient_supplier_id"],
                }])
            update_data["total_item_price"] = self._line_total(
                update_data.get("quantity_ordered", item.quantity_ordered),
                update_data.get("unit_price", item.unit_price),
            )
            updated = await self.purchase_order_item_repo.update(order_item_id, update_data)
            if updated is None:
                return None
            total = await self._recalculate_order_total(order_id)
            result = {
                "order_item_id": updated.order_item_id,
                "order_id": updated.order_id,
                "ingredient_id": updated.ingredient_id,
                "ingredient_supplier_id": updated.ingredient_supplier_id,
                "quantity_ordered": float(updated.quantity_ordered),
                "unit": updated.unit,
                "unit_price": float(updated.unit_price),
                "total_item_price": float(updated.total_item_price),
                "order_total_price": total,
            }
        return result

    async def remove_item_from_purchase_order(self, order_id: int, order_item_id: int) -> dict:
        async with self.db.begin_nested():
            order = await self._get_order_or_raise(order_id)
            self._ensure_draft(order, action="remove items from")
            item = await self.purchase_order_item_repo.get_by_id(order_item_id, for_update=True)
            if item is None or item.order_id != order_id:
                raise ValueError(f"Purchase order item {order_item_id} not found for order {order_id}.")
            await self.purchase_order_item_repo.delete(order_item_id)
            total = await self._recalculate_order_total(order_id)
        return {"order_item_id": order_item_id, "removed": True, "order_total_price": total}

    async def delete_purchase_order(self, order_id: int) -> dict:
        async with self.db.begin_nested():
            order = await self._get_order_or_raise(order_id)
            self._ensure_draft(order, action="delete")
            status = order.status
            deleted = await self.purchase_order_repo.delete(order_id)
        return {
            "order_id": order_id,
            "deleted": bool(deleted),
            "status_before_delete": status,
            "message": f"Draft purchase order {order_id} deleted successfully.",
        }
