from decimal import Decimal as D
import pytest
from sqlalchemy import select, func
from app.db.models.ingredients_orm import Ingredient
from app.db.models.ingredient_supplier_orm import IngredientSupplier
from app.db.models.recipes_orm import Recipe
from app.db.models.recipe_ingredients_orm import RecipeIngredient
from app.db.models.batch_recipe_ingredients_orm import BatchRecipeIngredient
from app.db.models.batch_recipes_orm import BatchRecipe
from app.services.catalog.ingredient_service import IngredientService
from app.services.catalog.recipe_service import RecipeService
from app.services.catalog.batch_recipe_service import BatchRecipeService

pytestmark = pytest.mark.asyncio


async def test_ingredient_upsert_delegates_offer_ownership_and_rolls_back(catalog_db):
    db = catalog_db
    service = IngredientService(db, 1, "full", None)
    # Same-tenant offer 202 belongs to Garlic, not Tomato. Foreign offer 203 is also rejected.
    for offer_id in [202, 203, 999]:
        with pytest.raises(ValueError, match="does not belong"):
            await service.upsert_ingredient_with_suppliers({"ingredient_id": 101, "name": "Bad", "unit": "kg",
                "suppliers": [{"ingredient_supplier_id": offer_id, "supplier_id": 301, "cost_per_unit": 1, "lead_time_days": 1}]})
        assert await db.scalar(select(Ingredient.name).where(Ingredient.ingredient_id == 101)) == "Tomato"
    created = await service.upsert_ingredient_with_suppliers({"name": "Pepper", "unit": "kg", "suppliers": [
        {"supplier_id": 301, "cost_per_unit": 4, "lead_time_days": 2, "unit": "g", "pack_size": 4, "quantity_per_pack_item": 250}]})
    ingredient_id = created["ingredient_id"]
    offer = created["ingredient"]["suppliers"][0]
    assert offer["unit"] == "g" and offer["pack_size"] == 4
    updated = await service.upsert_ingredient_with_suppliers({"ingredient_id": ingredient_id, "name": "Peppercorn", "unit": "kg",
        "suppliers": [{"ingredient_supplier_id": offer["ingredient_supplier_id"], "supplier_id": 301,
                       "cost_per_unit": 5, "lead_time_days": 2}]})
    assert updated["ingredient"]["suppliers"][0]["cost_per_unit"] == D("5")
    await service.upsert_ingredient_with_suppliers({"ingredient_id": ingredient_id, "name": "Peppercorn", "unit": "kg", "suppliers": []})
    assert await db.scalar(select(IngredientSupplier.is_active).where(
        IngredientSupplier.ingredient_supplier_id == offer["ingredient_supplier_id"])) is False
    await service.delete_ingredient(101)
    assert await db.scalar(select(IngredientSupplier.is_active).where(IngredientSupplier.ingredient_supplier_id == 201)) is False
    assert {row.ingredient_id for row in await service.get_all_ingredients()} == {102, ingredient_id}
    assert {row["ingredient_id"] for row in await service.get_ingredients()} == {102, ingredient_id}
    assert {row["ingredient_id"] for row in await service.get_ingredients_with_suppliers()} == {102, ingredient_id}
    await db.rollback()
    assert await db.scalar(select(Ingredient.name).where(Ingredient.ingredient_id == 101)) == "Tomato"
    assert await db.scalar(select(func.count()).select_from(Ingredient)) == 3


@pytest.mark.parametrize("data", [
    {"ingredient_id": 103}, {"ingredient_id": 999}, {"restaurant_id": 2},
    {"suppliers": [{"supplier_id": 302, "cost_per_unit": 1, "lead_time_days": 1}]},
    {"suppliers": [{"supplier_id": 301, "cost_per_unit": 1, "lead_time_days": 1, "ingredient_id": 102}]},
])
async def test_ingredient_foreign_references_do_not_create_or_update(catalog_db, data):
    db = catalog_db
    with pytest.raises(ValueError):
        await IngredientService(db, 1, "full", None).upsert_ingredient_with_suppliers({"name": "Bad", "unit": "kg", **data})
    assert await db.scalar(select(func.count()).select_from(Ingredient)) == 3
    assert await db.scalar(select(func.count()).select_from(IngredientSupplier)) == 3


async def test_recipe_replacement_archiving_and_foreign_id_failure(catalog_db):
    db = catalog_db
    service = RecipeService(db, 1, "full", None)
    data = {"name": "Salsa", "description": "Fresh", "ingredients": [
        {"reference_id": 101, "type": "ingredient", "quantity": D("0.2"), "unit": "kg"}]}
    recipe = await service.update_recipe_with_ingredients(data)
    recipe_id = recipe["recipe_id"]
    assert len(recipe["ingredients"]) == 1
    await service.update_recipe_with_ingredients({**data, "recipe_id": recipe_id, "ingredients": []})
    assert await db.scalar(select(func.count()).select_from(RecipeIngredient)) == 0
    assert len(await service.get_all_recipes()) == 1
    assert (await service.get_all_recipes_with_ingredients())[0]["ingredients"] == []
    assert (await service.get_recipe_usage(recipe_id))["usage"]["nested_recipe_count"] == 0
    db.add(Recipe(recipe_id=90, restaurant_id=2, name="Other"))
    await db.commit()
    for missing_id in [90, 999]:
        with pytest.raises(ValueError, match="not found"):
            await service.update_recipe_with_ingredients({**data, "recipe_id": missing_id})
    archived = await service.delete_recipe(recipe_id)
    assert archived["archived"]
    assert (await service.delete_recipe(recipe_id))["message"] == "Recipe already archived"
    assert await service.get_all_recipes() == []
    assert await db.scalar(select(Recipe.name).where(Recipe.recipe_id == 90)) == "Other"


async def test_batch_definition_replacement_and_history_preserving_archive(catalog_db):
    db = catalog_db
    service = BatchRecipeService(db, 1, "full", None)
    result = await service.create_batch_recipe(name="Salsa", description="Fresh", yield_quantity=D("2"),
        yield_unit="kg", estimated_prep_time_minutes=15, shelf_life_days=2, ingredients=[
            {"reference_id": 101, "ingredient_type": "ingredient", "quantity_used": D("1"), "unit": "kg"}])
    batch_id = result["batch_recipe_id"]
    assert len(await service.get_all_batch_recipes()) == 1
    assert (await service.view_batch_recipes())[0]["batch_recipe_id"] == batch_id
    await service.update_batch_recipe(batch_id, name="New Salsa", yield_quantity=D("3"), ingredients=[])
    assert await db.scalar(select(func.count()).select_from(BatchRecipeIngredient)) == 0
    assert await db.scalar(select(BatchRecipe.yield_quantity)) == D("3")
    usage = await service.get_batch_recipe_usage(batch_id)
    assert usage["usage"]["recipe_count"] == 0
    assert (await service.delete_batch_recipe(batch_id))["archived"]
    assert (await service.delete_batch_recipe(batch_id))["message"] == "Batch recipe already archived"
    assert await service.view_batch_recipes() == []
    assert await db.scalar(select(func.count()).select_from(BatchRecipe)) == 1


@pytest.mark.parametrize("quantity", [D("-1"), D("NaN"), D("Infinity")])
async def test_invalid_component_quantities_are_atomic(catalog_db, quantity):
    db = catalog_db
    with pytest.raises(ValueError, match="Quantity"):
        await RecipeService(db, 1, "full", None).update_recipe_with_ingredients({"name": "Bad", "description": None,
            "ingredients": [{"reference_id": 101, "quantity": quantity, "unit": "kg"}]})
    assert await db.scalar(select(func.count()).select_from(Recipe)) == 0
