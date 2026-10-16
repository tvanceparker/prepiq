"""Inventory request/response contracts; existing JSON shapes are preserved."""

from datetime import date
from decimal import Decimal
from pydantic import BaseModel, ConfigDict
from typing import List, Literal, Optional, Union


class LastEodDateDTO(BaseModel):
    last_eod_run_date: Optional[date] = None


WatchThresholdKind = Literal["safety_stock", "reorder_point"]


class IngredientStockLevelDTO(BaseModel):
    ingredient_id: int
    ingredient_name: str
    current_stock: float
    unit: str
    reorder_point: float = 0
    safety_stock: float = 0
    watch_threshold: Optional[float] = None
    watch_threshold_kind: Optional[WatchThresholdKind] = None
    watch_threshold_label: Optional[str] = None
    threshold_available: bool = False
    threshold_message: Optional[str] = None
    status: Literal["critical", "low", "warning", "ok", "unavailable"]
    supplier_count: int
    abc_class: str
    forecast_run_date: Optional[date] = None


class InventoryAdjustmentIn(BaseModel):
    inventory_id: int
    lot_id: int
    adjustment_quantity: Decimal
    usage_type: str
    reference_id: Optional[int] = None
    notes: Optional[str] = ""


class InventorySetCurrentStockIn(BaseModel):
    inventory_id: int
    counted_quantity: Decimal
    lot_id: Optional[int] = None
    reason: Optional[str] = None
    notes: Optional[str] = ""


class InventoryAdjustmentResultDTO(BaseModel):
    success: bool
    message: str
    adjusted_quantity: float
    previous_quantity_on_hand: float
    current_quantity_on_hand: float
    resolved_deduction_alerts: int = 0


class InventoryLotIn(BaseModel):
    ingredient_supplier_id: int
    total_received: Union[float, int]
    delivery_date: date


class LotDTO(BaseModel):
    lot_id: int
    delivery_date: str
    quantity: float
    used_quantity: float
    wasted_quantity: float
    added_quantity: float
    remaining_quantity: float
    ingredient_supplier_id: Optional[int] = None
    supplier_unit: Optional[str] = None
    pack_size: Optional[float] = None
    quantity_per_pack_item: Optional[float] = None
    packages_received_total: Optional[int] = None
    approx_packages_remaining: Optional[float] = None
    model_config = ConfigDict(from_attributes=True)


class InventoryDTO(BaseModel):
    inventory_id: int
    ingredient_id: Optional[int] = None
    batch_recipe_id: Optional[int] = None
    category: str
    ingredient_name: str
    unit: str
    quantity_on_hand: float
    packaging_breakdown: List[LotDTO]


class InventoryDetailsDTO(BaseModel):
    inventory_id: int
    ingredient_id: Optional[int] = None
    batch_recipe_id: Optional[int] = None
    unit: str
    quantity_on_hand: float
    packaging_breakdown: List[LotDTO]


class StockMovementItem(BaseModel):
    date: str
    type: str
    ingredient_id: int
    ingredient_name: str
    quantity: float
    unit: str
    source_or_destination: Optional[str] = None
    lot_id: Optional[int] = None
    receipt_source: Optional[str] = None
    purchase_order_id: Optional[int] = None
    purchase_order_item_id: Optional[int] = None
    notes: Optional[str] = None
    running_balance: Optional[float] = None


class InventoryDeductionDiscrepancyDTO(BaseModel):
    alert_id: int
    alert_type: str
    message: str
    severity: str
    status: str
    is_acknowledged: bool
    date_created: str
    item_kind: Literal["ingredient", "batch", "unknown"]
    ingredient_id: Optional[int] = None
    batch_recipe_id: Optional[int] = None
    item_name: Optional[str] = None
    unit: Optional[str] = None
    required_quantity: float
    available_quantity: float
    current_quantity_on_hand: float
    shortfall_quantity: float
    reference_type: Optional[str] = None
    reference_id: Optional[int] = None
    attempted_day: Optional[str] = None


class InventoryDiscrepancyHistoryItemDTO(BaseModel):
    discrepancy_id: int
    alert_id: Optional[int] = None
    event_type: Literal[
        "deduction_blocked", "discrepancy_acknowledged", "discrepancy_resolved"
    ]
    status: str
    is_acknowledged: bool
    severity: str
    item_kind: Literal["ingredient", "batch", "unknown"]
    ingredient_id: Optional[int] = None
    batch_recipe_id: Optional[int] = None
    item_name: Optional[str] = None
    unit: Optional[str] = None
    message: str
    required_quantity: float
    available_quantity: float
    current_quantity_on_hand: float
    shortfall_quantity: float
    reference_type: Optional[str] = None
    reference_id: Optional[int] = None
    attempted_day: Optional[str] = None
    date_created: str
    date_resolved: Optional[str] = None
    last_updated: str
