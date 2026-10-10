import ast
import json
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select

from app.api.dependencies import get_current_user
from app.db.session import get_db
from app.api.v1 import menu_routes, prep_routes, dashboard_routes
from app.db.models.menu_item_recipes_orm import MenuItemRecipe
from app.db.models.batch_recipe_ingredients_orm import BatchRecipeIngredient
from app.db.models.recipes_orm import Recipe
from app.db.models.batch_recipes_orm import BatchRecipe


def test_existing_route_contracts_are_preserved():
    baseline = json.loads(Path(__file__).with_name("route_contracts.json").read_text())
    for domain, expected in baseline.items():
        source = Path(f"app/api/v1/{domain}_routes.py").read_text()
        actual = []
        for node in ast.parse(source).body:
            if not isinstance(node, ast.AsyncFunctionDef):
                continue
            for decorator in node.decorator_list:
                if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and isinstance(decorator.func.value, ast.Name) and decorator.func.value.id == "router":
                    actual.append({"method": decorator.func.attr.upper(), "path": decorator.args[0].value,
                        "response_model": next((ast.unparse(k.value) for k in decorator.keywords if k.arg == "response_model"), None),
                        "status_code": next((ast.unparse(k.value) for k in decorator.keywords if k.arg == "status_code"), None)})
        assert actual == expected


@pytest.mark.asyncio
async def test_menu_dashboard_and_batch_routes_use_new_owners(catalog_db):
    db = catalog_db
    db.add(Recipe(recipe_id=1, restaurant_id=1, name="Sauce"))
    db.add(BatchRecipe(batch_recipe_id=1, restaurant_id=1, name="Base", yield_quantity=2, yield_unit="kg"))
    db.add(BatchRecipeIngredient(restaurant_id=1, batch_recipe_id=1, reference_id=101,
                               ingredient_type="ingredient", quantity_used=1, unit="kg"))
    await db.commit()
    app = FastAPI()
    for router in [menu_routes.router, prep_routes.router, dashboard_routes.router]:
        app.include_router(router, prefix="/api/v1")

    async def database():
        yield db

    app.dependency_overrides[get_db] = database
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        username="chef", restaurant_id=1, subscription_tier="full", employee_id=None, role_id=None)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        created = await client.post("/api/v1/menu/create", json={"name": "Burger", "price": 10, "recipes": [1]})
        assert created.status_code == 200, created.text
        item_id = created.json()["menu_item_id"]
        # Dashboard writes the same item and preserves links.
        updated = await client.put(f"/api/v1/dashboard/update/{item_id}", json={"name": "New Burger", "category": "Lunch", "price": 11, "is_active": True})
        assert updated.status_code == 200, updated.text
        assert updated.json()["name"] == "New Burger"
        assert await db.scalar(select(MenuItemRecipe.recipe_id)) == 1
        updated = await client.patch(f"/api/v1/menu/menu_items/{item_id}", json={"price": 12})
        assert updated.status_code == 200, updated.text
        assert await db.scalar(select(MenuItemRecipe.recipe_id)) == 1
        assert (await client.get("/api/v1/dashboard/list_menu_items")).json()[0]["menu_item_id"] == item_id
        # Empty components must clear the definition, not silently preserve it.
        changed = await client.patch("/api/v1/prep/batch_recipes/1", json={"ingredients": []})
        assert changed.status_code == 200, changed.text
        assert await db.scalar(select(BatchRecipeIngredient.batch_recipe_id)) is None
        response = await client.get("/api/v1/prep/recommendations")
        assert response.status_code == 200 and response.json()["status"] == "missing"
        deleted = await client.delete(f"/api/v1/dashboard/delete/{item_id}")
        assert deleted.status_code == 200 and deleted.json() == {"detail": "Menu item deactivated"}
