"""Costed sales aggregation and formatting, shared by the three margin reports."""

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from app.utils.business_date import sales_day


@dataclass
class MarginTotals:
    quantity: int = 0
    revenue: Decimal = Decimal(0)
    cost: Decimal = Decimal(0)


def costed_groups(sales, menu, costs, group_key):
    groups = defaultdict(MarginTotals)
    for sale in sales:
        item = menu.get(sale.menu_item_id)
        if item is None:
            continue
        totals = groups[group_key(sale)]
        totals.quantity += sale.quantity_sold
        totals.revenue += sale.quantity_sold * Decimal(str(item.price))
        totals.cost += sale.quantity_sold * costs.get(sale.menu_item_id, Decimal(0))
    return groups


def nested_group_items(groups):
    """Preserve the reports' outer-group then inner-group encounter order."""
    nested = defaultdict(dict)
    for (outer, inner), totals in groups.items():
        nested[outer][inner] = totals
    for outer, entries in nested.items():
        for inner, totals in entries.items():
            yield (outer, inner), totals


def profit_fields(item, totals, recipe_cost, by_revenue):
    price = Decimal(str(item.price))
    revenue, cost = float(totals.revenue), float(totals.cost)
    return dict(
        menu_item_id=item.menu_item_id,
        menu_item_name=item.name,
        quantity_sold=totals.quantity,
        revenue=round(revenue, 2),
        recipe_cost=round(float(recipe_cost), 2),
        total_cost=round(cost, 2),
        contribution_margin=round(revenue - cost, 2),
        gross_margin_pct=(
            round(float((price - recipe_cost) / price * 100), 2) if price > 0 else 0.0
        ),
        food_cost_pct=round(float(recipe_cost / price * 100), 2) if price > 0 else 0.0,
        metric=round(revenue if by_revenue else totals.quantity, 2),
    )


def get_sales_breakdown_pro(sales, menu_lookup, cost_cache, by_revenue=False):
    groups = costed_groups(
        sales, menu_lookup, cost_cache, lambda s: (s.menu_item_id, s.sales_channel)
    )
    total = float(
        sum(t.revenue if by_revenue else t.quantity for t in groups.values()) or 1
    )
    results = []
    for (mid, channel), totals in nested_group_items(groups):
        item = menu_lookup[mid]
        fields = profit_fields(
            item, totals, cost_cache.get(mid, Decimal(0)), by_revenue
        )
        metric = float(totals.revenue if by_revenue else totals.quantity)
        fields.update(
            category=item.category,
            sales_channel=channel,
            percent_of_total=round(metric / total * 100, 2),
        )
        fields["metric"] = round(metric, 2)
        results.append(fields)
    return results


def get_sales_over_time_pro(sales, menu_lookup, cost_cache, by_revenue=False):
    groups = costed_groups(
        sales, menu_lookup, cost_cache, lambda s: (sales_day(s), s.menu_item_id)
    )
    return [
        dict(
            sale_date=day,
            menu_item_id=mid,
            menu_item_name=menu_lookup[mid].name,
            quantity=t.quantity,
            revenue=round(float(t.revenue), 2),
            cost=round(float(t.cost), 2),
            contribution_margin=round(float(t.revenue) - float(t.cost), 2),
            metric=round(float(t.revenue) if by_revenue else t.quantity, 2),
        )
        for (day, mid), t in nested_group_items(groups)
    ]


def get_top_bottom_items_pro(
    sales, menu_lookup, cost_cache, by_revenue=False, top=True, count=10
):
    groups = costed_groups(sales, menu_lookup, cost_cache, lambda s: s.menu_item_id)
    ranked = sorted(
        groups.items(),
        key=lambda pair: float(pair[1].revenue if by_revenue else pair[1].quantity),
        reverse=top,
    )[:count]
    return [
        profit_fields(
            menu_lookup[mid], totals, cost_cache.get(mid, Decimal(0)), by_revenue
        )
        for mid, totals in ranked
    ]
