"""Catalog batch recipe definitions and lifecycle contracts."""
from typing import Optional, List, Literal
from decimal import Decimal
from pydantic import BaseModel, ConfigDict

BatchComponentType = Literal["ingredient", "batch"]
LifecycleAction = Literal["archive"]


# ---------------- Batch Recipes ----------------

class BatchRecipeBase(BaseModel):
    restaurant_id: int
    name: str
    description: Optional[str] = None
    yield_quantity: Optional[Decimal] = None
    yield_unit: Optional[str] = None
    estimated_prep_time_minutes: Optional[int] = None
    shelf_life_days: Optional[int] = None


class BatchRecipeIngredientUpdate(BaseModel):
    ingredient_id: Optional[int] = None
    reference_id: Optional[int] = None
    ingredient_type: Optional[BatchComponentType] = None
    quantity_used: Decimal
    unit: str


class BatchRecipeUpdateRequest(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    yield_quantity: Optional[Decimal] = None
    yield_unit: Optional[str] = None
    estimated_prep_time_minutes: Optional[int] = None
    shelf_life_days: Optional[int] = None
    ingredients: Optional[List[BatchRecipeIngredientUpdate]] = None


class IngredientInput(BaseModel):
    ingredient_id: Optional[int] = None
    reference_id: Optional[int] = None
    ingredient_type: Optional[BatchComponentType] = None
    quantity_used: Decimal
    unit: str


class CreateBatchRecipeRequest(BaseModel):
    name: str
    description: Optional[str] = None
    yield_quantity: Decimal
    yield_unit: str
    estimated_prep_time_minutes: Optional[int] = None
    shelf_life_days: Optional[int] = None
    ingredients: List[IngredientInput]


class BatchRecipeCreate(BatchRecipeBase):
    pass


class BatchRecipeUpdate(BatchRecipeBase):
    pass


class BatchRecipe(BatchRecipeBase):
    batch_recipe_id: int
    model_config = ConfigDict(from_attributes=True)


# --------------- Batch Recipe Ingredients ---------------

class BatchRecipeIngredientBase(BaseModel):
    batch_recipe_id: int
    restaurant_id: int
    ingredient_id: Optional[int] = None
    reference_id: Optional[int] = None
    ingredient_type: Optional[BatchComponentType] = None
    quantity_used: Optional[Decimal] = None
    unit: Optional[str] = None


class BatchRecipeIngredientCreate(BatchRecipeIngredientBase):
    restaurant_id: int
    batch_recipe_id: int
    quantity_used: Decimal
    unit: str


class BatchRecipeIngredientUpdateDTO(BaseModel):
    quantity_used: Optional[Decimal] = None
    unit: Optional[str] = None


class BatchRecipeIngredient(BatchRecipeIngredientBase):
    model_config = ConfigDict(from_attributes=True)


class BatchRecipeUsageRecipeReferenceDTO(BaseModel):
    recipe_id: int
    recipe_name: str
    is_active: bool


class BatchRecipeUsageBatchReferenceDTO(BaseModel):
    batch_recipe_id: int
    batch_recipe_name: str
    is_active: bool


class BatchRecipeUsageDTO(BaseModel):
    recipes: List[BatchRecipeUsageRecipeReferenceDTO]
    batches: List[BatchRecipeUsageBatchReferenceDTO]
    prep_schedule_count: int
    inventory_lot_count: int
    recipe_count: int
    batch_count: int


class BatchRecipeArchiveResponseDTO(BaseModel):
    message: str
    archived: bool
    lifecycle_action: Optional[LifecycleAction] = None
    usage: BatchRecipeUsageDTO
