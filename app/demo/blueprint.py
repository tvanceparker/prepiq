"""Deterministic synthetic demand, relative to a restaurant's current business date."""

from datetime import datetime, time, timedelta, timezone
from math import sin
from zoneinfo import ZoneInfo

VERSION = 1
MARKER_KEY = "prepiq_rolling_demo"
TIMEZONE = "America/Boise"
HISTORY_DAYS = 365
INGREDIENTS = [
    ("Tomato", "Produce", 3.2, 45, 5),
    ("Rice", "Dry goods", 2.1, 100, 180),
    ("Chicken", "Protein", 8.5, 55, 4),
    ("Black beans", "Dry goods", 2.8, 65, 180),
    ("Lettuce", "Produce", 4.1, 8, 4),
    ("Cheddar", "Dairy", 7.5, 22, 14),
]
# Name, menu price, base daily servings, raw recipe inputs (kg/serving), salsa kg.
MENU = [
    (
        "Grilled chicken bowl",
        15.5,
        42,
        {"Chicken": 0.15, "Rice": 0.09, "Lettuce": 0.025},
        0.04,
    ),
    (
        "Black bean bowl",
        12.5,
        30,
        {"Black beans": 0.12, "Rice": 0.09, "Lettuce": 0.025},
        0.05,
    ),
    (
        "Chicken salad",
        14.5,
        25,
        {"Chicken": 0.13, "Lettuce": 0.08, "Tomato": 0.06},
        0.02,
    ),
    (
        "Loaded rice",
        10.5,
        20,
        {"Rice": 0.12, "Black beans": 0.06, "Cheddar": 0.035},
        0.03,
    ),
    (
        "Tomato garden salad",
        11.5,
        16,
        {"Tomato": 0.12, "Lettuce": 0.07, "Cheddar": 0.02},
        0,
    ),
    (
        "Weekend special",
        17.5,
        12,
        {"Chicken": 0.18, "Rice": 0.08, "Cheddar": 0.03},
        0.04,
    ),
]


def sales_rows(today, restaurant_id, menu_ids):
    """Past/current sales only. Fixed variation makes repeatable trends and channel mixes."""
    for offset in range(HISTORY_DAYS):
        day = today - timedelta(days=HISTORY_DAYS - 1 - offset)
        for index, (_, _, baseline, _, _) in enumerate(MENU):
            if index == 5 and day.weekday() not in (4, 5, 6):
                continue
            season = 1 + 0.13 * sin(day.toordinal() / 19 + index)
            weekend = (
                1.28 if day.weekday() in (4, 5) else 0.82 if day.weekday() == 0 else 1
            )
            quantity = max(1, round(baseline * season * weekend * (1 + offset / 2500)))
            lunch = round(quantity * 0.45)
            for hour, channel, count in [
                (12, "Dine in", lunch),
                (18, "Dine in", round((quantity - lunch) * 0.6)),
                (19, "Takeaway", quantity - lunch - round((quantity - lunch) * 0.6)),
            ]:
                if count:
                    yield {
                        "restaurant_id": restaurant_id,
                        "menu_item_id": menu_ids[index],
                        "quantity_sold": count,
                        "sale_timestamp": datetime.combine(
                            day, time(hour), tzinfo=ZoneInfo(TIMEZONE)
                        )
                        .astimezone(timezone.utc)
                        .replace(tzinfo=None),
                        "business_date": day,
                        "sales_channel": channel,
                    }


def validate_marker(settings, marker):
    """A tenant name or tier never grants permission to refresh it."""
    value = settings.get(MARKER_KEY) if isinstance(settings, dict) else None
    return (
        isinstance(value, dict)
        and value.get("version") == VERSION
        and value.get("token") == marker
        and value.get("enabled") is True
    )
