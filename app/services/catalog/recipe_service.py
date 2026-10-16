"""Recipe definitions and history-preserving lifecycle operations."""
from typing import Dict, List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from app.repositories.catalog.ingredients_repo import IngredientRepository
from app.repositories.catalog.batch_recipes_repo import BatchRecipeRepository
from app.repositories.catalog.recipes_repo import RecipeRepository
from app.repositories.catalog.recipe_ingredients_repo import RecipeIngredientRepository
from app.repositories.catalog.menu_items_repo import MenuItemRepository
from app.repositories.catalog.menu_item_recipes_repo import MenuItemRecipeRepository
from app.repositories.catalog.catalog_graph_repo import CatalogGraphRepository
from app.services.catalog.graph_validation import active_reference_unit, reference_creates_cycle, validate_quantity, normalize_component_type, units_are_compatible


class RecipeService:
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
        self.menu_repo = MenuItemRepository(db, restaurant_id)
        self.menu_recipe_repo = MenuItemRecipeRepository(db, restaurant_id)

    async def _get_component_reference_unit(self, reference_id, ingredient_type):
        return await active_reference_unit(ingredient_type, reference_id, ingredients=self.ingredient_repo,
                                           batches=self.batch_recipe_repo, recipes=self.recipe_repo)

    async def _recipe_reference_creates_cycle(self, current_recipe_id, referenced_recipe_id, visited=None):
        return await reference_creates_cycle(current_recipe_id, referenced_recipe_id,
                    self.recipe_ingredient_repo.get_by_recipe_id, "recipe", visited)

    async def _validate_recipe_ingredients(
        self,
        ingredients_data: List[dict],
        current_recipe_id: Optional[int] = None,
    ) -> None:
        for ingredient_data in ingredients_data:
            validate_quantity(ingredient_data.get("quantity", ingredient_data.get("quantity_used")))
            reference_id = ingredient_data.get("reference_id") or ingredient_data.get("ingredient_id")
            if reference_id is None:
                raise ValueError("Ingredient must include reference_id or ingredient_id")

            ingredient_type = normalize_component_type(
                ingredient_data.get("type") or ingredient_data.get("ingredient_type")
            )

            if ingredient_type == "recipe" and current_recipe_id is not None:
                if await self._recipe_reference_creates_cycle(current_recipe_id, int(reference_id)):
                    raise ValueError(
                        f"Recipe reference {reference_id} would create a cycle."
                    )

            reference_unit = await self._get_component_reference_unit(reference_id, ingredient_type)
            requested_unit = ingredient_data.get("unit")

            if not units_are_compatible(requested_unit, reference_unit):
                raise ValueError(
                    f"Unit '{requested_unit}' is incompatible with {ingredient_type} unit '{reference_unit}' for reference {reference_id}."
                )

    async def get_all_recipes(self):
        return await self.recipe_repo.get_active()

    async def get_all_recipes_with_ingredients(self) -> List[Dict]:
        recipes = await self.recipe_repo.get_active()
        results = []

        for recipe in recipes:
            ingredients = await self.recipe_ingredient_repo.get_by_recipe_id(
                recipe_id=recipe.recipe_id
            )

            ingredient_details = []
            for ri in ingredients:
                if ri.ingredient_type == "ingredient":
                    ingredient = await self.ingredient_repo.get_by_id(ri.reference_id)
                    name = ingredient.name if ingredient else "Unknown Ingredient"
                elif ri.ingredient_type == "batch":
                    batch = await self.batch_recipe_repo.get_by_id(ri.reference_id)
                    name = batch.name if batch else "Unknown Batch"
                else:
                    nested_recipe = await self.recipe_repo.get_by_id(ri.reference_id)
                    name = nested_recipe.name if nested_recipe else "Unknown Recipe"

                ingredient_details.append(
                    {
                        "name": name,
                        "quantity": ri.quantity_used,
                        "unit": ri.unit,
                        "type": ri.ingredient_type,
                        "reference_id": ri.reference_id,
                    }
                )

            results.append(
                {
                    "recipe_id": recipe.recipe_id,
                    "name": recipe.name,
                    "description": recipe.description,
                    "is_active": getattr(recipe, "is_active", True),
                    "ingredients": ingredient_details,
                    "restaurant_id": self.restaurant_id,
                }
            )
        return results

    async def get_recipe_usage(self, recipe_id: int) -> Dict:
        recipe = await self.recipe_repo.get_by_id(recipe_id)
        if not recipe:
            raise ValueError("Recipe not found")

        menu_item_links = await self.menu_recipe_repo.get_by_recipe(recipe_id)
        nested_recipe_links = await self.recipe_ingredient_repo.get_all_by_reference_id_and_type(
            "recipe", recipe_id
        )

        menu_items = []
        for link in menu_item_links:
            menu_item = await self.menu_repo.get_by_id(link.menu_item_id)
            if menu_item:
                menu_items.append(
                    {
                        "menu_item_id": menu_item.menu_item_id,
                        "menu_item_name": menu_item.name,
                        "is_active": getattr(menu_item, "is_active", True),
                    }
                )

        nested_in_recipes = []
        for link in nested_recipe_links:
            parent_recipe = await self.recipe_repo.get_by_id(link.recipe_id)
            if parent_recipe:
                nested_in_recipes.append(
                    {
                        "recipe_id": parent_recipe.recipe_id,
                        "recipe_name": parent_recipe.name,
                        "is_active": getattr(parent_recipe, "is_active", True),
                    }
                )

        return {
            "recipe_id": recipe.recipe_id,
            "recipe_name": recipe.name,
            "is_active": getattr(recipe, "is_active", True),
            "usage": {
                "menu_items": menu_items,
                "nested_in_recipes": nested_in_recipes,
                "menu_item_count": len(menu_items),
                "nested_recipe_count": len(nested_in_recipes),
            },
        }

    async def update_recipe_with_ingredients(self, recipe_dict: dict):
        recipe_id = recipe_dict.get("recipe_id")
        components = recipe_dict["ingredients"]
        async with self.db.begin_nested():
            await self.graph_repo.lock_tenant()
            await self._validate_recipe_ingredients(components, current_recipe_id=recipe_id)
            fields = {"name": recipe_dict["name"], "description": recipe_dict["description"]}
            if recipe_id is not None:
                existing = await self.recipe_repo.get_by_id(recipe_id, for_update=True)
                if not existing:
                    raise ValueError("Recipe not found")
                if existing.is_active is False:
                    raise ValueError("Archived recipes cannot be updated.")
                updated = await self.recipe_repo.update(recipe_id, fields, for_update=True)
                await self.recipe_ingredient_repo.delete_by_recipe_id(recipe_id)
            else:
                updated = await self.recipe_repo.create(fields)
                recipe_id = updated.recipe_id
            for component in components:
                await self.recipe_ingredient_repo.create({
                    "recipe_id": recipe_id,
                    "quantity_used": component.get("quantity", component.get("quantity_used")),
                    "unit": component["unit"],
                    "ingredient_type": normalize_component_type(component.get("type") or component.get("ingredient_type")),
                    "reference_id": component.get("reference_id") or component.get("ingredient_id"),
                })
            ingredients = await self.recipe_ingredient_repo.get_by_recipe_id(recipe_id)
            return {**{c.name: getattr(updated, c.name) for c in updated.__table__.columns},
                    "ingredients": ingredients}

    async def delete_recipe(self, recipe_id: int):
        async with self.db.begin_nested():
            await self.graph_repo.lock_tenant()
            recipe = await self.recipe_repo.get_by_id(recipe_id, for_update=True)
            if not recipe:
                raise ValueError("Recipe not found")

            if getattr(recipe, "is_active", True) is False:
                return {
                    "message": "Recipe already archived",
                    "archived": True,
                    "usage": (await self.get_recipe_usage(recipe_id))["usage"],
                }

            usage = await self.get_recipe_usage(recipe_id)

            await self.recipe_repo.update(recipe_id, {"is_active": False}, for_update=True)

            return {
                "message": "Recipe archived successfully",
                "archived": True,
                "lifecycle_action": "archive",
                "usage": usage["usage"],
            }
