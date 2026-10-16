"""Prep request/response contracts; existing JSON shapes are preserved."""

from datetime import date
from decimal import Decimal
from pydantic import BaseModel, ConfigDict
from typing import Literal, Optional


class PrepScheduleCreate(BaseModel):
    batch_recipe_id: int
    prep_date: date
    quantity_needed: Decimal
    prep_batch_count: Optional[Decimal] = None
    assigned_employee_id: Optional[int] = None


class PrepScheduleUpdate(BaseModel):
    status: Optional[Literal["scheduled", "in_progress", "completed", "cancelled"]] = (
        None
    )
    prep_time_minutes_actual: Optional[int] = None
    prep_batch_count: Optional[Decimal] = None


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
    expiry_date: Optional[date] = None
    model_config = ConfigDict(from_attributes=True)
