"""Validation and timestamp normalization for measured sales."""

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from app.utils.business_date import trading_date


def sales_quantity(value):
    try:
        quantity = Decimal(str(value))
        if (
            not quantity.is_finite()
            or quantity < 0
            or quantity != quantity.to_integral_value()
        ):
            raise ValueError()
        return int(quantity)
    except (ValueError, InvalidOperation, TypeError, OverflowError):
        raise ValueError(
            "quantity_sold must be a finite, nonnegative whole number"
        ) from None


def sales_timestamp(value, restaurant):
    if value is None:
        value = datetime.utcnow()
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if not isinstance(value, datetime):
        raise ValueError("sale_timestamp must be a valid ISO datetime")
    business_day = trading_date(value, restaurant)
    if value.tzinfo is not None:
        value = value.astimezone(timezone.utc).replace(tzinfo=None)
    return value, business_day


def sales_channel(value):
    if value is None:
        return None
    channel = str(value).strip() or None
    if channel is not None and len(channel) > 50:
        raise ValueError("sales_channel must be at most 50 characters")
    return channel
