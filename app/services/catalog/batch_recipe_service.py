"""Prepared recipe definitions, component graphs, and usage history."""
from decimal import Decimal
from typing import List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from app.repositories.catalog.ingredients_repo import IngredientRepository
from app.repositories.catalog.batch_recipes_repo import BatchRecipeRepository
from app.repositories.catalog.recipes_repo import RecipeRepository
from app.repositories.catalog.recipe_ingredients_repo import RecipeIngredientRepository
from app.repositories.catalog.batch_recipe_ingredients_repo import BatchRecipeIngredientRepository
from app.repositories.prep.prep_schedule_repo import PrepScheduleRepository
from app.repositories.inventory.inventory_lot_repo import InventoryLotRepository
from app.repositories.catalog.catalog_graph_repo import CatalogGraphRepository
from app.services.catalog.graph_validation import active_reference_unit, reference_creates_cycle, validate_quantity, normalize_batch_component_type, units_are_compatible


class BatchRecipeService:
    def __init__(self, db: AsyncSession, restaurant_id: int, subscription_tier: str, employee_id: Optional[int]):
        self.graph_repo = CatalogGraphRepository(db, restaurant_id)
        self.db = db
        self.restaurant_id = restaurant_id
        self.subscription_tier = subscription_tier
        self.employee_id = employee_id
        self.ingredient_repo = IngredientRepository(db, restaurant_id)
        self.batch_recipe_repo = BatchRecipeRepository(db, restaurant_id)
        self.recipe_repo = RecipeRepository(db, restaurant_id)
        self.recipe_ingredient_repo = RecipeIngredientRepository(db, restaurant_id)
        self.batch_recipe_ingredient_repo = BatchRecipeIngredientRepository(db, restaurant_id)
        self.prep_schedule_repo = PrepScheduleRepository(db, restaurant_id)
        self.inventory_lot_repo = InventoryLotRepository(db, restaurant_id)

    async def _get_batch_component_reference_unit(self, reference_id, ingredient_type):
        return await active_reference_unit(ingredient_type, reference_id,
                    ingredients=self.ingredient_repo, batches=self.batch_recipe_repo)

    async def _batch_reference_creates_cycle(self, current_batch_id, referenced_batch_id, visited=None):
        return await reference_creates_cycle(current_batch_id, referenced_batch_id,
                    self.batch_recipe_ingredient_repo.get_by_batch_recipe_id, "batch", visited)

    async def _validate_batch_recipe_ingredients(
        self,
        ingredients: List[dict],
        current_batch_id: Optional[int] = None,
    ) -> None:
        for ingredient_data in ingredients:
            validate_quantity(ingredient_data["quantity_used"])
            reference_id = ingredient_data.get("reference_id") or ingredient_data.get("ingredient_id")
            if reference_id is None:
                raise ValueError("Ingredient must include reference_id or ingredient_id")

            ingredient_type = normalize_batch_component_type(
                ingredient_data.get("ingredient_type")
            )
            reference_unit = await self._get_batch_component_reference_unit(
                reference_id,
                ingredient_type,
            )
            requested_unit = ingredient_data.get("unit")

            if ingredient_type == "batch" and current_batch_id is not None:
                if await self._batch_reference_creates_cycle(current_batch_id, int(reference_id)):
                    raise ValueError(
                        f"Batch recipe reference {reference_id} would create a cycle."
                    )

            if not units_are_compatible(requested_unit, reference_unit):
                raise ValueError(
                    f"Unit '{requested_unit}' is incompatible with {ingredient_type} unit '{reference_unit}' for reference {reference_id}."
                )

    async def _validate_dependent_batch_reference_units(
        self,
        batch_recipe_id: int,
        candidate_yield_unit: Optional[str],
    ) -> None:
        if not candidate_yield_unit:
            return

        recipe_dependencies = await self.recipe_ingredient_repo.get_all_by_reference_id_and_type(
            ingredient_type="batch",
            reference_id=batch_recipe_id, for_update=True,
        )
        for dependency in recipe_dependencies:
            dependency_unit = getattr(dependency, "unit", None)
            if units_are_compatible(dependency_unit, candidate_yield_unit):
                continue

            recipe = await self.recipe_repo.get_by_id(dependency.recipe_id)
            recipe_name = getattr(recipe, "name", None)
            if not isinstance(recipe_name, str) or not recipe_name:
                recipe_name = f"recipe {dependency.recipe_id}"
            raise ValueError(
                f"Cannot change batch recipe yield unit to '{candidate_yield_unit}' because {recipe_name} references this batch using incompatible unit '{dependency_unit}'."
            )

        batch_dependencies = await self.batch_recipe_ingredient_repo.get_all_by_reference_id_and_type(
            ingredient_type="batch",
            reference_id=batch_recipe_id, for_update=True,
        )
        for dependency in batch_dependencies:
            dependency_unit = getattr(dependency, "unit", None)
            if units_are_compatible(dependency_unit, candidate_yield_unit):
                continue

            parent_batch = await self.batch_recipe_repo.get_by_id(
                dependency.batch_recipe_id
            )
            parent_name = getattr(parent_batch, "name", None)
            if not isinstance(parent_name, str) or not parent_name:
                parent_name = f"batch recipe {dependency.batch_recipe_id}"
            raise ValueError(
                f"Cannot change batch recipe yield unit to '{candidate_yield_unit}' because {parent_name} references this batch using incompatible unit '{dependency_unit}'."
            )

    async def create_batch_recipe(self, name: str, description: Optional[str], yield_quantity: Decimal,
                                  yield_unit: str, estimated_prep_time_minutes: Optional[int],
                                  shelf_life_days: Optional[int], ingredients: List[dict]) -> dict:
        async with self.db.begin_nested():
            await self.graph_repo.lock_tenant()
            validate_quantity(yield_quantity, positive=True)
            await self._validate_batch_recipe_ingredients(ingredients)
            batch = await self.batch_recipe_repo.create({
                "name": name, "description": description, "yield_quantity": yield_quantity,
                "yield_unit": yield_unit, "estimated_prep_time_minutes": estimated_prep_time_minutes,
                "shelf_life_days": shelf_life_days})
            for component in ingredients:
                await self.batch_recipe_ingredient_repo.create({
                    "batch_recipe_id": batch.batch_recipe_id,
                    "reference_id": component.get("reference_id") or component.get("ingredient_id"),
                    "ingredient_type": normalize_batch_component_type(component.get("ingredient_type")),
                    "quantity_used": component["quantity_used"], "unit": component["unit"]})
            return {"batch_recipe_id": batch.batch_recipe_id,
                    "message": f"Batch recipe '{name}' created successfully."}

    async def update_batch_recipe(
        self,
        batch_recipe_id: int,
        name: Optional[str] = None,
        description: Optional[str] = None,
        yield_quantity: Optional[Decimal] = None,
        yield_unit: Optional[str] = None,
        estimated_prep_time_minutes: Optional[int] = None,
        shelf_life_days: Optional[int] = None,
        ingredients: Optional[List[dict]] = None,
    ):

        async with self.db.begin_nested():
            await self.graph_repo.lock_tenant()
            if yield_quantity is not None:
                validate_quantity(yield_quantity, positive=True)
            # 1. Get existing batch recipe
            batch_recipe = await self.batch_recipe_repo.get_by_id(batch_recipe_id, for_update=True)
            if not batch_recipe:
                raise ValueError(f"Batch recipe ID {batch_recipe_id} not found.")
            if getattr(batch_recipe, "is_active", True) is False:
                raise ValueError("Archived batch recipes cannot be updated.")

            candidate_yield_unit = yield_unit or getattr(batch_recipe, "yield_unit", None)
            if yield_unit is not None and yield_unit != getattr(batch_recipe, "yield_unit", None):
                await self._validate_dependent_batch_reference_units(
                    batch_recipe_id,
                    candidate_yield_unit,
                )

            # 2. Update metadata fields if provided
            update_data = {}
            if name is not None:
                update_data["name"] = name
            if description is not None:
                update_data["description"] = description
            if yield_quantity is not None:
                update_data["yield_quantity"] = yield_quantity
            if yield_unit is not None:
                update_data["yield_unit"] = yield_unit
            if estimated_prep_time_minutes is not None:
                update_data["estimated_prep_time_minutes"] = estimated_prep_time_minutes
            if shelf_life_days is not None:
                update_data["shelf_life_days"] = shelf_life_days

            if update_data:
                await self.batch_recipe_repo.update(batch_recipe_id, update_data, for_update=True)

            # 3. Update ingredients if provided
            if ingredients is not None:
                await self._validate_batch_recipe_ingredients(
                    ingredients,
                    current_batch_id=batch_recipe_id,
                )

                # Delete existing ingredients
                await self.batch_recipe_ingredient_repo.delete_all_by_batch_recipe_id(
                    batch_recipe_id=batch_recipe_id
                )

                # Add new ingredients
                for ing in ingredients:
                    reference_id = ing.get("reference_id") or ing.get("ingredient_id")
                    if reference_id is None:
                        raise ValueError("Ingredient must include reference_id or ingredient_id")
                    ingredient_type = normalize_batch_component_type(
                        ing.get("ingredient_type")
                    )

                    await self.batch_recipe_ingredient_repo.create(
                        {
                            "restaurant_id": self.restaurant_id,
                            "batch_recipe_id": batch_recipe_id,
                            "reference_id": reference_id,
                            "ingredient_type": ingredient_type,
                            "quantity_used": Decimal(ing["quantity_used"]),
                            "unit": ing["unit"],
                        }
                    )

    async def delete_batch_recipe(self, batch_recipe_id: int) -> dict:
        async with self.db.begin_nested():
            await self.graph_repo.lock_tenant()
            batch_recipe = await self.batch_recipe_repo.get_by_id(batch_recipe_id, for_update=True)
            if not batch_recipe:
                raise ValueError(f"Batch recipe ID {batch_recipe_id} not found.")

            if getattr(batch_recipe, "is_active", True) is False:
                return {
                    "message": "Batch recipe already archived",
                    "archived": True,
                    "usage": (await self.get_batch_recipe_usage(batch_recipe_id))["usage"],
                }

            usage = await self.get_batch_recipe_usage(batch_recipe_id)

            await self.batch_recipe_repo.update(batch_recipe_id, {"is_active": False}, for_update=True)

            return {
                "message": "Batch recipe archived successfully",
                "archived": True,
                "lifecycle_action": "archive",
                "usage": usage["usage"],
            }

    async def get_batch_recipe_usage(self, batch_recipe_id: int) -> dict:
        batch_recipe = await self.batch_recipe_repo.get_by_id(batch_recipe_id)
        if not batch_recipe:
            raise ValueError(f"Batch recipe ID {batch_recipe_id} not found.")

        recipe_dependencies = await self.recipe_ingredient_repo.get_all_by_reference_id_and_type(
            ingredient_type="batch",
            reference_id=batch_recipe_id,
        )
        batch_dependencies = await self.batch_recipe_ingredient_repo.get_all_by_reference_id_and_type(
            ingredient_type="batch",
            reference_id=batch_recipe_id,
        )
        prep_schedule_dependencies = await self.prep_schedule_repo.get_by_field(
            "batch_recipe_id",
            batch_recipe_id,
        )
        inventory_lot_dependencies = await self.inventory_lot_repo.get_all_by_batch_recipe_id(
            batch_recipe_id
        )

        used_in_recipes = []
        for dependency in recipe_dependencies:
            recipe = await self.recipe_repo.get_by_id(dependency.recipe_id)
            if recipe:
                used_in_recipes.append(
                    {
                        "recipe_id": recipe.recipe_id,
                        "recipe_name": recipe.name,
                        "is_active": getattr(recipe, "is_active", True),
                    }
                )

        used_in_batches = []
        for dependency in batch_dependencies:
            parent_batch = await self.batch_recipe_repo.get_by_id(dependency.batch_recipe_id)
            if parent_batch:
                used_in_batches.append(
                    {
                        "batch_recipe_id": parent_batch.batch_recipe_id,
                        "batch_recipe_name": parent_batch.name,
                        "is_active": getattr(parent_batch, "is_active", True),
                    }
                )

        return {
            "batch_recipe_id": batch_recipe.batch_recipe_id,
            "batch_recipe_name": batch_recipe.name,
            "is_active": getattr(batch_recipe, "is_active", True),
            "usage": {
                "recipes": used_in_recipes,
                "batches": used_in_batches,
                "prep_schedule_count": len(prep_schedule_dependencies),
                "inventory_lot_count": len(inventory_lot_dependencies),
                "recipe_count": len(used_in_recipes),
                "batch_count": len(used_in_batches),
            },
        }

    async def view_batch_recipes(self) -> List[dict]:
        batch_recipes = await self.batch_recipe_repo.get_active()
        result = []

        for batch in batch_recipes:
            batch_id = batch.batch_recipe_id

            # Get ingredients used in this batch recipe
            ingredients = await self.batch_recipe_ingredient_repo.get_all_for_batch(
                batch_id
            )

            ingredient_details = []
            for ing in ingredients:
                ingredient_type = getattr(ing, "ingredient_type", None) or "ingredient"
                reference_id = getattr(ing, "reference_id", None)

                if ingredient_type == "batch":
                    batch_info = await self.batch_recipe_repo.get_by_id(reference_id)
                    ingredient_details.append(
                        {
                            "ingredient_type": "batch",
                            "reference_id": reference_id,
                            "batch_recipe_id": reference_id,
                            "ingredient_id": None,
                            "ingredient_name": batch_info.name if batch_info else "Unknown batch",
                            "quantity_used": float(ing.quantity_used or 0),
                            "unit": ing.unit,
                        }
                    )
                else:
                    ingredient_info = await self.ingredient_repo.get_by_id(reference_id)
                    ingredient_details.append(
                        {
                            "ingredient_type": "ingredient",
                            "reference_id": reference_id,
                            "ingredient_id": reference_id,
                            "ingredient_name": (
                                ingredient_info.name if ingredient_info else "Unknown"
                            ),
                            "quantity_used": float(ing.quantity_used or 0),
                            "unit": ing.unit,
                        }
                    )

            # Find recipes that use this batch recipe
            used_in_recipes = (
                await self.recipe_ingredient_repo.get_all_by_reference_id_and_type(
                    ingredient_type="batch", reference_id=batch_id
                )
            )

            used_in_details = []
            for use in used_in_recipes:
                recipe = await self.recipe_repo.get_by_id(use.recipe_id)
                if recipe:
                    used_in_details.append(
                        {
                            "recipe_id": recipe.recipe_id,
                            "recipe_name": recipe.name,
                            "recipe_description": recipe.description,
                        }
                    )

            result.append(
                {
                    "batch_recipe_id": batch.batch_recipe_id,
                    "name": batch.name,
                    "description": batch.description,
                    "yield_quantity": float(batch.yield_quantity or 0),
                    "yield_unit": batch.yield_unit,
                    "estimated_prep_time_minutes": batch.estimated_prep_time_minutes,
                    "shelf_life_days": batch.shelf_life_days,
                    "is_active": getattr(batch, "is_active", True),
                    "ingredients": ingredient_details,
                    "used_in_recipes": used_in_details,
                }
            )

        return result

    async def get_all_batch_recipes(self):
        return await self.batch_recipe_repo.get_active()
