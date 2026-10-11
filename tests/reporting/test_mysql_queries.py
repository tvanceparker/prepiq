"""Production-dialect report queries, using the disposable schema shared by CI."""

from datetime import date
import pytest
from sqlalchemy import event
from sqlalchemy.ext.asyncio import async_sessionmaker
from tests.food_waste.test_mysql_concurrency import mysql_engine
from app.db.models.ingredients_orm import Ingredient
from app.db.models.supplier_orm import Supplier
from app.db.models.ingredient_supplier_orm import IngredientSupplier
from app.db.models.menu_items_orm import MenuItem
from app.db.models.recipes_orm import Recipe
from app.db.models.recipe_ingredients_orm import RecipeIngredient
from app.db.models.menu_item_recipes_orm import MenuItemRecipe
from app.db.models.purchase_orders_orm import PurchaseOrder
from app.db.models.purchase_order_items_orm import PurchaseOrderItem
from app.services.reporting.profit_analytics_service import ProfitAnalyticsService
from app.services.reporting.dashboard_query_service import DashboardQueryService
from app.services.reporting.waste_analytics_service import WasteAnalyticsService
from app.services.reporting.costing import CurrentSupplierRecipeValuation

__all__ = ["mysql_engine"]
pytestmark = pytest.mark.mysql


@pytest.mark.asyncio
async def test_report_price_ranking_joins_and_read_only_dashboard(mysql_engine):
    sessions = async_sessionmaker(mysql_engine, expire_on_commit=False)
    day = date(2026, 5, 5)
    async with sessions() as db:
        db.add_all(
            [
                Ingredient(ingredient_id=1, restaurant_id=1, name="Tomato", unit="kg"),
                Ingredient(
                    ingredient_id=2,
                    restaurant_id=2,
                    name="Private ingredient",
                    unit="kg",
                ),
                Supplier(supplier_id=1, restaurant_id=1, name="Produce"),
                IngredientSupplier(
                    ingredient_supplier_id=1,
                    restaurant_id=1,
                    ingredient_id=1,
                    supplier_id=1,
                    unit="kg",
                    cost_per_unit=8,
                    preferred=True,
                    lead_time_days=0,
                ),
                MenuItem(menu_item_id=1, restaurant_id=1, name="Dish", price=20),
                Recipe(recipe_id=1, restaurant_id=1, name="Dish recipe"),
                RecipeIngredient(
                    recipe_ingredient_id=1,
                    restaurant_id=1,
                    recipe_id=1,
                    reference_id=1,
                    ingredient_type="ingredient",
                    quantity_used=0.5,
                    unit="kg",
                ),
                MenuItemRecipe(menu_item_id=1, recipe_id=1, restaurant_id=1),
                PurchaseOrder(
                    order_id=1,
                    restaurant_id=1,
                    supplier_id=1,
                    order_date=day,
                    status="received",
                ),
                PurchaseOrderItem(
                    order_item_id=1,
                    restaurant_id=1,
                    order_id=1,
                    ingredient_id=1,
                    unit_price=7,
                    total_item_price=70,
                    quantity_ordered=10,
                    unit="kg",
                ),
                PurchaseOrderItem(
                    order_item_id=2,
                    restaurant_id=1,
                    order_id=1,
                    ingredient_id=1,
                    unit_price=6,
                    total_item_price=12,
                    quantity_ordered=2,
                    unit="kg",
                ),
                PurchaseOrderItem(
                    order_item_id=3,
                    restaurant_id=1,
                    order_id=1,
                    ingredient_id=2,
                    unit_price=100,
                    total_item_price=10000,
                    quantity_ordered=100,
                    unit="kg",
                ),
            ]
        )
        await db.commit()
        statements = []

        def record(connection, cursor, statement, parameters, context, many):
            statements.append(statement.strip().split()[0].upper())

        event.listen(mysql_engine.sync_engine, "before_cursor_execute", record)
        try:
            service = ProfitAnalyticsService(db, 1)
            for granularity in ["daily", "weekly"]:
                trend = await service.get_ingredient_cost_trends(day, day, granularity)
                assert trend.total_cost == 82 and trend.series[0].total_quantity == 12
            profitability = await service.get_dish_profitability()
            assert profitability.items[0].total_food_cost == 3
            assert profitability.items[0].gross_margin == 17
            current = await CurrentSupplierRecipeValuation(db, 1).for_menu_items([1])
            assert current[1] == 4
            dashboard = await DashboardQueryService(db, 1).get_pro_daily_overview()
            assert dashboard.active_menu_items == 1 and dashboard.total_recipes == 1
            assert (
                await WasteAnalyticsService(db, 1).get_summary(day, day)
            ).total_waste_cost == 0
            assert set(statements) == {"SELECT"}
            assert not db.new and not db.dirty and not db.deleted
        finally:
            event.remove(mysql_engine.sync_engine, "before_cursor_execute", record)
