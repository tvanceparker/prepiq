"""Ingredient definitions; supplier offer writes delegate to purchasing."""
from typing import List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from app.repositories.catalog.ingredients_repo import IngredientRepository
from app.schemas.catalog.menu_dto import IngredientUpdate
from app.services.replenishment.settings_service import ReplenishmentSettingsService, INGREDIENT_POLICY_FIELDS
from app.services.purchasing.supplier_service import SupplierService


class IngredientService:
    def __init__(self, db: AsyncSession, restaurant_id: int, subscription_tier: str, employee_id: Optional[int]):
        self.db = db
        self.restaurant_id = restaurant_id
        self.subscription_tier = subscription_tier
        self.employee_id = employee_id
        self.ingredient_repo = IngredientRepository(db, restaurant_id)
        self.policies = ReplenishmentSettingsService(db, restaurant_id)
        self.suppliers = SupplierService(db, restaurant_id, subscription_tier, employee_id)

    async def get_all_ingredients(self):
        return await self.ingredient_repo.get_all()

    async def upsert_ingredient_with_suppliers(self, data: dict):
        if data.get("restaurant_id", self.restaurant_id) != self.restaurant_id:
            raise ValueError("Ingredient does not belong to this restaurant.")
        fields = IngredientUpdate(restaurant_id=self.restaurant_id, name=data["name"], unit=data["unit"],
                    category=data.get("category")).model_dump(
                        exclude={"ingredient_id", "restaurant_id"}, exclude_unset=True)
        async with self.db.begin_nested():
            ingredient_id = data.get("ingredient_id")
            if ingredient_id is not None:
                ingredient = await self.ingredient_repo.get_by_id(ingredient_id, for_update=True)
                if not ingredient or not ingredient.is_active:
                    raise ValueError("Active ingredient not found")
                ingredient = await self.ingredient_repo.update(ingredient_id, fields, for_update=True)
            else:
                ingredient = await self.ingredient_repo.create(fields)
                ingredient_id = ingredient.ingredient_id
            policy = {key: value for key, value in data.items() if key in INGREDIENT_POLICY_FIELDS}
            if policy:
                ingredient = await self.policies.update_ingredient_policy(ingredient_id, policy)
            await self.suppliers.replace_ingredient_suppliers(ingredient_id, data.get("suppliers", []))
            offers = await self.suppliers.get_catalog_offers([ingredient_id])
            return {"status": "success", "ingredient_id": ingredient_id,
                    "ingredient": {**self._catalog_ingredient(ingredient, offers.get(ingredient_id, [])),
                                   "is_active": ingredient.is_active}}

    async def get_ingredients_with_suppliers(self):
        ingredients = await self.ingredient_repo.get_all()
        offers = await self.suppliers.get_catalog_offers([row.ingredient_id for row in ingredients])
        return [self._catalog_ingredient(row, offers.get(row.ingredient_id, [])) for row in ingredients]

    async def delete_ingredient(self, ingredient_id: int):
        async with self.db.begin_nested():
            ingredient = await self.ingredient_repo.get_by_id(ingredient_id, for_update=True)
            if not ingredient or not getattr(ingredient, "is_active", True):
                raise ValueError("Ingredient not found")

            await self.ingredient_repo.update(ingredient_id, {"is_active": False}, for_update=True)
            await self.suppliers.deactivate_ingredient_suppliers(
                ingredient_id
            )

        return {"message": "Ingredient deleted"}

    async def get_ingredients(self) -> List[dict]:
        """Retrieve all ingredients available for batch recipes."""
        ingredients = await self.ingredient_repo.get_all()

        return [
            {
                "ingredient_id": ing.ingredient_id,
                "name": ing.name,
                "unit": ing.unit,
                "category": ing.category,
            }
            for ing in ingredients
        ]

    @staticmethod
    def _catalog_ingredient(ingredient, offers):
        fields = ("ingredient_id", "name", "unit", "category", "policy_type", "policy_assignment_mode",
                  "target_service_level", "service_level_z", "policy_override_reason")
        return {**{field: getattr(ingredient, field, None) for field in fields}, "suppliers": offers}
