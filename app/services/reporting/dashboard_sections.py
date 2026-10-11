"""Pure dashboard sections using actual stock, schedules, sales and delivery values."""

from collections import defaultdict
from decimal import Decimal
from app.services.reporting.costing import preferred_offer
from app.services.utils.unit_conversion import convert_unit
from app.core.logging import logger


def inventory_section(stock, offers):
    by_ingredient = defaultdict(list)
    for offer in offers:
        by_ingredient[offer.ingredient_id].append(offer)
    summary = dict(
        total_ingredients=len(stock),
        critical_stock=0,
        low_stock=0,
        healthy_stock=0,
        total_value=0.0,
    )
    alerts = []
    value = Decimal(0)
    for inventory, ingredient in stock:
        quantity = float(inventory.quantity_on_hand or 0)
        minimum = float(inventory.min_stock_level or 0)
        status = (
            "critical"
            if quantity <= minimum * 0.25
            else ("low" if quantity <= minimum else "healthy")
        )
        summary[f"{status}_stock"] += 1
        if status != "healthy":
            alerts.append(
                dict(
                    ingredient_id=ingredient.ingredient_id,
                    ingredient_name=ingredient.name,
                    current_quantity=quantity,
                    unit=inventory.unit,
                    reorder_point=minimum,
                    status=status,
                )
            )
        offer = preferred_offer(by_ingredient[ingredient.ingredient_id])
        if offer:
            try:
                value += convert_unit(
                    inventory.quantity_on_hand or 0, inventory.unit, offer.unit
                ) * Decimal(str(offer.cost_per_unit or 0))
            except ValueError:
                logger.warning(
                    "Dashboard stock estimate excludes unsupported units for ingredient %s",
                    ingredient.ingredient_id,
                )
    summary["total_value"] = float(round(value, 2))
    return summary, alerts


def prep_section(rows, total_batches):
    tasks = []
    completed = 0
    for prep, name in rows:
        needed = float(prep.quantity_needed or 0)
        produced = float(prep.quantity_prepped or 0)
        done = prep.status == "completed"
        completed += int(done)
        tasks.append(
            dict(
                batch_recipe_id=prep.batch_recipe_id,
                batch_recipe_name=name,
                scheduled_quantity=int(needed),
                completed_quantity=int(produced),
                prep_date=prep.prep_date.isoformat(),
                status=prep.status or "scheduled",
            )
        )
    return tasks, dict(
        total_batches=total_batches,
        completed_today=completed,
        pending_today=len(tasks) - completed,
        avg_completion_rate=round(completed / len(tasks) * 100, 2) if tasks else 0.0,
    )


def menu_performance(menu, forecasts, sales):
    predicted = defaultdict(int)
    actual = defaultdict(int)
    for row in forecasts:
        predicted[row.menu_item_id] += row.forecasted_quantity
    for row in sales:
        actual[row.menu_item_id] += row.quantity_sold
    results = []
    for item in menu:
        if not item.is_active:
            continue
        forecast = predicted[item.menu_item_id]
        quantity = actual[item.menu_item_id]
        results.append(
            dict(
                menu_item_id=item.menu_item_id,
                name=item.name,
                category=item.category,
                sales_today=int(quantity),
                revenue_today=round(float(item.price or 0) * quantity, 2),
                forecast_today=int(forecast),
                variance=(
                    round(float((quantity - forecast) / forecast) * 100, 2)
                    if forecast
                    else 0.0
                ),
            )
        )
    return results


def delivery_section(orders, items):
    grouped = defaultdict(list)
    for item, name in items:
        grouped[item.order_id].append(
            dict(
                ingredient_name=name,
                quantity_ordered=float(item.quantity_ordered or 0),
                unit=item.unit or "",
            )
        )
    return [
        dict(
            order_id=po.order_id,
            supplier_name=name or "Unknown",
            expected_delivery_date=po.expected_delivery_date.isoformat(),
            order_date=po.order_date.isoformat(),
            status=po.status,
            total_items=len(grouped[po.order_id]),
            total_order_price=float(po.total_order_price or 0),
            items=grouped[po.order_id],
        )
        for po, name in orders
    ]
