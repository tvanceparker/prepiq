from app.services.catalog.menu_service import MenuService
from app.services.catalog.recipe_service import RecipeService
from app.services.catalog.ingredient_service import IngredientService
from app.services.catalog.batch_recipe_service import BatchRecipeService
from app.api.dependencies import get_recipe_service, get_ingredient_service, get_batch_recipe_service
# app/api/v1/menu_routes.py

from fastapi import APIRouter, Depends, HTTPException, Path, Body
from app.api.dependencies import get_menu_service
from app.schemas.catalog.menu_dto import MenuItemUpdateRequest, RecipeArchiveResponseDTO, RecipeUpsertRequest

router = APIRouter(prefix="/menu", tags=["Menu"])


def _status_for_value_error(detail: str) -> int:
    return 404 if "not found" in detail.lower() else 400


@router.get("/get_menu_items")
async def get_menu_items(menu_service: MenuService = Depends(get_menu_service)):
    return await menu_service.get_all_menu_items()


@router.get("/categories")
async def get_categories(menu_service: MenuService = Depends(get_menu_service)):
    """Get all unique categories for menu items."""
    return await menu_service.get_all_categories()


@router.get("/batch_recipes/get_all_batch_recipes")
async def get_all_batch_recipes(batch_recipe_service: BatchRecipeService = Depends(get_batch_recipe_service)):
    return await batch_recipe_service.get_all_batch_recipes()


@router.get("/ingredients/get_all_ingredients")
async def get_ingredients(ingredient_service: IngredientService = Depends(get_ingredient_service)):
    return await ingredient_service.get_all_ingredients()


@router.get("/recipes/get_recipes")
async def get_recipes(recipe_service: RecipeService = Depends(get_recipe_service)):
    return await recipe_service.get_all_recipes()


@router.get("/ingredients/with-suppliers")
async def get_ingredients_with_suppliers(
    ingredient_service: IngredientService = Depends(get_ingredient_service),
):
    return await ingredient_service.get_ingredients_with_suppliers()


@router.post("/ingredients/upsert")
async def upsert_ingredient(
    ingredient_data: dict, ingredient_service: IngredientService = Depends(get_ingredient_service)
):
    try:
        return await ingredient_service.upsert_ingredient_with_suppliers(ingredient_data)
    except ValueError as error:
        raise HTTPException(status_code=_status_for_value_error(str(error)), detail=str(error))


@router.delete("/ingredients/{ingredient_id}")
async def delete_ingredient(
    ingredient_id: int, ingredient_service: IngredientService = Depends(get_ingredient_service)
):
    try:
        return await ingredient_service.delete_ingredient(ingredient_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Something went wrong: {e}")


@router.post("/create")
async def create_menu_item(
    menu_dict: dict, menu_service: MenuService = Depends(get_menu_service)
):
    try:
        return await menu_service.create_menu_item(menu_dict)
    except ValueError as error:
        raise HTTPException(status_code=_status_for_value_error(str(error)), detail=str(error))


@router.get("/recipes_with_ingredients")
async def list_recipes(recipe_service: RecipeService = Depends(get_recipe_service)):
    return await recipe_service.get_all_recipes_with_ingredients()


@router.get("/recipes/{recipe_id}/usage")
async def get_recipe_usage(
    recipe_id: int,
    recipe_service: RecipeService = Depends(get_recipe_service),
):
    try:
        return await recipe_service.get_recipe_usage(recipe_id)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error))


@router.patch("/recipes/{recipe_id}")
async def update_recipe_with_ingredients(
    recipe_id: int,
    payload: RecipeUpsertRequest,
    recipe_service: RecipeService = Depends(get_recipe_service),
):
    recipe_dict = payload.model_dump()
    recipe_dict["recipe_id"] = recipe_id
    try:
        return await recipe_service.update_recipe_with_ingredients(recipe_dict)
    except ValueError as error:
        raise HTTPException(
            status_code=_status_for_value_error(str(error)),
            detail=str(error),
        )
    except Exception as error:
        raise HTTPException(status_code=500, detail=f"Something went wrong: {error}")

@router.post("/recipes")
async def create_recipe(
    payload: RecipeUpsertRequest,
    recipe_service: RecipeService = Depends(get_recipe_service),
):
    try:
        return await recipe_service.update_recipe_with_ingredients(payload.model_dump())
    except ValueError as error:
        raise HTTPException(
            status_code=_status_for_value_error(str(error)),
            detail=str(error),
        )
    except Exception as error:
        raise HTTPException(status_code=500, detail=f"Something went wrong: {error}")


@router.patch("/menu_items/{menu_item_id}")
async def update_menu_item(
    menu_item_id: int = Path(..., description="ID of the menu item to update"),
    update_data: MenuItemUpdateRequest = Body(...),
    menu_service: MenuService = Depends(get_menu_service),
):
    try:
        item = await menu_service.update_menu_item(menu_item_id, update_data.model_dump(exclude_unset=True, exclude_none=True))
        if item is None:
            raise HTTPException(status_code=404, detail="Menu item not found")
        return item
    except ValueError as error:
        raise HTTPException(status_code=_status_for_value_error(str(error)), detail=str(error))

@router.delete("/recipes/{recipe_id}", response_model=RecipeArchiveResponseDTO)
async def delete_recipe(
    recipe_id: int,
    recipe_service: RecipeService = Depends(get_recipe_service),
):
    try:
        return await recipe_service.delete_recipe(recipe_id)
    except ValueError as e:
        raise HTTPException(status_code=_status_for_value_error(str(e)), detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail= f"Something went wrong: {e}")
