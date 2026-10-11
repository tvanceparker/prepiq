from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from app.services.reporting.costing import (
    CurrentSupplierRecipeValuation,
    current_recipe_price,
    latest_purchase_prices,
    preferred_offer,
)
from app.services.reporting.profit_analytics_service import ProfitAnalyticsService
from app.db.models.purchase_orders_orm import PurchaseOrder
from app.db.models.purchase_order_items_orm import PurchaseOrderItem
from tests.reporting.conftest import DAY


@pytest.mark.asyncio
async def test_distinct_current_offer_and_latest_po_definitions(reporting_db):
    current = await CurrentSupplierRecipeValuation(reporting_db, 1).for_menu_items(
        [11, 12, 21]
    )
    assert current == {11: Decimal("4"), 12: Decimal(0), 21: Decimal(0)}
    # Dates are metadata; prices still come from the latest purchase, even outside the window.
    response = await ProfitAnalyticsService(reporting_db, 1).get_dish_profitability(
        DAY - timedelta(days=100), DAY - timedelta(days=90)
    )
    burger = next(i for i in response.items if i.menu_item_id == 11)
    assert burger.ingredient_cost == 3.5
    assert burger.batch_cost == 4.2
    assert burger.total_food_cost == 7.7 and burger.gross_margin == 2.3
    assert burger.food_cost_pct == 77
    assert response.total_items == 3  # Includes archived local menu items.
    assert response.average_margin == 2.43
    assert response.start_date == DAY - timedelta(days=100)
    assert burger.sales_count is None and burger.revenue is None


@pytest.mark.asyncio
async def test_latest_po_date_tie_and_explicit_zero_price(reporting_db):
    reporting_db.add_all(
        [
            PurchaseOrder(
                order_id=52,
                restaurant_id=1,
                supplier_id=301,
                order_date=DAY,
                status="cancelled",
            ),
            PurchaseOrderItem(
                order_item_id=64,
                restaurant_id=1,
                order_id=52,
                ingredient_id=101,
                quantity_ordered=10,
                unit="kg",
                unit_price=9,
                total_item_price=90,
            ),
            PurchaseOrderItem(
                order_item_id=65,
                restaurant_id=1,
                order_id=52,
                ingredient_id=101,
                quantity_ordered=10,
                unit="kg",
                unit_price=0,
                total_item_price=0,
            ),
        ]
    )
    await reporting_db.commit()
    result = await ProfitAnalyticsService(reporting_db, 1).get_dish_profitability()
    burger = next(i for i in result.items if i.menu_item_id == 11)
    assert (
        burger.total_food_cost == 0
    )  # Status eligibility is preserved; zero does not fall back.


@pytest.mark.parametrize(
    "granularity,bucket",
    [("daily", DAY), ("weekly", DAY - timedelta(days=DAY.weekday()))],
)
@pytest.mark.asyncio
async def test_cost_trends_scoped_weighted_and_filtered(
    reporting_db, granularity, bucket
):
    service = ProfitAnalyticsService(reporting_db, 1)
    result = await service.get_ingredient_cost_trends(DAY, DAY, granularity)
    assert result.total_cost == 70 and len(result.series) == 1
    series = result.series[0]
    assert series.ingredient_name == "Tomato" and series.supplier_name == "Produce Co"
    assert series.total_quantity == 10 and series.avg_unit_price == 7
    assert series.points[0].bucket_start == bucket
    assert series.points[0].total_cost == 70
    assert not (
        await service.get_ingredient_cost_trends(DAY, DAY, granularity, [102])
    ).series
    assert not (
        await service.get_ingredient_cost_trends(
            DAY, DAY, granularity, supplier_ids=[302]
        )
    ).series
    assert len(await service.get_sales()) == 2


@pytest.mark.parametrize(
    "method,args",
    [
        ("get_ingredient_cost_trends", (DAY, DAY - timedelta(days=1))),
        ("get_ingredient_cost_trends", (DAY, DAY, "monthly")),
        ("get_dish_profitability", (DAY, DAY - timedelta(days=1))),
    ],
)
@pytest.mark.asyncio
async def test_profit_rejects_invalid_inputs_even_without_rows(
    reporting_db, method, args
):
    with pytest.raises(HTTPException) as error:
        await getattr(ProfitAnalyticsService(reporting_db, 1), method)(*args)
    assert error.value.status_code == 400


def offer(identifier, cost, preferred=False, priority=None):
    return SimpleNamespace(
        ingredient_supplier_id=identifier,
        ingredient_id=101,
        cost_per_unit=cost,
        preferred=preferred,
        supplier_priority=priority,
    )


def test_price_selection_zero_missing_priority_and_po_total_fallback():
    offers = [offer(1, 4), offer(2, 0, True), offer(3, 9, priority=-1)]
    assert current_recipe_price(offers) == 4  # Legacy sales zero-preferred fallback.
    assert current_recipe_price([]) == 0
    assert (
        preferred_offer(offers).ingredient_supplier_id == 2
    )  # Waste honors zero preferred.
    assert (
        latest_purchase_prices([], offers)[101] == 9
    )  # Distinct legacy negative-priority override.
    assert (
        latest_purchase_prices(
            [
                dict(
                    ingredient_id=101,
                    unit_price=None,
                    total_item_price=12,
                    quantity_ordered=3,
                )
            ],
            offers,
        )[101]
        == 4
    )
    assert (
        latest_purchase_prices(
            [
                dict(
                    ingredient_id=101,
                    unit_price=None,
                    total_item_price=12,
                    quantity_ordered=0,
                )
            ],
            offers,
        )[101]
        == 9
    )
    assert preferred_offer([]) is None
