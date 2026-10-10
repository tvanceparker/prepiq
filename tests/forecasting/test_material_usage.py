from datetime import date, datetime, timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest

from app.db.models.restaurants_orm import Restaurant
from app.db.models.menu_items_orm import MenuItem
from app.db.models.recipes_orm import Recipe
from app.db.models.menu_item_recipes_orm import MenuItemRecipe
from app.db.models.recipe_ingredients_orm import RecipeIngredient
from app.db.models.batch_recipes_orm import BatchRecipe
from app.db.models.batch_recipe_ingredients_orm import BatchRecipeIngredient
from app.db.models.sales_orm import Sales
from app.services.sales.material_usage_service import SalesMaterialUsageService
from app.services.catalog.material_demand_service import MaterialDemandService
from app.services.inventory.statistics_service import InventoryStatsService

DAY = date(2026, 5, 1)
D = Decimal


async def seed(db):
    db.add_all(
        [
            Restaurant(restaurant_id=1, name="Main"),
            Restaurant(restaurant_id=2, name="Other"),
            MenuItem(menu_item_id=11, restaurant_id=1, name="Burger", price=10),
            Recipe(recipe_id=31, restaurant_id=1, name="Burger"),
            MenuItemRecipe(menu_item_id=11, restaurant_id=1, recipe_id=31),
            RecipeIngredient(
                recipe_id=31,
                restaurant_id=1,
                reference_id=101,
                ingredient_type="ingredient",
                quantity_used=D("0.000001"),
                unit="kg",
            ),
            RecipeIngredient(
                recipe_id=31,
                restaurant_id=1,
                reference_id=41,
                ingredient_type="batch",
                quantity_used=D("250"),
                unit="g",
            ),
            BatchRecipe(
                batch_recipe_id=41,
                restaurant_id=1,
                name="Sauce",
                yield_quantity=D("2"),
                yield_unit="kg",
            ),
            BatchRecipeIngredient(
                batch_recipe_id=41,
                restaurant_id=1,
                reference_id=102,
                ingredient_type="ingredient",
                quantity_used=D("500"),
                unit="g",
            ),
            Sales(
                restaurant_id=1,
                menu_item_id=11,
                quantity_sold=3,
                business_date=DAY,
                sale_timestamp=datetime.combine(
                    DAY + timedelta(days=1), datetime.min.time()
                ),
            ),
            Sales(
                restaurant_id=1,
                menu_item_id=11,
                quantity_sold=99,
                business_date=DAY + timedelta(days=1),
                sale_timestamp=datetime.combine(
                    DAY + timedelta(days=1), datetime.min.time()
                ),
            ),
            Sales(
                restaurant_id=2,
                menu_item_id=11,
                quantity_sold=99,
                business_date=DAY,
                sale_timestamp=datetime.combine(DAY, datetime.min.time()),
            ),
        ]
    )
    await db.commit()


@pytest.mark.asyncio
async def test_actual_sales_material_usage_matches_forecast_catalog_expansion(db):
    await seed(db)
    with patch("h2o.init", side_effect=AssertionError("Usage must not initialize H2O")):
        usage = await SalesMaterialUsageService(
            db, 1
        ).derive_ingredient_usage_from_sales(1, as_of_date=DAY)
        stats = InventoryStatsService(db, 1)
        stats.as_of_date = DAY
        assert await stats._get_sales_derived_usage(1) == usage
    assert usage == {101: {DAY: D("0.000003")}, 102: {DAY: D("0.1875")}}
    catalog = MaterialDemandService(db, 1)
    batches = await catalog.generate_batch_recipe_breakdown(
        {11: {"daily_breakdown": [(DAY, 3)]}}
    )
    assert batches[0]["required_quantity"] == D("0.75")
    material = await catalog.generate_ingredient_breakdown(
        [{"menu_item_id": 11, "forecast_date": DAY, "predicted_quantity": 3}], batches
    )
    assert {row["ingredient_id"]: row["quantity"] for row in material} == {
        101: D("0.000003"),
        102: D("0.1875"),
    }
    assert (
        await SalesMaterialUsageService(db, 1).derive_ingredient_usage_from_sales(
            1, as_of_date=DAY - timedelta(days=1)
        )
        == {}
    )


@pytest.mark.asyncio
async def test_invalid_batch_yields_and_cycles_remain_explicit_errors(db):
    await seed(db)
    batch = await db.get(BatchRecipe, 41)
    batch.yield_quantity = 0
    await db.flush()
    with pytest.raises(ValueError, match="invalid yield"):
        await SalesMaterialUsageService(db, 1).derive_ingredient_usage_from_sales(
            1, as_of_date=DAY
        )
    batch.yield_quantity = 2
    db.add(
        BatchRecipeIngredient(
            batch_recipe_id=41,
            restaurant_id=1,
            reference_id=41,
            ingredient_type="batch",
            quantity_used=1,
            unit="kg",
        )
    )
    await db.flush()
    with pytest.raises(ValueError, match="cycle"):
        await SalesMaterialUsageService(db, 1).derive_ingredient_usage_from_sales(
            1, as_of_date=DAY
        )
