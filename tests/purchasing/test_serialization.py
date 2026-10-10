from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.services.purchasing.serialization import (
    classify_receipt_variance,
    serialize_purchase_order,
    serialize_purchase_order_item,
)


@pytest.mark.parametrize("ordered,received,variance,status", [
    (4, None, None, None), (Decimal("4"), Decimal("4"), 0, "matched"),
    (4, 3, -1, "short"), (4, 5, 1, "over"), (None, 2, 2, "over"),
    (4, 4 + 1e-10, pytest.approx(1e-10, abs=1e-12), "matched"),
])
def test_receipt_variance(ordered, received, variance, status):
    actual_variance, actual_status = classify_receipt_variance(ordered, received)
    assert actual_variance == variance
    assert actual_status == status


@pytest.mark.parametrize("pack_quantity,pack_count,expected_quantity,expected_count", [
    (Decimal("2.5"), 2, 2.5, 2), (None, None, None, None), ("legacy", "legacy", None, None),
])
def test_item_serialization_keeps_physical_quantity_and_pack_metadata(
    pack_quantity, pack_count, expected_quantity, expected_count,
):
    item = SimpleNamespace(order_item_id=11, order_id=55, ingredient_id=101,
                           ingredient_supplier_id=201, quantity_ordered=Decimal("5"),
                           pack_quantity=pack_quantity, pack_count=pack_count,
                           unit="kg", unit_price=Decimal("3.50"), total_item_price=Decimal("17.50"))
    result = serialize_purchase_order_item(item, ingredient_name="Tomato", quantity_received=4)
    assert result == {
        "order_item_id": 11, "order_id": 55, "ingredient_id": 101, "ingredient_name": "Tomato",
        "ingredient_supplier_id": 201, "quantity_ordered": 5, "pack_quantity": expected_quantity,
        "pack_count": expected_count, "quantity_received": 4, "variance_quantity": -1,
        "variance_status": "short", "unit": "kg", "unit_price": 3.5, "total_item_price": 17.5,
    }


@pytest.mark.parametrize("status,eta_offset,expected", [
    ("cart", -1, True), ("pending", -1, True), ("delivered", -1, False),
    ("cancelled", -1, False), ("cart", 0, False), ("cart", 1, False), ("cart", None, False),
])
def test_eta_staleness_only_applies_to_open_orders(status, eta_offset, expected):
    today = date(2026, 4, 5)
    order = SimpleNamespace(order_id=55, restaurant_id=1, supplier_id=None, order_date=today,
                            expected_delivery_date=today + timedelta(days=eta_offset) if eta_offset is not None else None,
                            actual_delivery_date=None, status=status, total_order_price=0, notes="Legacy note")
    result = serialize_purchase_order(order, supplier_name="Unspecified supplier", items=[], today=today)
    assert result["expected_delivery_stale"] is expected
    assert bool(result["expected_delivery_status_message"]) is expected
    assert result["notes"] == "Legacy note"
    assert result["review_context"] is None
