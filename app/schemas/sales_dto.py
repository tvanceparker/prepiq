"""Actual-sales contracts shared by existing dashboard and sales URLs."""

from datetime import date, datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, ConfigDict


class SalesEntryIn(BaseModel):
    menu_item_id: int
    quantity_sold: int = Field(ge=0)
    sales_channel: Optional[str] = None


class EodSalesEntriesIn(BaseModel):
    """
    Manual end-of-day sales submission for a single date.
    If overwrite is true, existing sales for that date are removed before insert.
    """

    sale_date: str  # YYYY-MM-DD
    entries: List[SalesEntryIn]
    overwrite: Optional[bool] = False


class SalesConflictOut(BaseModel):
    sale_date: str
    # channel -> count. Use None for unspecified channel.
    conflicts: Dict[Optional[str], int]
    model_config = ConfigDict(from_attributes=True)


class SalesUploadRowErrorOut(BaseModel):
    row_number: int
    code: str
    message: str
    row_data: Dict[str, Any] = Field(default_factory=dict)
    model_config = ConfigDict(from_attributes=True)


class SaleOut(BaseModel):
    sale_id: int
    menu_item_id: int
    quantity_sold: int
    sales_channel: Optional[str] = None
    sale_timestamp: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)


class EodUploadResponse(BaseModel):
    message: str
    data: List[SaleOut]
    model_config = ConfigDict(from_attributes=True)


class SalesUploadResponse(BaseModel):
    import_id: str
    source: str
    overwrite: bool
    attempted_rows: int
    inserted_rows: int
    skipped_rows: int
    duplicate_rows: int
    overwritten_rows: int
    sale_dates: List[str] = Field(default_factory=list)
    channels: List[Optional[str]] = Field(default_factory=list)
    row_errors: List[SalesUploadRowErrorOut] = Field(default_factory=list)
    message: str
    data: List[SaleOut] = Field(default_factory=list)
    model_config = ConfigDict(from_attributes=True)


class SalesExplorerRow(BaseModel):
    sale_id: int
    sale_timestamp: datetime
    menu_item_id: int
    menu_item_name: str
    quantity_sold: int
    sales_channel: Optional[str]
    revenue: float


class SalesExplorerFilters(BaseModel):
    start_date: Optional[date]
    end_date: Optional[date]
    menu_item_ids: Optional[list[int]] = None
    sales_channels: Optional[list[str]] = None


class SaleUpdateDTO(BaseModel):
    restaurant_id: Optional[int] = None
    sale_timestamp: Optional[datetime] = None
    menu_item_id: Optional[int] = None
    quantity_sold: Optional[int] = None
    sales_channel: Optional[str] = None


class SaleCreateDTO(BaseModel):
    restaurant_id: Optional[int] = None
    sale_timestamp: Optional[datetime] = None
    menu_item_id: int
    quantity_sold: int
    sales_channel: Optional[str]


class SaleReadDTO(BaseModel):
    sale_id: int
    restaurant_id: int
    sale_timestamp: datetime
    menu_item_id: int
    quantity_sold: int
    sales_channel: Optional[str]

    model_config = ConfigDict(from_attributes=True)


class SalesDateRange(BaseModel):
    min_date: Optional[date] = None
    max_date: Optional[date] = None
