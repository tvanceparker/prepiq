"""Shared purchasing test inputs."""
from datetime import date, timedelta

DAY = date(2026, 4, 5)


def item(**overrides):
    return {
        "ingredient_id": 101, "ingredient_supplier_id": 201,
        "quantity_ordered": 4, "pack_quantity": 2, "pack_count": 2,
        "unit": "kg", "unit_price": 3.5, **overrides,
    }


async def draft(service, **overrides):
    return await service.create_purchase_order(
        **{"supplier_id": 301, "expected_delivery_date": DAY + timedelta(days=3),
           "items": [item()], **overrides}
    )

