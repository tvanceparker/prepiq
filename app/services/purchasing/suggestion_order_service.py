"""Create reviewed supplier carts from a flat or grouped suggestion batch."""

from app.utils.logger_helpers import log_method
from datetime import date
from typing import Any
from app.services.purchasing.notes import (
    build_purchase_order_explanation_item,
    build_purchase_order_review_context,
)
from app.services.purchasing.order_service import PurchaseOrderService
from app.services.purchasing.serialization import UNSPECIFIED_SUPPLIER_NAME


class SuggestionOrderService:
    UNSPECIFIED_SUPPLIER_NAME = UNSPECIFIED_SUPPLIER_NAME

    def __init__(self, db, restaurant_id, subscription_tier=None, employee_id=None):
        self.db = db
        self.purchase_order_service = PurchaseOrderService(
            db, restaurant_id, subscription_tier, employee_id
        )

    @log_method("Create Purchase Orders From Suggestions")
    async def create_purchase_orders_from_suggestions(
        self, suggestions: list, notes: str = None
    ) -> list:
        """
        Create purchase orders from generated suggestions.
        Groups items by supplier and creates one PO per supplier with status='cart'.

        Args:
            suggestions: List of suggestion items (can be flat list or grouped by supplier)
            notes: Optional notes to add to all created POs

        Returns:
            List of created order IDs
        """
        from collections import defaultdict

        # Handle both flat list and grouped format
        items_by_supplier = defaultdict(list)
        supplier_identity: dict[str, dict[str, Any]] = {}

        def resolve_group_key(item: dict) -> str:
            supplier_id = item.get("supplier_id")
            if supplier_id is None:
                return "unspecified"
            return f"supplier:{supplier_id}"

        for item in suggestions:
            # If it's a grouped supplier object with 'items' array
            if "items" in item and isinstance(item["items"], list):
                for sub_item in item["items"]:
                    group_key = resolve_group_key(sub_item)
                    items_by_supplier[group_key].append(sub_item)
                    supplier_identity[group_key] = {
                        "supplier_id": sub_item.get("supplier_id"),
                        "supplier_name": sub_item.get("supplier_name")
                        or self.UNSPECIFIED_SUPPLIER_NAME,
                    }
            else:
                # Flat item
                group_key = resolve_group_key(item)
                items_by_supplier[group_key].append(item)
                supplier_identity[group_key] = {
                    "supplier_id": item.get("supplier_id"),
                    "supplier_name": item.get("supplier_name")
                    or self.UNSPECIFIED_SUPPLIER_NAME,
                }

        created_orders = []

        async with self.db.begin_nested():
            for group_key, items in items_by_supplier.items():
                if not items:
                    continue
                supplier_id = supplier_identity.get(group_key, {}).get("supplier_id")

                delivery_dates = [
                    (
                        date.fromisoformat(item["expected_delivery_date"])
                        if isinstance(item.get("expected_delivery_date"), str)
                        else item.get("expected_delivery_date")
                    )
                    for item in items
                ]
                known_dates = [day for day in delivery_dates if day is not None]
                expected_delivery = max(known_dates) if known_dates else None

                # Prepare items for create_purchase_order
                po_items = []
                for item in items:
                    po_items.append(
                        {
                            "ingredient_id": item["ingredient_id"],
                            "ingredient_supplier_id": item.get(
                                "ingredient_supplier_id"
                            ),
                            "quantity_ordered": item["quantity_to_order"],
                            "pack_quantity": item.get("pack_quantity"),
                            "pack_count": item.get("packs_to_order"),
                            "unit": item.get("unit", "unit"),
                            "unit_price": item.get("unit_price", 0),
                        }
                    )

                review_context = build_purchase_order_review_context(
                    source_type="suggestion",
                    explanation_items=[
                        build_purchase_order_explanation_item(item) for item in items
                    ],
                )

                # Create the PO
                result = await self.purchase_order_service.create_purchase_order(
                    supplier_id=supplier_id,
                    expected_delivery_date=expected_delivery,
                    items=po_items,
                    notes=notes,
                    review_context=review_context,
                )

                created_orders.append(result)

        return created_orders
