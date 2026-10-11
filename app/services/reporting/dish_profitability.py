"""Latest-PO profitability calculation; current menu prices and whole-batch costs."""

from collections import defaultdict
from dataclasses import dataclass
from typing import Sequence, Mapping
from app.db.models.menu_items_orm import MenuItem
from app.db.models.recipe_ingredients_orm import RecipeIngredient
from app.db.models.batch_recipe_ingredients_orm import BatchRecipeIngredient
from app.db.models.menu_item_recipes_orm import MenuItemRecipe
from app.db.models.menu_item_batch_usage_orm import MenuItemBatchUsage
from app.schemas.profit_analytics_dto import (
    DishProfitabilityItem,
    DishProfitabilityResponse,
)


@dataclass(frozen=True)
class ProfitabilityInputs:
    menu: Sequence[MenuItem]
    recipe_components: Sequence[RecipeIngredient]
    batch_components: Sequence[BatchRecipeIngredient]
    menu_recipes: Sequence[MenuItemRecipe]
    menu_batches: Sequence[MenuItemBatchUsage]
    ingredient_prices: Mapping[int, float]


def build_dish_profitability(
    inputs: ProfitabilityInputs, start_date=None, end_date=None
):
    batch_costs = defaultdict(float)
    for component in inputs.batch_components:
        batch_costs[component.batch_recipe_id] += inputs.ingredient_prices.get(
            component.reference_id, 0.0
        ) * float(component.quantity_used or 0)
    recipes = defaultdict(list)
    for component in inputs.recipe_components:
        recipes[component.recipe_id].append(component)
    links = defaultdict(list)
    for link in inputs.menu_recipes:
        links[link.menu_item_id].append(link.recipe_id)
    batches = defaultdict(list)
    for usage in inputs.menu_batches:
        batches[usage.menu_item_id].append(usage)
    items = []
    for item in inputs.menu:
        price = float(item.price or 0)
        raw_cost = batch_cost = 0.0
        for recipe_id in links[item.menu_item_id]:
            for component in recipes[recipe_id]:
                quantity = float(component.quantity_used or 0)
                if component.ingredient_type == "ingredient":
                    raw_cost += (
                        inputs.ingredient_prices.get(component.reference_id, 0.0)
                        * quantity
                    )
                elif component.ingredient_type == "batch":
                    batch_cost += batch_costs[component.reference_id] * quantity
        for usage in batches[item.menu_item_id]:
            batch_cost += batch_costs[usage.batch_recipe_id] * float(
                usage.quantity_used or 0
            )
        total = raw_cost + batch_cost
        items.append(
            DishProfitabilityItem(
                menu_item_id=item.menu_item_id,
                name=item.name,
                category=item.category,
                price=round(price, 2),
                ingredient_cost=round(raw_cost, 2),
                batch_cost=round(batch_cost, 2),
                total_food_cost=round(total, 2),
                gross_margin=round(price - total, 2),
                food_cost_pct=round(total / price * 100, 2) if price else 0.0,
            )
        )
    return DishProfitabilityResponse(
        start_date=start_date,
        end_date=end_date,
        total_items=len(items),
        items=items,
        average_margin=(
            round(sum(i.gross_margin for i in items) / len(items), 2) if items else 0.0
        ),
        average_food_cost_pct=(
            round(sum(i.food_cost_pct for i in items) / len(items), 2) if items else 0.0
        ),
    )
