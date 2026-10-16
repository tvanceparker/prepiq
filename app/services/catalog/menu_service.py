"""Canonical menu writes and reads for the menu and dashboard adapters."""
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from app.repositories.catalog.ingredients_repo import IngredientRepository
from app.repositories.catalog.batch_recipes_repo import BatchRecipeRepository
from app.repositories.catalog.recipes_repo import RecipeRepository
from app.repositories.catalog.recipe_ingredients_repo import RecipeIngredientRepository
from app.repositories.catalog.menu_items_repo import MenuItemRepository
from app.repositories.catalog.menu_item_recipes_repo import MenuItemRecipeRepository
from app.core.logging import logger

from app.repositories.catalog.catalog_graph_repo import CatalogGraphRepository
from app.repositories.platform.activity_logs_repo import ActivityLogRepository
from app.services.catalog.graph_validation import active_reference_unit
from app.utils.activity_logging import record_activity
from app.utils.logger_helpers import log_method


class MenuService:
    def __init__(self, db: AsyncSession, restaurant_id: int, subscription_tier: str, employee_id: Optional[int]):
        self.graph_repo = CatalogGraphRepository(db, restaurant_id)
        self.activity_log_repo = ActivityLogRepository(db, restaurant_id, employee_id)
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

    async def get_all_categories(self) -> list[str]:
        """Get all unique categories from menu items for this restaurant."""
        menu_items = await self.menu_repo.get_all()
        categories = set()
        for item in menu_items:
            if item.category:
                categories.add(item.category)
        return sorted(list(categories))

    async def get_all_menu_items(self):
        try:
            menu_items = await self.menu_repo.get_all()
            menu_item_data = []

            for item in menu_items:
                menu_item_dict = {
                    "menu_item_id": item.menu_item_id,
                    "menu_item_name": item.name,
                    "price": item.price,
                    "category": item.category,
                    "is_active": item.is_active,
                    "recipes": [],
                }

                menu_item_recipes = await self.menu_recipe_repo.get_by_menu_item(
                    item.menu_item_id
                )

                for menu_recipe in menu_item_recipes:
                    recipe = await self.recipe_repo.get_by_id(menu_recipe.recipe_id)
                    recipe_data = {
                        "recipe_id": recipe.recipe_id,
                        "recipe_name": recipe.name,
                        "ingredients": [],
                    }

                    recipe_ingredients = (
                        await self.recipe_ingredient_repo.get_by_recipe_id(
                            recipe.recipe_id
                        )
                    )

                    for ingredient in recipe_ingredients:
                        if ingredient.ingredient_type == "ingredient":
                            ingredient_data = await self.ingredient_repo.get_by_id(
                                ingredient.reference_id
                            )
                            ingredient_name = ingredient_data.name
                            ingredient_id = ingredient_data.ingredient_id
                        elif ingredient.ingredient_type == "batch":
                            batch_data = await self.batch_recipe_repo.get_by_id(
                                ingredient.reference_id
                            )
                            ingredient_name = batch_data.name
                            ingredient_id = batch_data.batch_recipe_id
                        elif ingredient.ingredient_type == "recipe":
                            recipe_data_ref = await self.recipe_repo.get_by_id(
                                ingredient.reference_id
                            )
                            ingredient_name = recipe_data_ref.name if recipe_data_ref else "Unknown Recipe"
                            ingredient_id = ingredient.reference_id
                        else:
                            ingredient_name = "Unknown"
                            ingredient_id = ingredient.reference_id

                        ingredient_dict = {
                            "ingredient_id": ingredient_id,
                            "ingredient_name": ingredient_name,
                            "quantity": ingredient.quantity_used,
                            "unit": ingredient.unit,
                        }
                        recipe_data["ingredients"].append(ingredient_dict)

                    menu_item_dict["recipes"].append(recipe_data)
                menu_item_data.append(menu_item_dict)
            return menu_item_data

        except Exception as e:
            logger.exception("Failed to read menu items")
            return {"error": f"An error occurred: {e}"}

    def _menu_payload(self, data):
        data = data.model_dump(exclude_unset=True) if hasattr(data, "model_dump") else dict(data)
        if data.get("restaurant_id", self.restaurant_id) != self.restaurant_id:
            raise ValueError("Menu item does not belong to this restaurant.")
        data.pop("restaurant_id", None)
        unknown = data.keys() - {"name", "price", "category", "is_active", "recipes"}
        if unknown:
            raise ValueError(f"Unsupported menu fields: {', '.join(sorted(unknown))}")
        return data

    async def _validate_recipes(self, recipe_ids):
        for recipe_id in sorted(set(recipe_ids)):
            await active_reference_unit("recipe", recipe_id, ingredients=self.ingredient_repo,
                                        batches=self.batch_recipe_repo, recipes=self.recipe_repo)

    @log_method("Create Menu Item")
    async def create_menu_item(self, data, *, activity_action="create_menu_item"):
        data = self._menu_payload(data)
        recipe_ids = data.pop("recipes", None) or []
        async with self.db.begin_nested():
            await self.graph_repo.lock_tenant()
            await self._validate_recipes(recipe_ids)
            item = await self.menu_repo.create(data)
            for recipe_id in sorted(set(recipe_ids)):
                await self.menu_recipe_repo.create({"menu_item_id": item.menu_item_id,
                    "recipe_id": recipe_id, "restaurant_id": self.restaurant_id})
            await record_activity(self.activity_log_repo, activity_action, data)
            return item

    @log_method("Update Menu Item")
    async def update_menu_item(self, menu_item_id: int, data: dict):
        data = self._menu_payload(data)
        recipe_ids = data.pop("recipes", None)
        async with self.db.begin_nested():
            await self.graph_repo.lock_tenant()
            item = await self.menu_repo.get_by_id(menu_item_id, for_update=True)
            if not item:
                return None
            # Omitted/None means preserve links; an explicit [] means clear them.
            if recipe_ids is not None:
                await self._validate_recipes(recipe_ids)
                current = {link.recipe_id for link in await self.menu_recipe_repo.get_by_menu_item(menu_item_id, for_update=True)}
                wanted = set(recipe_ids)
                for recipe_id in sorted(current - wanted):
                    await self.menu_recipe_repo.delete(menu_item_id, recipe_id)
                for recipe_id in sorted(wanted - current):
                    await self.menu_recipe_repo.create({"menu_item_id": menu_item_id,
                        "recipe_id": recipe_id, "restaurant_id": self.restaurant_id})
            item = await self.menu_repo.update(menu_item_id, data, for_update=True)
            await record_activity(self.activity_log_repo, "update_menu_item", {"menu_item_id": menu_item_id, **data})
            return item

    @log_method("Deactivate Menu Item")
    async def deactivate_menu_item(self, menu_item_id: int):
        async with self.db.begin_nested():
            await self.graph_repo.lock_tenant()
            item = await self.menu_repo.get_by_id(menu_item_id, for_update=True)
            if not item:
                return None
            item = await self.menu_repo.update(menu_item_id, {"is_active": False}, for_update=True)
            await record_activity(self.activity_log_repo, "deactivate_menu_item", item)
            return item

    @log_method("List Menu Items")
    async def list_menu_items(self):
        return await self.menu_repo.get_all()
