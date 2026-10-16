"""Restaurant request/response contracts; existing JSON shapes are preserved."""

from enum import Enum
from pydantic import BaseModel, Field
from typing import Annotated, Any, Dict, List, Optional


class InventoryDeductionMode(str, Enum):
    eod = "eod"
    real_time = "real_time"


class RestaurantSettingsDTO(BaseModel):
    forecast_length: Annotated[int, Field(ge=3, le=30)]
    timezone: Optional[str] = None
    eod_run_when_closed: bool
    eod_run_after_close_mins: Annotated[Optional[int], Field(ge=0)] = 60
    sales_channels: Optional[List[str]] = ["in-house", "take-out"]
    latitude: Optional[Annotated[float, Field(ge=-90, le=90)]] = None
    longitude: Optional[Annotated[float, Field(ge=-180, le=180)]] = None
    settings: Optional[Dict[str, Any]] = {}
    pos_mode: Optional[str] = "register"
    kitchen_mode: Optional[str] = "display_only"
    ui_layout_size: Optional[str] = "auto"
    inventory_deduction_mode: InventoryDeductionMode = InventoryDeductionMode.eod


class UpdateRestaurantSettingsDTO(BaseModel):
    forecast_length: Optional[Annotated[int, Field(ge=3, le=30)]] = None
    timezone: Optional[str] = None
    eod_run_when_closed: Optional[bool] = None
    eod_run_after_close_mins: Optional[Annotated[int, Field(ge=0)]] = None
    sales_channels: Optional[List[str]] = None
    latitude: Optional[Annotated[float, Field(ge=-90, le=90)]] = None
    longitude: Optional[Annotated[float, Field(ge=-180, le=180)]] = None
    settings: Optional[Dict[str, Any]] = None
    pos_mode: Optional[str] = None
    kitchen_mode: Optional[str] = None
    ui_layout_size: Optional[str] = None
    inventory_deduction_mode: Optional[InventoryDeductionMode] = None
