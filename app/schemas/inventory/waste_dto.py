"""Inventory request/response contracts; existing JSON shapes are preserved."""

from datetime import date
from decimal import Decimal
from pydantic import BaseModel, ConfigDict
from typing import Optional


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
    waste_type: str
    reason: str
    cost_impact: Optional[Decimal] = None
    lot_id: Optional[int] = None
    notes: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)


class CreateWasteLogRequest(BaseModel):
    request_key: Optional[str] = None
    "Request to manually log waste."
    ingredient_id: Optional[int] = None
    batch_recipe_id: Optional[int] = None
    quantity_wasted: Decimal
    unit: str
    waste_type: str
    reason: str
    notes: Optional[str] = None
