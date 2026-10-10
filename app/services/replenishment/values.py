"""Normalization at replenishment input boundaries."""

from datetime import date
from decimal import Decimal
from typing import Any, Optional
import math


def to_float(value: Optional[Decimal]) -> Optional[float]:
    if value is None:
        return None
    try:
        if isinstance(value, Decimal) and not value.is_finite():
            return None
        converted = float(value)
        if not math.isfinite(converted):
            return None
        return converted
    except (TypeError, ValueError):
        return None


def normalize_priority(value) -> Optional[int]:
    if value is None:
        return None
    if not isinstance(value, (int, float, Decimal, str)):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def to_decimal(value: Optional[Any]) -> Decimal:
    if value is None:
        return Decimal("0.00")
    return Decimal(str(value)).quantize(Decimal("0.000001"))


def normalize_date_value(value: Optional[Any]) -> Optional[date]:
    if value is None:
        return None
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value)
        except ValueError:
            return None
    return None


def normalize_floatlike(value: Optional[Any]) -> Optional[float]:
    if value is None:
        return None
    if not isinstance(value, (int, float, Decimal, str)):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def normalize_textlike(value: Optional[Any]) -> str:
    if not isinstance(value, str):
        return ""
    return value.strip().lower()


def normalize_assignment_mode(value: Optional[Any]) -> Optional[str]:
    normalized = normalize_textlike(value)
    return normalized or None


def normalize_policy_type_value(value: Optional[Any]) -> Optional[str]:
    normalized = normalize_textlike(value)
    return normalized or None
