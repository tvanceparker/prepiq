from pydantic import BaseModel, ConfigDict
from typing import Optional, List, Union, Literal
from datetime import date, datetime
from decimal import Decimal

ReplenishmentPolicyType = Literal[
    "fresh_perishable",
    "stable_stocked",
    "recipe_dependent",
    "intermittent_low_turn",
]
PolicyAssignmentMode = Literal["system", "manual"]
OrderScheduleType = Literal["ad_hoc", "fixed_days_of_week", "every_n_days"]
CadenceSource = Literal["manual", "inferred", "default"]
WeekdayCode = Literal["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


class InventoryForecastStateDTO(BaseModel):
    forecast_source: Literal["cached", "fresh"]
    forecast_source_type: Literal["eod", "on_demand"]
    forecast_run_date: Optional[date] = None
    forecast_generated_at: Optional[datetime] = None
    forecast_reused: bool
    forecast_stale: bool
    forecast_status: Literal["ready", "stale", "degraded", "failed"]
    forecast_status_message: Optional[str] = None
    forecast_authority: Literal["finalized_eod", "on_demand_preview", "unavailable"]
    forecast_usage_action: Literal["allow", "review", "block"]
    forecast_usage_message: Optional[str] = None
    forecast_confidence_score: Optional[float] = None
    forecast_version: Optional[int] = None


class POWhyReorderDTO(BaseModel):
    current_stock: Optional[float] = None
    total_stock: Optional[float] = None
    excluded_expiring_stock: Optional[float] = None
    projected_waste_quantity: Optional[float] = None
    usable_until_date: Optional[date] = None
    fefo_applied: bool = False
    current_unit: str
    reorder_point: Optional[float] = None
    lead_demand: Optional[float] = None
    shelf_demand: Optional[float] = None
    safety_stock: Optional[float] = None
    reorder_target: Optional[float] = None
    effective_lead_days: Optional[int] = None
    coverage_days: Optional[int] = None
    protection_window_days: Optional[int] = None


class POQuantityFactorsDTO(BaseModel):
    raw_order_quantity: Optional[float] = None
    buffered_quantity: Optional[float] = None
    final_quantity_before_pack_rounding: Optional[float] = None
    converted_quantity_needed: Optional[float] = None
    pack_size: float
    quantity_per_pack_item: Optional[float] = None
    quantity_per_pack: Optional[float] = None
    packs_to_order: int
    total_quantity_ordered: Optional[float] = None
    inventory_unit: Optional[str] = None
    supplier_unit: str


class POPolicyFactorsDTO(BaseModel):
    service_level_z: Optional[float] = None
    target_service_level: Optional[float] = None
    service_level_source: Optional[str] = None
    demand_source: Optional[str] = None
    reorder_method: Optional[str] = None
    policy_type: Optional[str] = None
    policy_assignment_mode: Optional[str] = None
    policy_buffer_quantity: Optional[float] = None
    abc_class: str
    abc_multiplier: Optional[float] = None
    moq: Optional[float] = None
    moq_floor: Optional[float] = None
    max_allowed: Optional[float] = None


class POSupplierFactorsDTO(BaseModel):
    selected_supplier: str
    selection_rule: str
    preferred_supplier_available: bool
    selected_supplier_priority: Optional[int] = None
    selected_supplier_preferred: bool
    pricing_available: bool
    order_schedule_anchor_date: Optional[date] = None
    order_schedule_type: Optional[str] = None
    review_period_days: Optional[int] = None
    allowed_order_days: List[str] = []
    allowed_delivery_days: List[str] = []
    next_order_date: Optional[date] = None
    next_delivery_date: Optional[date] = None
    cadence_source: Optional[str] = None
    cadence_confidence_score: Optional[float] = None


class POAssumptionFlagsDTO(BaseModel):
    inventory_source: str
    lead_time_source: str
    moq_source: str
    shelf_life_source: str
    unit_conversion_fallback: bool
    pricing_missing: bool
    abc_defaulted: bool
    policy_inferred: bool = False
    coverage_capped_by_shelf_life: bool = False
    cadence_warnings: List[str] = []
    service_level_source: Optional[str] = None
    usable_stock_applied: bool = False
    inventory_conversion_fallback: bool = False


class POReorderExplanationDTO(BaseModel):
    review_required: bool = False
    warnings: List[str] = []
    summary: str
    why_reorder: POWhyReorderDTO
    quantity_factors: POQuantityFactorsDTO
    policy_factors: POPolicyFactorsDTO
    supplier_factors: POSupplierFactorsDTO
    assumption_flags: POAssumptionFlagsDTO


class POSuggestionItemDTO(BaseModel):
    review_required: bool = False
    pack_quantity: Optional[float] = None
    next_order_date: Optional[date] = None
    expected_delivery_date: Optional[date] = None
    ingredient_id: int
    ingredient_name: str
    ingredient_supplier_id: Optional[int] = None
    supplier_id: Optional[int] = None
    supplier_name: Optional[str] = None
    current_stock: float
    raw_quantity_needed: float
    quantity_to_order: float
    packs_to_order: int
    pack_size: float
    quantity_per_pack_item: float
    unit: str
    unit_price: float
    line_total: float
    lead_time_days: int
    min_order_quantity: float
    lead_demand: float
    shelf_demand: float
    explanation: Optional[POReorderExplanationDTO] = None


class POSuggestionGroupDTO(BaseModel):
    supplier_id: Optional[int] = None
    supplier_name: Optional[str] = None
    items: List[POSuggestionItemDTO]
    total_cost: float


class POSuggestionsResponseDTO(InventoryForecastStateDTO):
    suggestions: List[POSuggestionGroupDTO]
    all_items: List[POSuggestionItemDTO]
    last_eod_run_date: Optional[date] = None
    horizon_days: int


class CreatePOsFromSuggestionsRequestDTO(BaseModel):
    suggestions: List[POSuggestionItemDTO]
    notes: Optional[str] = None
