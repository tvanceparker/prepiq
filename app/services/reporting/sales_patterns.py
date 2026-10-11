from collections import defaultdict
from app.utils.business_date import sales_day


def get_sales_over_time_by_item(sales, menu_lookup, by_revenue=False):
    grouped = defaultdict(
        lambda: defaultdict(float)
    )  # [sale_date][menu_item_id] = value

    for sale in sales:
        item = menu_lookup.get(sale.menu_item_id)
        if not item:
            continue

        date_key = sales_day(sale)
        value = (
            float(sale.quantity_sold) * float(item.price)
            if by_revenue
            else float(sale.quantity_sold)
        )
        grouped[date_key][item.menu_item_id] += value

    result = []

    for sale_date, items in grouped.items():
        for menu_item_id, value in items.items():
            result.append(
                {
                    "date": sale_date,
                    "menu_item_id": menu_item_id,
                    "menu_item_name": menu_lookup[menu_item_id].name,
                    "value": round(value, 2),
                }
            )

    return result


def get_sales_heatmap_data(sales, menu_lookup, by_revenue=False, normalize=False):
    per_day_total = defaultdict(float)

    per_item = defaultdict(lambda: defaultdict(float))  # [menu_item_id][date]

    per_category = defaultdict(lambda: defaultdict(float))  # [category][date]

    for s in sales:
        item = menu_lookup.get(s.menu_item_id)
        if not item:
            continue

        sale_date = sales_day(s)
        value = (
            float(s.quantity_sold) * float(item.price)
            if by_revenue
            else float(s.quantity_sold)
        )

        per_day_total[sale_date] += value
        per_item[item.menu_item_id][sale_date] += value
        per_category[item.category or "Uncategorized"][sale_date] += value

    normalized_per_item = defaultdict(dict)

    if normalize:
        for menu_item_id, date_map in per_item.items():
            values = list(date_map.values())
            min_val, max_val = min(values), max(values)
            range_val = max_val - min_val
            for date, val in date_map.items():
                norm_val = (val - min_val) / range_val if range_val > 0 else 0.0
                normalized_per_item[menu_item_id][date] = norm_val

    normalized_per_category = defaultdict(dict)

    if normalize:
        for category, date_map in per_category.items():
            values = list(date_map.values())
            min_val, max_val = min(values), max(values)
            range_val = max_val - min_val
            for date, val in date_map.items():
                norm_val = (val - min_val) / range_val if range_val > 0 else 0.0
                normalized_per_category[category][date] = norm_val

    result = {
        "overall": [
            {"date": date, "value": round(value, 2)}
            for date, value in sorted(per_day_total.items())
        ],
        "by_menu_item": [],
        "by_category": [],
    }

    for menu_item_id, date_map in per_item.items():
        item = menu_lookup[menu_item_id]
        for date, value in date_map.items():
            entry = {
                "menu_item_id": item.menu_item_id,
                "menu_item_name": item.name,
                "date": date,
                "value": round(value, 2),
            }
            if normalize:
                entry["normalized_value"] = round(
                    normalized_per_item[menu_item_id][date], 4
                )
            result["by_menu_item"].append(entry)

    for category, date_map in per_category.items():
        for date, value in date_map.items():
            entry = {
                "category": category,
                "date": date,
                "value": round(value, 2),
            }
            if normalize:
                entry["normalized_value"] = round(
                    normalized_per_category[category][date], 4
                )
            result["by_category"].append(entry)

    return result


def get_weekday_sales_avg(sales, menu_lookup, by_revenue=False):
    daily_totals = defaultdict(float)  # [date] = value

    weekday_totals = defaultdict(list)  # [weekday] = [values]

    for sale in sales:
        item = menu_lookup.get(sale.menu_item_id)
        if not item:
            continue

        date_key = sales_day(sale)
        value = (
            float(sale.quantity_sold) * float(item.price)
            if by_revenue
            else float(sale.quantity_sold)
        )
        daily_totals[date_key] += value

    for date_key, value in daily_totals.items():
        weekday = date_key.weekday()  # 0 = Monday
        weekday_totals[weekday].append(value)

    results = []

    for weekday in range(7):
        values = weekday_totals.get(weekday, [])
        avg = sum(values) / len(values) if values else 0.0

        # Convert Python wekday Mon=0 to JS weekday Sun=0
        js_weekday = (weekday + 1) % 7

        results.append({"weekday": js_weekday, "average_value": round(avg, 2)})

    return results


def get_sales_channel_breakdown(sales, menu_lookup, by_revenue=False):
    channel_totals = defaultdict(float)

    total_value = 0.0

    for sale in sales:
        item = menu_lookup.get(sale.menu_item_id)
        if not item:
            continue

        value = (
            float(sale.quantity_sold) * float(item.price)
            if by_revenue
            else float(sale.quantity_sold)
        )
        channel_totals[sale.sales_channel] += value
        total_value += value

    results = []

    for channel, value in channel_totals.items():
        percent = (value / total_value) * 100 if total_value > 0 else 0.0
        results.append(
            {
                "sales_channel": channel,
                "value": round(value, 2),
                "percent_of_total": round(percent, 2),
            }
        )

    return results
