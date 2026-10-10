from decimal import Decimal
from io import BytesIO
from unittest.mock import AsyncMock

import openpyxl
import pytest
from fastapi import UploadFile
from sqlalchemy import select, func

from app.db.models.activity_logs_orm import ActivityLog
from app.db.models.menu_items_orm import MenuItem
from app.db.models.menu_item_recipes_orm import MenuItemRecipe
from app.db.models.recipes_orm import Recipe
from app.services.catalog.menu_service import MenuService
from app.services.catalog.menu_import_service import MenuImportService

pytestmark = pytest.mark.asyncio


def menu(db):
    return MenuService(db, 1, "full", None)


async def test_menu_create_update_deactivate_preserves_recipe_links_and_rolls_back(catalog_db):
    db = catalog_db
    db.add_all([Recipe(recipe_id=1, restaurant_id=1, name="Sauce"),
                Recipe(recipe_id=2, restaurant_id=2, name="Foreign"),
                Recipe(recipe_id=3, restaurant_id=1, name="Archived", is_active=False)])
    await db.commit()
    service = menu(db)
    item = await service.create_menu_item({"name": "Burger", "price": 10, "category": "Lunch", "recipes": [1, 1]})
    item_id = item.menu_item_id
    assert await db.scalar(select(func.count()).select_from(MenuItemRecipe)) == 1
    # A scalar-only update and explicit None preserve links; [] clears them.
    await service.update_menu_item(item_id, {"name": "New Burger"})
    await service.update_menu_item(item_id, {"price": 11, "recipes": None})
    assert await db.scalar(select(MenuItemRecipe.recipe_id)) == 1
    for recipe_id in [2, 3, 99]:
        with pytest.raises(ValueError):
            await service.update_menu_item(item_id, {"name": "Bad", "recipes": [recipe_id]})
        assert await db.scalar(select(MenuItem.name)) == "New Burger"
        assert await db.scalar(select(MenuItemRecipe.recipe_id)) == 1
    await service.deactivate_menu_item(item_id)
    assert await db.scalar(select(MenuItem.is_active)) is False
    assert await db.scalar(select(MenuItemRecipe.recipe_id)) == 1
    assert [row.menu_item_id for row in await service.list_menu_items()] == [item_id]
    assert await service.get_all_categories() == ["Lunch"]
    detailed = await service.get_all_menu_items()
    assert detailed[0]["recipes"][0]["recipe_id"] == 1
    await service.update_menu_item(item_id, {"recipes": []})
    assert await db.scalar(select(func.count()).select_from(MenuItemRecipe)) == 0
    assert await db.scalar(select(func.count()).select_from(ActivityLog)) == 5
    # Services never commit the outer request transaction.
    await db.rollback()
    assert await db.scalar(select(func.count()).select_from(MenuItem)) == 0


async def test_menu_writes_reject_foreign_identity_and_invalid_links(catalog_db):
    db = catalog_db
    db.add(MenuItem(menu_item_id=90, restaurant_id=2, name="Other", price=2))
    await db.commit()
    service = menu(db)
    assert await service.update_menu_item(90, {"name": "Stolen"}) is None
    assert await service.deactivate_menu_item(90) is None
    for data in [{"restaurant_id": 2}, {"menu_item_id": 90}, {"recipes": [999]}]:
        with pytest.raises(ValueError):
            await service.create_menu_item({"name": "Invalid", "price": 1, **data})
    assert await service.list_menu_items() == []
    assert await db.scalar(select(MenuItem.name)) == "Other"


@pytest.mark.parametrize("extension", ["csv", "xlsx"])
async def test_menu_import_skips_bad_rows_and_keeps_transaction_usable(catalog_db, extension):
    db = catalog_db
    if extension == "csv":
        content = b" Name , Category , Price , Is_Active\nBurger,Lunch,9.99,true\nBad,Lunch,nope,true\nSalad,Healthy,6.5,false\n"
    else:
        workbook = openpyxl.Workbook()
        workbook.active.append([" Name ", "Category", "Price", "Is_Active"])
        for row in [["Burger", "Lunch", 9.99, True], ["Bad", "Lunch", "nope", True], ["Salad", "Healthy", 6.5, False]]:
            workbook.active.append(row)
        buffer = BytesIO()
        workbook.save(buffer)
        workbook.close()
        content = buffer.getvalue()
    rows = await MenuImportService(db, 1, "full", None).upload_menu_items_csv(
        UploadFile(filename=f"menu.{extension}", file=BytesIO(content)))
    assert [row.name for row in rows] == ["Burger", "Salad"]
    assert rows[0].price == Decimal("9.99") and rows[1].is_active is False
    await db.commit()
    assert await db.scalar(select(func.count()).select_from(MenuItem)) == 2


async def test_import_recovers_after_database_constraint_failure(catalog_db):
    db = catalog_db
    service = MenuImportService(db, 1, "full", None)
    contents = b"name,price\n,1\nGood,2\n"
    original = service.menu.menu_repo.create

    async def create(data):
        # Simulate a genuine database failure, not just a parser exception.
        if not data["name"]:
            data["name"] = None
        return await original(data)

    service.menu.menu_repo.create = create
    result = await service.upload_menu_items_csv(UploadFile(filename="menu.csv", file=BytesIO(contents)))
    assert [row.name for row in result] == ["Good"]
    await db.commit()
    assert await db.scalar(select(func.count()).select_from(MenuItem)) == 1


async def test_import_rejects_format_and_audit_failure_does_not_abort_menu(catalog_db):
    db = catalog_db
    with pytest.raises(ValueError, match="Unsupported file format"):
        await MenuImportService(db, 1, "full", None).upload_menu_items_csv(
            UploadFile(filename="menu.txt", file=BytesIO(b"")))
    service = menu(db)
    service.activity_log_repo.create = AsyncMock(side_effect=RuntimeError("audit unavailable"))
    created = await service.create_menu_item({"name": "Soup", "price": 1})
    await db.commit()
    assert await db.scalar(select(MenuItem.name)) == created.name == "Soup"
