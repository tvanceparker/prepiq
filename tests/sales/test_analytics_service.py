from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest

from app.db.models.sales_orm import Sales
from app.db.models.recipes_orm import Recipe
from app.db.models.recipe_ingredients_orm import RecipeIngredient
from app.db.models.menu_item_recipes_orm import MenuItemRecipe
from app.db.models.ingredient_supplier_orm import IngredientSupplier
from app.services.reporting.sales_analytics_service import SalesAnalyticsService

DAY = date(2026, 5, 1)


async def seed(db):
    db.add_all(
        [
            Recipe(recipe_id=31, restaurant_id=1, name="Burger"),
            MenuItemRecipe(menu_item_id=11, recipe_id=31, restaurant_id=1),
            RecipeIngredient(
                recipe_id=31,
                restaurant_id=1,
                reference_id=101,
                ingredient_type="ingredient",
                quantity_used=Decimal("0.5"),
                unit="kg",
            ),
            RecipeIngredient(
                recipe_id=31,
                restaurant_id=1,
                reference_id=99,
                ingredient_type="batch",
                quantity_used=Decimal("9"),
                unit="kg",
            ),
        ]
    )
    preferred = await db.get(IngredientSupplier, 201)
    preferred.preferred = True
    preferred.cost_per_unit = 4
    for mid, tenant, channel, quantity in [
        (11, 1, "Walk-in", 2),
        (11, 1, "Delivery", 1),
        (12, 1, "Walk-in", 2),
        (13, 1, "Walk-in", 99),
        (21, 2, "Walk-in", 99),
    ]:
        db.add(
            Sales(
                menu_item_id=mid,
                restaurant_id=tenant,
                sales_channel=channel,
                quantity_sold=quantity,
                business_date=DAY,
                sale_timestamp=datetime.combine(
                    DAY + timedelta(days=1), datetime.min.time()
                ),
            )
        )
    await db.commit()


@pytest.mark.asyncio
@pytest.mark.parametrize("by_revenue", [False, True])
async def test_basic_reports_preserve_business_dates_active_items_and_tenant_scope(
    sales_db, by_revenue
):
    await seed(sales_db)
    service = SalesAnalyticsService(sales_db, 1, "basic")
    breakdown = await service.get_sales_breakdown(DAY, DAY, by_revenue)
    metrics = {(r["menu_item_id"], r["sales_channel"]): r["metric"] for r in breakdown}
    assert metrics == (
        {(11, "Walk-in"): 20, (11, "Delivery"): 10, (12, "Walk-in"): 6}
        if by_revenue
        else {(11, "Walk-in"): 2, (11, "Delivery"): 1, (12, "Walk-in"): 2}
    )
    assert sorted(r["percent_of_total"] for r in breakdown) == (
        [16.67, 27.78, 55.56] if by_revenue else [20.0, 40.0, 40.0]
    )
    over_time = await service.get_sales_over_time(DAY, DAY, by_revenue)
    assert {r["sale_date"] for r in over_time} == {DAY.isoformat()}
    assert {r["menu_item_id"]: r["metric"] for r in over_time} == (
        {11: 30, 12: 6} if by_revenue else {11: 3, 12: 2}
    )
    assert (
        await service.get_top_bottom_items(DAY, DAY, by_revenue, top=True, count=1)
    )[0]["menu_item_id"] == 11
    assert (
        await service.get_top_bottom_items(DAY, DAY, by_revenue, top=False, count=1)
    )[0]["menu_item_id"] == 12


@pytest.mark.asyncio
@pytest.mark.parametrize("by_revenue", [False, True])
async def test_full_reports_keep_current_supplier_valuation_without_batch_cost_consolidation(
    sales_db, by_revenue
):
    await seed(sales_db)
    service = SalesAnalyticsService(sales_db, 1, "full")
    assert (await service.valuation.for_menu_items([11]))[11] == Decimal("2.00")
    assert (await service.valuation.for_menu_items([12]))[12] == Decimal("0.00")
    breakdown = await service.get_sales_breakdown_pro(DAY, DAY, by_revenue)
    burger = next(
        r
        for r in breakdown
        if r["menu_item_id"] == 11 and r["sales_channel"] == "Walk-in"
    )
    assert (
        burger["recipe_cost"] == 2
        and burger["total_cost"] == 4
        and burger["contribution_margin"] == 16
    )
    assert burger["gross_margin_pct"] == 80 and burger["food_cost_pct"] == 20
    over_time = await service.get_sales_over_time_pro(DAY, DAY, by_revenue)
    burger = next(r for r in over_time if r["menu_item_id"] == 11)
    assert burger["sale_date"] == DAY and burger["quantity"] == 3
    assert (
        burger["revenue"] == 30
        and burger["cost"] == 6
        and burger["contribution_margin"] == 24
    )
    assert (
        await service.get_top_bottom_items_pro(DAY, DAY, by_revenue, top=True, count=1)
    )[0]["menu_item_id"] == 11
    assert (
        await service.get_top_bottom_items_pro(DAY, DAY, by_revenue, top=False, count=1)
    )[0]["menu_item_id"] == 12
    for method in [
        service.get_sales_breakdown_pro,
        service.get_sales_over_time_pro,
        service.get_top_bottom_items_pro,
    ]:
        assert (
            await method(DAY - timedelta(days=1), DAY - timedelta(days=1), by_revenue)
            == []
        )
