from collections import defaultdict
from app.utils.business_date import sales_day


def get_sales_breakdown(sales, menu_lookup, by_revenue=False):
    grouped = defaultdict(
        lambda: defaultdict(float)
    )  # [menu_item_id][channel] = quantity/revenue

    for sale in sales:
        item = menu_lookup.get(sale.menu_item_id)
        if not item:
            continue
        metric = (
            float(sale.quantity_sold) * float(item.price)
            if by_revenue
            else float(sale.quantity_sold)
        )
        metric = round(metric, 2)
        grouped[sale.menu_item_id][sale.sales_channel] += metric

    total_metric = sum(sum(channels.values()) for channels in grouped.values()) or 1

    results = []

    for menu_item_id, channels in grouped.items():
        item = menu_lookup[menu_item_id]
        for channel, metric in channels.items():
            results.append(
                {
                    "menu_item_id": menu_item_id,
                    "menu_item_name": item.name,
                    "category": item.category,
                    "sales_channel": channel,
                    "metric": metric,
                    "percent_of_total": round(metric / total_metric * 100, 2),
                }
            )

    return results


def get_sales_over_time(sales, menu_lookup, by_revenue=False):
    grouped = defaultdict(
        lambda: defaultdict(float)
    )  # [sale_date][menu_item_id] = metric

    for sale in sales:
        item = menu_lookup.get(sale.menu_item_id)
        if not item:
            continue
        metric = (
            float(sale.quantity_sold) * float(item.price)
            if by_revenue
            else float(sale.quantity_sold)
        )
        metric = round(metric, 2)

        date_key = sales_day(sale)
        grouped[date_key][sale.menu_item_id] += metric

    results = []

    for sale_date, items in grouped.items():
        for menu_item_id, metric in items.items():
            item = menu_lookup[menu_item_id]
            results.append(
                {
                    "sale_date": sale_date.isoformat(),
                    "menu_item_id": menu_item_id,
                    "menu_item_name": item.name,
                    "metric": metric,
                }
            )

    return results


def get_top_bottom_items(sales, menu_lookup, by_revenue=False, top=True, count=3):
    metrics = defaultdict(float)

    for sale in sales:
        item = menu_lookup.get(sale.menu_item_id)
        if not item:
            continue
        metric = (
            float(sale.quantity_sold) * float(item.price)
            if by_revenue
            else float(sale.quantity_sold)
        )
        metric = round(metric, 2)
        metrics[sale.menu_item_id] += metric

    sorted_items = sorted(metrics.items(), key=lambda x: x[1], reverse=top)[:count]

    results = []

    for menu_item_id, metric in sorted_items:
        item = menu_lookup[menu_item_id]
        results.append(
            {
                "menu_item_id": menu_item_id,
                "menu_item_name": item.name,
                "metric": metric,
            }
        )

    return results
