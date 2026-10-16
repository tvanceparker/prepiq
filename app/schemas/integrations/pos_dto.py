"""Integrations request/response contracts; existing JSON shapes are preserved."""

from pydantic import BaseModel, Field
from typing import List, Optional


class POSSyncFailureOut(BaseModel):
    external_id: Optional[str] = None
    reason: str


class POSSyncSummaryOut(BaseModel):
    sync_id: str
    provider: str
    status: str
    message: str
    start_date: str
    end_date: str
    total_orders_fetched: int
    total_orders_ingested: int
    total_orders_failed: int
    total_items_synced: int
    duplicate_orders: int = 0
    failed_orders: List[POSSyncFailureOut] = Field(default_factory=list)
    unmapped_items: List[str] = Field(default_factory=list)
    deduction_failures: List[str] = Field(default_factory=list)


class POSItemMappingResponse(BaseModel):
    mapping_id: int
    restaurant_id: int
    pos_provider: str
    external_item_id: str
    external_item_name: Optional[str]
    menu_item_id: Optional[int]
    confidence_score: float
    mapping_status: str
    created_at: str
    updated_at: str

    class Config:
        from_attributes = True


class POSItemMappingCreate(BaseModel):
    external_item_id: str
    pos_provider: str
    external_item_name: Optional[str] = None
    menu_item_id: Optional[int] = None
    confidence_score: float = 0.0
    mapping_status: str = "unmapped"


class POSItemMappingUpdate(BaseModel):
    menu_item_id: Optional[int] = None
    mapping_status: Optional[str] = None
    confidence_score: Optional[float] = None


class POSItemMappingsListResponse(BaseModel):
    mappings: List[POSItemMappingResponse]
    total: int
    unmapped_count: int
    auto_mapped_count: int
    manual_mapped_count: int


class BatchAutoMatchRequest(BaseModel):
    items: List[dict]
    pos_provider: str


class BatchAutoMatchResponse(BaseModel):
    matched: int
    unmapped: int
    total: int
