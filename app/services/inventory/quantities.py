from decimal import Decimal
from typing import Union


def normalize_inventory_usage_entry(
    *,
    usage_type: str,
    quantity: Union[Decimal, float, int],
) -> tuple[str, Decimal]:
    normalized_quantity = Decimal(str(quantity))
    if usage_type == "manual_addition":
        return "manual_adjustment", normalized_quantity * Decimal("-1")
    return usage_type, normalized_quantity


def split_manual_adjustment_quantity(
    quantity: Union[Decimal, float, int],
) -> tuple[Decimal, Decimal]:
    normalized_quantity = Decimal(str(quantity))
    if normalized_quantity < 0:
        return abs(normalized_quantity), Decimal("0.00")
    return Decimal("0.00"), normalized_quantity
