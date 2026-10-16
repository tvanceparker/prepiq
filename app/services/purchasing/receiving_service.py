"""PurchaseOrderReceivingService: tenant-scoped domain operations; callers own final commit."""

from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional, Union
from sqlalchemy.ext.asyncio import AsyncSession
from app.repositories.inventory.inventory_lot_repo import InventoryLotRepository
from app.repositories.purchasing.ingredient_supplier_repo import IngredientSupplierRepository
from app.repositories.purchasing.purchase_orders_repo import PurchaseOrderRepository
from app.repositories.purchasing.purchase_order_items_repo import PurchaseOrderItemRepository
from app.services.inventory.receipt_service import InventoryReceiptService
from app.services.purchasing.order_service import PurchaseOrderService
from app.services.purchasing.serialization import classify_receipt_variance


class PurchaseOrderReceivingService:
    def __init__(self, db: AsyncSession, restaurant_id: int, subscription_tier: str, employee_id: int):
        self.db = db
        self.restaurant_id = restaurant_id
        self.subscription_tier = subscription_tier
        self.employee_id = employee_id
        self.inventory_lot_repo = InventoryLotRepository(db, restaurant_id)
        self.ingredient_supplier_repo = IngredientSupplierRepository(db, restaurant_id)
        self.purchase_order_repo = PurchaseOrderRepository(db, restaurant_id)
        self.purchase_order_item_repo = PurchaseOrderItemRepository(db, restaurant_id)
        self.inventory_receipt_service = InventoryReceiptService(db, restaurant_id, subscription_tier, employee_id)
        self.purchase_order_service = PurchaseOrderService(db, restaurant_id, subscription_tier, employee_id)

    def _build_received_quantity_map(
        self,
        items: List[Any],
        received_items: Optional[List[dict]] = None,
    ) -> Dict[int, float]:
        available_item_ids = {item.order_item_id for item in items}
        received_quantity_map: Dict[int, float] = {}

        for received_item in received_items or []:
            order_item_id = received_item["order_item_id"]
            if order_item_id not in available_item_ids:
                raise ValueError(
                    f"Purchase order item {order_item_id} does not belong to this purchase order."
                )

            quantity_received = Decimal(str(received_item["quantity_received"]))
            if not quantity_received.is_finite() or quantity_received <= 0:
                raise ValueError(
                    f"Received quantity for purchase order item {order_item_id} must be greater than 0."
                )
            # Compare replays at the same precision stored on the receipt line.
            quantity_received = quantity_received.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)
            if quantity_received <= 0:
                raise ValueError("Received quantity is below the supported six-decimal precision.")

            if order_item_id in received_quantity_map:
                raise ValueError(f"Purchase order item {order_item_id} was supplied more than once.")
            received_quantity_map[order_item_id] = float(quantity_received)

        return received_quantity_map

    async def receive_purchase_order(
        self,
        order_id: int,
        actual_delivery_date: Optional[date] = None,
        received_items: Optional[List[dict]] = None,
    ) -> dict:
        """
        Receive a purchase order into inventory.

        A receipt creates inventory lots first, then rolls the received quantity
        into the aggregate inventory row and stamps the PO as delivered.
        """
        async with self.db.begin_nested():
            purchase_order = await self.purchase_order_repo.get_by_id(order_id, for_update=True)
            if not purchase_order:
                raise ValueError(f"Purchase order {order_id} not found.")

            if (
                purchase_order.actual_delivery_date
                and actual_delivery_date
                and purchase_order.actual_delivery_date != actual_delivery_date
            ):
                raise ValueError(
                    f"Purchase order {order_id} was already received on "
                    f"{purchase_order.actual_delivery_date.isoformat()}; delivery date cannot be changed."
                )

            items = await self.purchase_order_item_repo.list_for_order(order_id, for_update=True)
            if not items:
                raise ValueError(f"Purchase order {order_id} has no items to receive.")

            received_quantity_map = self._build_received_quantity_map(items, received_items)

            delivery_date = actual_delivery_date or purchase_order.actual_delivery_date or date.today()
            return await self._finalize_purchase_order_receipt(
                order_id=order_id, items=items, delivery_date=delivery_date,
                purchase_order=purchase_order, received_quantity_map=received_quantity_map)

    async def _finalize_purchase_order_receipt(
        self,
        order_id: int,
        items: list,
        delivery_date: date,
        purchase_order,
        received_quantity_map: Optional[Dict[int, float]] = None,
    ) -> dict:
        received_items = []
        newly_received_count = 0
        already_received_count = 0
        received_quantity_map = received_quantity_map or {}

        for item in items:
            quantity_ordered = float(item.quantity_ordered)
            requested_received_quantity = received_quantity_map.get(
                item.order_item_id,
                quantity_ordered,
            )
            existing_lot = await self.inventory_lot_repo.get_by_purchase_order_item_id(
                item.order_item_id, for_update=True
            )
            if existing_lot:
                already_received_count += 1
                existing_received_quantity = float(
                    getattr(item, "quantity_received", None)
                    or getattr(existing_lot, "total_received", None)
                    or 0
                )
                if getattr(item, "quantity_received", None) is None and getattr(
                    existing_lot,
                    "total_received",
                    None,
                ) is not None:
                    await self.purchase_order_item_repo.update(
                        item.order_item_id,
                        {"quantity_received": existing_lot.total_received},
                    )
                if item.order_item_id in received_quantity_map and Decimal(str(requested_received_quantity)) != Decimal(str(existing_received_quantity)):
                    raise ValueError(f"Received quantity for purchase order item {item.order_item_id} cannot be changed on replay.")
                variance_quantity, variance_status = classify_receipt_variance(
                    quantity_ordered,
                    existing_received_quantity,
                )
                received_items.append(
                    {
                        "order_item_id": item.order_item_id,
                        "ingredient_id": item.ingredient_id,
                        "lot_id": existing_lot.lot_id,
                        "quantity_ordered": quantity_ordered,
                        "quantity_received": existing_received_quantity,
                        "variance_quantity": variance_quantity or 0.0,
                        "variance_status": variance_status or "matched",
                        "unit": item.unit,
                        "receipt_status": "already_received",
                    }
                )
                continue

            if not item.ingredient_supplier_id:
                raise ValueError(
                    f"Purchase order item {item.order_item_id} is missing ingredient_supplier_id required for receipt."
                )

            receipt = await self._create_inventory_receipt(
                ingredient_supplier_id=item.ingredient_supplier_id,
                total_received=requested_received_quantity,
                delivery_date=delivery_date,
                receipt_source="purchase_order",
                receipt_unit=item.unit,
                purchase_order_id=order_id,
                purchase_order_item_id=item.order_item_id,
                expected_ingredient_id=item.ingredient_id,
            )
            await self.purchase_order_item_repo.update(
                item.order_item_id,
                {"quantity_received": Decimal(str(requested_received_quantity))},
            )
            newly_received_count += 1
            variance_quantity, variance_status = classify_receipt_variance(
                quantity_ordered,
                requested_received_quantity,
            )
            received_items.append(
                {
                    "order_item_id": item.order_item_id,
                    "ingredient_id": item.ingredient_id,
                    "lot_id": receipt["lot_id"],
                    "quantity_ordered": quantity_ordered,
                    "quantity_received": requested_received_quantity,
                    "variance_quantity": variance_quantity or 0.0,
                    "variance_status": variance_status or "matched",
                    "unit": item.unit,
                    "receipt_status": "received",
                }
            )

        if (
            purchase_order.status != "delivered"
            or purchase_order.actual_delivery_date != delivery_date
        ):
            await self.purchase_order_repo.update(
                order_id,
                {"status": "delivered", "actual_delivery_date": delivery_date},
            )

        receipt_mode = "received"
        if newly_received_count == 0 and already_received_count > 0:
            receipt_mode = "already_received"
        elif newly_received_count > 0 and already_received_count > 0:
            receipt_mode = "resumed"

        return {
            "order_id": order_id,
            "status": "delivered",
            "actual_delivery_date": delivery_date,
            "receipt_mode": receipt_mode,
            "requested_item_count": len(items),
            "newly_received_item_count": newly_received_count,
            "already_received_item_count": already_received_count,
            "received_items": received_items,
        }

    async def _create_inventory_receipt(
        self, ingredient_supplier_id: int, total_received: Union[float, int], delivery_date: date,
        receipt_source: str = "manual_receipt", purchase_order_id: Optional[int] = None,
        purchase_order_item_id: Optional[int] = None, receipt_unit: Optional[str] = None,
        expected_ingredient_id: Optional[int] = None,
    ) -> dict:
        offer = await self.ingredient_supplier_repo.get_by_id(ingredient_supplier_id)
        if offer is None:
            raise ValueError(f"IngredientSupplier ID {ingredient_supplier_id} not found.")
        if expected_ingredient_id is not None and offer.ingredient_id != expected_ingredient_id:
            raise ValueError("Purchase order ingredient does not match its supplier offer.")
        quantity = Decimal(str(total_received))
        if receipt_source != "purchase_order":
            quantity *= Decimal(str(offer.pack_size or 1)) * Decimal(str(offer.quantity_per_pack_item or 1))
        return await self.inventory_receipt_service.receive_inventory(
            ingredient_id=offer.ingredient_id, quantity=quantity, unit=receipt_unit or offer.unit,
            delivery_date=delivery_date,
            spoilage_expected_date=delivery_date + timedelta(days=offer.shelf_life_days or 0),
            total_received=Decimal(str(total_received)), ingredient_supplier_id=ingredient_supplier_id,
            receipt_source=receipt_source, purchase_order_id=purchase_order_id,
            purchase_order_item_id=purchase_order_item_id,
        )

    async def add_inventory_from_lots(
        self,
        ingredient_supplier_id: int,
        total_received: Union[float, int],
        delivery_date: date,
    ):
        """
        Add a new inventory lot and update inventory accordingly.
        """
        async with self.db.begin_nested():
            return await self._create_inventory_receipt(
                ingredient_supplier_id=ingredient_supplier_id,
                total_received=total_received,
                delivery_date=delivery_date,
                receipt_source="manual_receipt",
            )

    async def update_purchase_order_status(self, order_id: int, status: str) -> dict:
        """Coordinate physical receipt or delegate other status changes to purchasing."""
        if status == "delivered":
            return await self.receive_purchase_order(order_id)
        return await self.purchase_order_service.update_purchase_order_status(order_id, status)
