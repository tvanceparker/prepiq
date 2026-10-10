"""
Consolidated DTOs for the Prep section (batch recipes, batch recipe ingredients, prep schedule).
Follows the section-based pattern like admin_dto.py.
"""

from typing import Optional, List, Literal
from decimal import Decimal
from datetime import date
from pydantic import BaseModel, ConfigDict


# Explicit compatibility exports for supported old imports.
from app.schemas.batch_recipe_dto import (
    BatchRecipeBase,
    BatchRecipeIngredientUpdate,
    BatchRecipeUpdateRequest,
    IngredientInput,
    CreateBatchRecipeRequest,
    BatchRecipeCreate,
    BatchRecipeUpdate,
    BatchRecipe,
    BatchRecipeIngredientBase,
    BatchRecipeIngredientCreate,
    BatchRecipeIngredientUpdateDTO,
    BatchRecipeIngredient,
    BatchRecipeUsageRecipeReferenceDTO,
    BatchRecipeUsageBatchReferenceDTO,
    BatchRecipeUsageDTO,
    BatchRecipeArchiveResponseDTO,
    BatchComponentType,
    LifecycleAction,
)

# ----------------- Prep Schedule -----------------

class PrepScheduleBase(BaseModel):
    restaurant_id: Optional[int] = None
    batch_recipe_id: Optional[int] = None
    prep_date: Optional[date] = None
    quantity_needed: Optional[Decimal] = None
    quantity_prepped: Optional[Decimal] = None
    prep_batch_count: Optional[Decimal] = None
    prep_time_minutes_estimated: Optional[int] = None
    prep_time_minutes_actual: Optional[int] = None
    assigned_employee_id: Optional[int] = None
    status: Optional[str] = None


class PrepScheduleCreate(BaseModel):
    batch_recipe_id: int
    prep_date: date
    quantity_needed: Decimal
    prep_batch_count: Optional[Decimal] = None
    assigned_employee_id: Optional[int] = None


class PrepScheduleUpdate(BaseModel):
    status: Optional[Literal['scheduled', 'in_progress', 'completed', 'cancelled']] = None
    prep_time_minutes_actual: Optional[int] = None
    prep_batch_count: Optional[Decimal] = None


# ----------------- Prep Logs (Read-Only View) -----------------

class PrepLogResponse(BaseModel):
    """Response model for completed prep logs."""
    prep_id: int
    batch_recipe_id: int
    batch_recipe_name: str
    prep_date: date
    quantity_needed: Decimal
    quantity_prepped: Optional[Decimal] = None
    prep_batch_count: Optional[Decimal] = None
    prep_time_minutes_estimated: Optional[int] = None
    prep_time_minutes_actual: Optional[int] = None
    assigned_employee_id: Optional[int] = None
    assigned_employee_name: Optional[str] = None
    status: str
    created_at: Optional[str] = None
    expiry_date: Optional[date] = None  # From inventory lot's spoilage_expected_date
    
    model_config = ConfigDict(from_attributes=True)


# ----------------- Prep Waste Logs -----------------

class WasteLogResponse(BaseModel):
    """Response model for waste/spoilage logs."""
    usage_id: int
    waste_date: date
    ingredient_id: Optional[int] = None
    ingredient_name: str
    batch_recipe_id: Optional[int] = None
    batch_recipe_name: Optional[str] = None
    quantity_wasted: Decimal
    unit: str
    waste_type: str  # "waste" or "spoilage"
    reason: str  # "expired", "damaged", "overproduction", "prep_error", etc.
    cost_impact: Optional[Decimal] = None
    lot_id: Optional[int] = None
    notes: Optional[str] = None
    
    model_config = ConfigDict(from_attributes=True)


class CreateWasteLogRequest(BaseModel):
    request_key: Optional[str] = None
    """Request to manually log waste."""
    ingredient_id: Optional[int] = None
    batch_recipe_id: Optional[int] = None
    quantity_wasted: Decimal
    unit: str
    waste_type: str  # "waste" or "spoilage"
    reason: str
    notes: Optional[str] = None
