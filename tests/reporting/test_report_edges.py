from datetime import datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
import pytest
from app.services.reporting.sales_margins import (
    get_sales_breakdown_pro,
    get_sales_over_time_pro,
)
from app.services.reporting.cost_trends import build_cost_trends
from app.services.reporting.costing import (
    CurrentSupplierRecipeValuation,
    CurrentOfferWasteValuation,
)
from app.services.reporting.profit_analytics_service import ProfitAnalyticsService
from app.services.reporting.sales_analytics_service import SalesAnalyticsService
from app.db.models.sales_orm import Sales
from app.db.models.inventory_usage_log_orm import InventoryUsageLog
from app.db.models.ingredient_supplier_orm import IngredientSupplier
from tests.reporting.conftest import DAY


def test_costed_report_rounding_zero_price_and_group_order():
    menu = {
        1: SimpleNamespace(menu_item_id=1, name="One", price=0, category=None),
        2: SimpleNamespace(menu_item_id=2, name="Two", price=3, category=None),
    }
    sales = [
        SimpleNamespace(
            menu_item_id=mid, quantity_sold=1, sales_channel=channel, business_date=day
        )
        for mid, channel, day in [
            (1, "A", DAY),
            (2, "A", DAY + timedelta(days=1)),
            (1, "B", DAY),
        ]
    ]
    costs = {1: Decimal("0.333333"), 2: Decimal("1.234567")}
    breakdown = get_sales_breakdown_pro(sales, menu, costs, by_revenue=True)
    assert [(r["menu_item_id"], r["sales_channel"]) for r in breakdown] == [
        (1, "A"),
        (1, "B"),
        (2, "A"),
    ]
    assert breakdown[0]["gross_margin_pct"] == 0 and breakdown[0]["food_cost_pct"] == 0
    assert breakdown[0]["contribution_margin"] == -0.33
    over_time = get_sales_over_time_pro(sales, menu, costs)
    assert over_time[0]["quantity"] == 2 and over_time[0]["cost"] == 0.67
    assert over_time[0]["contribution_margin"] == -0.67


def test_cost_trend_total_fallback_zero_quantity_and_weighted_points():
    base = dict(
        ingredient_id=101,
        ingredient_name="Tomato",
        supplier_id=301,
        supplier_name="Produce",
        unit="kg",
        bucket_date=DAY,
    )
    rows = [
        {
            **base,
            "quantity_ordered": 2,
            "unit_price": Decimal("3"),
            "total_item_price": None,
        },
        {
            **base,
            "quantity_ordered": 1,
            "unit_price": Decimal("6"),
            "total_item_price": Decimal("6"),
        },
        {
            **base,
            "ingredient_id": 102,
            "quantity_ordered": 0,
            "unit_price": None,
            "total_item_price": None,
        },
        {
            **base,
            "bucket_date": None,
            "quantity_ordered": 100,
            "unit_price": 100,
            "total_item_price": 10000,
        },
    ]
    result = build_cost_trends(rows, DAY, DAY, "daily")
    assert result.total_cost == 12 and result.series[0].avg_unit_price == 4
    assert result.series[0].points[0].total_quantity == 3
    assert result.series[1].points[0].avg_unit_price is None
    assert result.series[1].avg_unit_price is None


@pytest.mark.asyncio
async def test_multi_day_heatmap_normalizes_and_weekdays_average_observed_days(
    reporting_db,
):
    second = DAY + timedelta(days=7)
    reporting_db.add(
        Sales(
            restaurant_id=1,
            menu_item_id=11,
            quantity_sold=4,
            business_date=second,
            sale_timestamp=datetime.combine(second, datetime.min.time()),
        )
    )
    await reporting_db.commit()
    service = SalesAnalyticsService(reporting_db, 1)
    heat = await service.get_sales_heatmap_data(DAY, second, normalize=True)
    burger = [row for row in heat["by_menu_item"] if row["menu_item_id"] == 11]
    assert [(row["value"], row["normalized_value"]) for row in burger] == [
        (2, 0),
        (4, 1),
    ]
    main = [row for row in heat["by_category"] if row["category"] == "Main"]
    assert [row["normalized_value"] for row in main] == [0, 1]
    assert (await service.get_weekday_sales_avg(DAY, second))[DAY.weekday()][
        "average_value"
    ] == 3.5


@pytest.mark.asyncio
async def test_missing_and_mismatched_lot_offers_use_scoped_fallback(reporting_db):
    movement = await reporting_db.get(InventoryUsageLog, 81)
    wrong_lot = SimpleNamespace(
        inventory_id=999, batch_recipe_id=None, ingredient_supplier_id=201
    )
    policy = CurrentOfferWasteValuation(reporting_db, 1)
    assert (await policy.for_movements([movement], {movement.lot_id: wrong_lot}))[
        81
    ] == 16
    mismatched_offer = SimpleNamespace(
        inventory_id=11, batch_recipe_id=None, ingredient_supplier_id=202
    )
    # Make the other ingredient's offer active so mismatching, rather than inactivity, causes fallback.
    (await reporting_db.get(IngredientSupplier, 202)).is_active = True
    await reporting_db.commit()
    assert (
        await policy.for_movements([movement], {movement.lot_id: mismatched_offer})
    )[81] == 16
    assert (
        await CurrentSupplierRecipeValuation(reporting_db, 1).for_menu_items([]) == {}
    )
    assert (
        await ProfitAnalyticsService(reporting_db, 999).get_dish_profitability()
    ).total_items == 0
