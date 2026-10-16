"""Expand dated menu demand using tenant-scoped catalog definitions.

This read-only operation accepts actual or predicted demand. It does not train
models, plan net prep, or mutate stock. Prepared components expand to raw inputs
only when computing gross ingredient demand.
"""

from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from app.repositories.catalog.menu_item_recipes_repo import MenuItemRecipeRepository
from app.repositories.catalog.recipe_ingredients_repo import RecipeIngredientRepository
from app.repositories.catalog.batch_recipes_repo import BatchRecipeRepository
from app.repositories.catalog.batch_recipe_ingredients_repo import (
    BatchRecipeIngredientRepository,
)
from app.repositories.catalog.ingredients_repo import IngredientRepository
from app.services.catalog.recipe_usage import RecipeUsageExpander
from app.utils.unit_conversion import convert_unit, normalize_unit


class MaterialDemandService:
    def __init__(self, db, restaurant_id, subscription_tier=None, employee_id=None):
        self.menu_item_recipe_repo = MenuItemRecipeRepository(db, restaurant_id)
        self.recipe_ingredient_repo = RecipeIngredientRepository(db, restaurant_id)
        self.batch_recipe_repo = BatchRecipeRepository(db, restaurant_id)
        self.batch_recipe_ingredients_repo = BatchRecipeIngredientRepository(
            db, restaurant_id
        )
        self.ingredient_repo = IngredientRepository(db, restaurant_id)

    async def generate_batch_recipe_breakdown(
        self, forecast_breakdown: Dict[int, Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        batch_breakdown: Dict[date, Dict[int, Decimal]] = defaultdict(
            lambda: defaultdict(Decimal)
        )
        batch_units: Dict[date, Dict[int, str]] = defaultdict(dict)

        for menu_item_id, data in forecast_breakdown.items():
            daily_breakdown = data.get("daily_breakdown", [])
            for forecast_date, predicted_quantity in daily_breakdown:
                predicted_qty_decimal = Decimal(str(predicted_quantity))

                menu_item_recipes = await self.menu_item_recipe_repo.get_by_menu_item(
                    menu_item_id
                )

                for mir in menu_item_recipes:
                    batch_requirements = await self._expand_recipe_batch_requirements(
                        mir.recipe_id,
                        predicted_qty_decimal,
                    )
                    for batch_recipe_id, total_qty in batch_requirements.items():
                        batch_breakdown[forecast_date][batch_recipe_id] += total_qty
                        if batch_recipe_id not in batch_units[forecast_date]:
                            batch_recipe = await self.batch_recipe_repo.get_by_id(
                                batch_recipe_id
                            )
                            batch_units[forecast_date][batch_recipe_id] = (
                                getattr(batch_recipe, "yield_unit", None) or "count"
                            )

        result: List[Dict[str, Any]] = []
        for forecast_date, batches in batch_breakdown.items():
            for batch_recipe_id, qty in batches.items():
                result.append(
                    {
                        "batch_recipe_id": batch_recipe_id,
                        "forecast_date": forecast_date,
                        "required_quantity": qty,
                        "unit": batch_units[forecast_date].get(
                            batch_recipe_id, "count"
                        ),
                    }
                )
        return result

    async def generate_ingredient_breakdown(
        self,
        forecast_breakdown: List[Dict[str, Any]],
        batch_recipe_breakdown: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        ingredient_map: Dict[date, Dict[Tuple[int, str, int], Decimal]] = defaultdict(
            lambda: defaultdict(Decimal)
        )
        ingredient_ids_used: set[int] = set()

        for entry in forecast_breakdown:
            menu_item_id = entry["menu_item_id"]
            forecast_date = entry["forecast_date"]
            predicted_quantity = Decimal(str(entry["predicted_quantity"]))

            recipe_ids = await self.menu_item_recipe_repo.get_recipe_ids_for_menu_item(
                menu_item_id
            )

            for recipe_id in recipe_ids:
                ingredient_requirements = (
                    await self._expand_recipe_ingredient_requirements(
                        recipe_id,
                        predicted_quantity,
                    )
                )
                for ingredient_id, total_qty in ingredient_requirements.items():
                    ingredient_ids_used.add(ingredient_id)
                    ingredient_map[forecast_date][
                        (ingredient_id, "menu_item", menu_item_id)
                    ] += total_qty

        for batch in batch_recipe_breakdown:
            batch_recipe_id = batch["batch_recipe_id"]
            forecast_date = batch["forecast_date"]
            required_qty = Decimal(str(batch["required_quantity"]))

            batch_recipe = await self.batch_recipe_repo.get_by_id(batch_recipe_id)
            batch_yield_unit = getattr(batch_recipe, "yield_unit", None) or "count"
            batch_required_unit = batch.get("unit") or batch_yield_unit
            if normalize_unit(batch_required_unit) != normalize_unit(batch_yield_unit):
                try:
                    required_qty = convert_unit(
                        required_qty,
                        batch_required_unit,
                        batch_yield_unit,
                    )
                except ValueError:
                    raise

            ingredient_requirements = await self._expand_batch_ingredient_requirements(
                batch_recipe_id,
                required_qty,
            )
            for ingredient_id, total_qty in ingredient_requirements.items():
                ingredient_ids_used.add(ingredient_id)
                ingredient_map[forecast_date][
                    (ingredient_id, "batch_recipe", batch_recipe_id)
                ] += total_qty

        ingredient_units: Dict[int, str] = {}
        for ingredient_id in ingredient_ids_used:
            ingredient = await self.ingredient_repo.get_by_id(ingredient_id)
            ingredient_units[ingredient_id] = ingredient.unit or "count"

        result: List[Dict[str, Any]] = []
        for forecast_date, ingredients in ingredient_map.items():
            for (ingredient_id, source_type, source_id), qty in ingredients.items():
                result.append(
                    {
                        "ingredient_id": ingredient_id,
                        "forecast_date": forecast_date,
                        "quantity": qty,
                        "source_type": source_type,
                        "source_id": source_id,
                        "unit": ingredient_units.get(ingredient_id, "count"),
                    }
                )

        return result

    def _recipe_expander(self, leaf_types=("ingredient", "batch")):
        return RecipeUsageExpander(
            self.recipe_ingredient_repo,
            self.ingredient_repo,
            self.batch_recipe_repo,
            leaf_types,
        )

    async def _expand_recipe_batch_requirements(
        self, recipe_id, multiplier, visited=None
    ):
        _, batches = await self._recipe_expander(("batch",)).expand(
            recipe_id, multiplier, visited
        )
        return batches

    async def _expand_recipe_ingredient_requirements(
        self, recipe_id, multiplier, visited=None
    ):
        ingredients, _ = await self._recipe_expander(("ingredient",)).expand(
            recipe_id, multiplier, visited
        )
        return ingredients

    async def _expand_batch_ingredient_requirements(
        self,
        batch_recipe_id: int,
        required_quantity: Decimal,
        visited: Optional[set[int]] = None,
    ) -> Dict[int, Decimal]:
        visited = visited or set()
        if batch_recipe_id in visited:
            raise ValueError(
                f"Batch graph cycle detected while expanding batch recipe {batch_recipe_id}"
            )

        batch_recipe = await self.batch_recipe_repo.get_by_id(batch_recipe_id)
        if not batch_recipe:
            raise ValueError(
                f"Batch recipe {batch_recipe_id} not found while expanding ingredient requirements"
            )

        yield_qty = Decimal(str(batch_recipe.yield_quantity or 0))
        if not yield_qty.is_finite() or yield_qty <= 0:
            raise ValueError(
                f"Batch recipe {batch_recipe_id} has invalid yield quantity {batch_recipe.yield_quantity}"
            )

        visited.add(batch_recipe_id)
        ingredient_requirements: Dict[int, Decimal] = defaultdict(Decimal)
        components = await self.batch_recipe_ingredients_repo.get_by_batch_recipe_id(
            batch_recipe_id
        )

        for component in components:
            component_type = getattr(component, "ingredient_type", None)
            component_type = getattr(component_type, "value", component_type)
            if component_type not in {"ingredient", "batch"}:
                component_type = (
                    "ingredient"
                    if getattr(component, "ingredient_id", None) is not None
                    else "batch"
                )
            component_quantity = Decimal(str(component.quantity_used or 0))
            reference_id = getattr(component, "reference_id", None)
            if reference_id is None:
                reference_id = getattr(component, "ingredient_id", None)
            if (
                not reference_id
                or not component_quantity.is_finite()
                or component_quantity < 0
            ):
                raise ValueError("Invalid batch component quantity or reference")
            if component_quantity == 0:
                continue

            if component_type == "ingredient":
                ingredient = await self.ingredient_repo.get_by_id(reference_id)
                if not ingredient:
                    raise ValueError(f"Missing ingredient {reference_id}")

                ingredient_unit = (
                    getattr(ingredient, "unit", None) or component.unit or "count"
                )
                if normalize_unit(component.unit or ingredient_unit) != normalize_unit(
                    ingredient_unit
                ):
                    try:
                        component_quantity = convert_unit(
                            component_quantity,
                            component.unit,
                            ingredient_unit,
                        )
                    except ValueError:
                        raise

                ingredient_requirements[int(reference_id)] += (
                    component_quantity / yield_qty
                ) * required_quantity
                continue

            nested_batch = await self.batch_recipe_repo.get_by_id(reference_id)
            if not nested_batch:
                raise ValueError(f"Missing child batch {reference_id}")

            nested_batch_unit = (
                getattr(nested_batch, "yield_unit", None) or component.unit or "count"
            )
            if normalize_unit(component.unit or nested_batch_unit) != normalize_unit(
                nested_batch_unit
            ):
                try:
                    component_quantity = convert_unit(
                        component_quantity,
                        component.unit,
                        nested_batch_unit,
                    )
                except ValueError:
                    raise

            nested_required_quantity = (
                component_quantity / yield_qty
            ) * required_quantity
            nested_requirements = await self._expand_batch_ingredient_requirements(
                int(reference_id),
                nested_required_quantity,
                visited.copy(),
            )
            for ingredient_id, quantity in nested_requirements.items():
                ingredient_requirements[ingredient_id] += quantity

        return ingredient_requirements
