"""Catalog request/response contracts; existing JSON shapes are preserved."""

from app.schemas.replenishment.replenishment_dto import (
    PolicyAssignmentMode,
    ReplenishmentPolicyType,
)
from decimal import Decimal
from pydantic import AliasChoices, BaseModel, ConfigDict, Field
from typing import List, Literal, Optional

RecipeComponentType = Literal["ingredient", "batch", "recipe"]


LifecycleAction = Literal["archive"]


class MenuItemUpdateRequest(BaseModel):
    name: Optional[str] = None
    price: Optional[float] = None
    category: Optional[str] = None
    is_active: Optional[bool] = None
    recipes: Optional[List[int]] = None
    model_config = ConfigDict(from_attributes=True)


class RecipeIngredientInput(BaseModel):
    ingredient_id: Optional[int] = None
    reference_id: Optional[int] = None
    ingredient_type: Optional[RecipeComponentType] = Field(
        default=None,
        validation_alias=AliasChoices("ingredient_type", "type"),
        serialization_alias="ingredient_type",
    )
    quantity_used: Decimal = Field(
        validation_alias=AliasChoices("quantity_used", "quantity"),
        serialization_alias="quantity_used",
    )
    unit: str
    model_config = ConfigDict(populate_by_name=True)


class RecipeUpsertRequest(BaseModel):
    name: str
    description: Optional[str] = None
    ingredients: List[RecipeIngredientInput]
    model_config = ConfigDict(populate_by_name=True)


class RecipeUsageMenuItemReferenceDTO(BaseModel):
    menu_item_id: int
    menu_item_name: str
    is_active: bool


class RecipeUsageRecipeReferenceDTO(BaseModel):
    recipe_id: int
    recipe_name: str
    is_active: bool


class RecipeUsageDTO(BaseModel):
    menu_items: List[RecipeUsageMenuItemReferenceDTO]
    nested_in_recipes: List[RecipeUsageRecipeReferenceDTO]
    menu_item_count: int
    nested_recipe_count: int


class RecipeArchiveResponseDTO(BaseModel):
    message: str
    archived: bool
    lifecycle_action: Optional[LifecycleAction] = None
    usage: RecipeUsageDTO


class IngredientBase(BaseModel):
    restaurant_id: int
    name: str
    unit: str
    category: Optional[str] = None
    policy_type: Optional[ReplenishmentPolicyType] = None
    policy_assignment_mode: Optional[PolicyAssignmentMode] = None
    target_service_level: Optional[float] = None
    service_level_z: Optional[float] = None
    policy_override_reason: Optional[str] = None
    is_active: Optional[bool] = True


class IngredientUpdate(IngredientBase):
    ingredient_id: Optional[int] = None
