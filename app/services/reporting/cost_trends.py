"""Purchase spend buckets; costs and quantities retain their existing report semantics."""

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from typing import Dict
from app.schemas.profit_analytics_dto import (
    IngredientCostTrendSeries,
    IngredientCostTrendPoint,
    IngredientCostTrendsResponse,
)


def normalize_bucket(bucket_date, granularity):
    return (
        bucket_date
        if granularity == "daily"
        else bucket_date - timedelta(days=bucket_date.weekday())
    )


def build_cost_trends(results, start_date, end_date, granularity):
    series_map: Dict[int, IngredientCostTrendSeries] = {}

    point_accumulator: Dict[int, Dict[date, Dict[str, float]]] = defaultdict(
        lambda: defaultdict(lambda: {"cost": 0.0, "qty": 0.0})
    )

    for data in results:
        bucket_date = data.get("bucket_date")
        if bucket_date is None:
            continue

        bucket_start = normalize_bucket(bucket_date, granularity)
        quantity = float(data.get("quantity_ordered") or 0)

        total_item_price = data.get("total_item_price")
        if isinstance(total_item_price, Decimal):
            total_item_price = float(total_item_price)
        if total_item_price is None:
            unit_price = data.get("unit_price") or 0
            if isinstance(unit_price, Decimal):
                unit_price = float(unit_price)
            total_item_price = unit_price * quantity

        cost = float(total_item_price or 0)

        ingredient_id = data.get("ingredient_id")
        if ingredient_id not in series_map:
            series_map[ingredient_id] = IngredientCostTrendSeries(
                ingredient_id=ingredient_id,
                ingredient_name=data.get("ingredient_name"),
                supplier_id=data.get("supplier_id"),
                supplier_name=data.get("supplier_name"),
                unit=data.get("unit"),
                points=[],
                total_cost=0.0,
                total_quantity=0.0,
                avg_unit_price=None,
            )

        point_data = point_accumulator[ingredient_id][bucket_start]
        point_data["cost"] += cost
        point_data["qty"] += quantity
        series_map[ingredient_id].total_cost += cost
        series_map[ingredient_id].total_quantity = (
            series_map[ingredient_id].total_quantity or 0
        ) + quantity

    for ingredient_id, buckets in point_accumulator.items():
        series = series_map[ingredient_id]
        for bucket_start, agg in sorted(buckets.items(), key=lambda item: item[0]):
            avg_price = None
            if agg["qty"]:
                avg_price = agg["cost"] / agg["qty"]
            series.points.append(
                IngredientCostTrendPoint(
                    bucket_start=bucket_start,
                    total_cost=round(agg["cost"], 2),
                    total_quantity=round(agg["qty"], 4) if agg["qty"] else None,
                    avg_unit_price=(
                        round(avg_price, 4) if avg_price is not None else None
                    ),
                )
            )

        if series.total_quantity:
            series.avg_unit_price = series.total_cost / series.total_quantity

    series_list = sorted(series_map.values(), key=lambda s: s.total_cost, reverse=True)

    overall_total = sum(s.total_cost for s in series_list)

    return IngredientCostTrendsResponse(
        granularity=granularity,
        start_date=start_date,
        end_date=end_date,
        total_cost=round(overall_total, 2),
        series=series_list,
    )
