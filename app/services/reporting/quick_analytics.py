"""Quick analytics arithmetic. Order/customer counts remain quantity approximations."""

from datetime import timedelta, timezone
from zoneinfo import ZoneInfo
from app.utils.business_date import sales_day


def build_quick_analytics(
    sales, prev_sales_rows, menu, start_date, end_date, timezone_name="UTC"
):
    from collections import defaultdict

    hourly_pattern = [0] * 24
    local_zone = ZoneInfo(timezone_name or "UTC")
    daily = defaultdict(lambda: {"sales": 0.0, "orders": 0, "customers": 0})

    per_item = defaultdict(lambda: {"units": 0, "revenue": 0.0, "name": ""})

    for s in sales:
        d = sales_day(s)
        qty = int(s.quantity_sold or 0)
        timestamp = s.sale_timestamp
        local = (
            timestamp if timestamp.tzinfo else timestamp.replace(tzinfo=timezone.utc)
        ).astimezone(local_zone)
        hourly_pattern[local.hour] += qty
        price = (
            float(menu[s.menu_item_id].price or 0) if s.menu_item_id in menu else 0.0
        )
        rev = qty * price
        daily[d]["sales"] += rev
        # Approximate orders and customers as quantity sold when order granularity not present
        daily[d]["orders"] += qty
        daily[d]["customers"] += qty

        # Per-item aggregation
        per_item[int(s.menu_item_id)]["units"] += qty
        per_item[int(s.menu_item_id)]["revenue"] += rev
        if not per_item[int(s.menu_item_id)]["name"]:
            mi = menu.get(s.menu_item_id)
            per_item[int(s.menu_item_id)]["name"] = getattr(
                mi, "name", f"Item {s.menu_item_id}"
            )

    daily_sales = []

    cur = start_date

    total_sales = 0.0

    total_orders = 0

    total_customers = 0

    while cur <= end_date:
        day_data = daily.get(cur, {"sales": 0.0, "orders": 0, "customers": 0})
        daily_sales.append(
            {
                "date": cur.isoformat(),
                "sales": round(day_data["sales"], 2),
                "orders": int(day_data["orders"]),
                "customers": int(day_data["customers"]),
            }
        )
        total_sales += day_data["sales"]
        total_orders += day_data["orders"]
        total_customers += day_data["customers"]
        cur += timedelta(days=1)

    avg_order_value = (total_sales / total_orders) if total_orders > 0 else 0.0

    prev_total_sales = 0.0

    prev_total_orders = 0

    prev_total_customers = 0

    for s in prev_sales_rows:
        qty = int(s.quantity_sold or 0)
        price = (
            float(menu[s.menu_item_id].price or 0) if s.menu_item_id in menu else 0.0
        )
        prev_total_sales += qty * price
        prev_total_orders += qty
        prev_total_customers += qty

    def pct_change(cur_val: float, prev_val: float) -> float:
        if prev_val == 0:
            return 100.0 if cur_val > 0 else 0.0
        return (cur_val - prev_val) / prev_val * 100.0

    wow_sales_change = pct_change(total_sales, prev_total_sales)

    wow_orders_change = pct_change(float(total_orders), float(prev_total_orders))

    wow_customers_change = pct_change(
        float(total_customers), float(prev_total_customers)
    )

    wow_avg_change = pct_change(
        avg_order_value,
        (prev_total_sales / prev_total_orders) if prev_total_orders > 0 else 0.0,
    )

    items_sorted = sorted(
        per_item.values(), key=lambda x: (x["units"], x["revenue"]), reverse=True
    )

    def to_perf(it):
        return {
            "name": it["name"],
            "units": int(it["units"]),
            "revenue": round(it["revenue"], 2),
            "trend": "neutral",
            "change": 0.0,
        }

    top_items = list(map(to_perf, items_sorted[:5]))

    bottom_items = (
        list(map(to_perf, list(reversed(items_sorted))[:5])) if items_sorted else []
    )

    return {
        "summary": {
            "total_sales": round(total_sales, 2),
            "total_orders": int(total_orders),
            "avg_order_value": round(avg_order_value, 2),
            "total_customers": int(total_customers),
            "wow_sales_change": round(wow_sales_change, 2),
            "wow_orders_change": round(wow_orders_change, 2),
            "wow_avg_change": round(wow_avg_change, 2),
            "wow_customers_change": round(wow_customers_change, 2),
        },
        "daily_sales": daily_sales,
        "top_items": top_items,
        "bottom_items": bottom_items,
        "hourly_pattern": hourly_pattern,
    }
