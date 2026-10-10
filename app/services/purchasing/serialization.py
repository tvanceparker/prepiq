"""Shared purchase-order responses and receipt variance rules."""

from datetime import date
from decimal import Decimal
from typing import Optional

from app.services.utils.purchase_order_note_helper import parse_purchase_order_notes


UNSPECIFIED_SUPPLIER_NAME = "Unspecified supplier"


def classify_receipt_variance(quantity_ordered, quantity_received) -> tuple[Optional[float], Optional[str]]:
    if quantity_received is None:
        return None, None
    variance = float(quantity_received) - float(quantity_ordered or 0)
    if abs(variance) < 1e-9:
        status = "matched"
    elif variance < 0:
        status = "short"
    else:
        status = "over"
    return variance, status


def serialize_purchase_order_item(item, *, ingredient_name: str, quantity_received) -> dict:
    variance, variance_status = classify_receipt_variance(item.quantity_ordered, quantity_received)
    return {
        "order_item_id": item.order_item_id,
        "order_id": item.order_id,
        "ingredient_id": item.ingredient_id,
        "ingredient_name": ingredient_name,
        "ingredient_supplier_id": item.ingredient_supplier_id,
        "quantity_ordered": float(item.quantity_ordered),
        "pack_quantity": float(item.pack_quantity) if isinstance(item.pack_quantity, (int, float, Decimal)) else None,
        "pack_count": item.pack_count if isinstance(item.pack_count, int) else None,
        "quantity_received": quantity_received,
        "variance_quantity": variance,
        "variance_status": variance_status,
        "unit": item.unit,
        "unit_price": float(item.unit_price),
        "total_item_price": float(item.total_item_price),
    }


def serialize_purchase_order(purchase_order, *, supplier_name: str, items: list, today: date) -> dict:
    notes = parse_purchase_order_notes(purchase_order.notes)
    stale = bool(
        purchase_order.expected_delivery_date
        and purchase_order.status in {"cart", "pending"}
        and purchase_order.expected_delivery_date < today
    )
    return {
        "order_id": purchase_order.order_id,
        "restaurant_id": purchase_order.restaurant_id,
        "supplier_id": purchase_order.supplier_id,
        "supplier_name": supplier_name,
        "order_date": purchase_order.order_date,
        "expected_delivery_date": purchase_order.expected_delivery_date,
        "actual_delivery_date": purchase_order.actual_delivery_date,
        "status": purchase_order.status,
        "total_order_price": float(purchase_order.total_order_price),
        "items": items,
        "notes": notes["user_note"],
        "expected_delivery_stale": stale,
        "expected_delivery_status_message": (
            "Expected delivery date is in the past. Review before submitting or receiving this order."
            if stale else None
        ),
        "review_context": notes["review_context"],
    }
