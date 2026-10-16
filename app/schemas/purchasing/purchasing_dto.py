"""Purchasing request/response contracts; existing JSON shapes are preserved."""

from app.schemas.replenishment.replenishment_dto import POReorderExplanationDTO
from datetime import date
from pydantic import BaseModel
from typing import List, Literal, Optional


class PurchaseOrderItemDTO(BaseModel):
    order_item_id: int
    order_id: int
    ingredient_id: int
    ingredient_name: str
    ingredient_supplier_id: Optional[int]
    pack_quantity: Optional[float] = None
    pack_count: Optional[int] = None
    quantity_ordered: float
    quantity_received: Optional[float] = None
    variance_quantity: Optional[float] = None
    variance_status: Optional[Literal["matched", "short", "over"]] = None
    unit: str
    unit_price: float
    total_item_price: float


class PurchaseOrderReviewItemDTO(BaseModel):
    ingredient_id: int
    ingredient_name: str
    supplier_id: Optional[int] = None
    supplier_name: Optional[str] = None
    quantity_to_order: Optional[float] = None
    packs_to_order: Optional[int] = None
    unit: Optional[str] = None
    line_total: Optional[float] = None
    lead_time_days: Optional[int] = None
    lead_demand: Optional[float] = None
    shelf_demand: Optional[float] = None
    explanation: Optional["POReorderExplanationDTO"] = None


class PurchaseOrderReviewContextDTO(BaseModel):
    source_type: Literal["manual", "suggestion", "eod_auto"] = "manual"
    source_run_date: Optional[date] = None
    explanation_items: List[PurchaseOrderReviewItemDTO] = []


class PurchaseOrderCreateItemDTO(BaseModel):
    ingredient_id: int
    ingredient_supplier_id: Optional[int]
    pack_quantity: Optional[float] = None
    pack_count: Optional[int] = None
    quantity_ordered: float
    unit: str
    unit_price: float
    notes: Optional[str] = None


class PurchaseOrderCreateDTO(BaseModel):
    supplier_id: Optional[int] = None
    expected_delivery_date: Optional[date]
    items: List[PurchaseOrderCreateItemDTO]
    notes: Optional[str] = None


class PurchaseOrderItemUpdateDTO(BaseModel):
    quantity_ordered: Optional[float] = None
    unit_price: Optional[float] = None
    unit: Optional[str] = None
    ingredient_supplier_id: Optional[int] = None


class PurchaseOrderReceiptDTO(BaseModel):
    actual_delivery_date: Optional[date] = None
    received_items: List["PurchaseOrderReceiptItemInDTO"] = []


class PurchaseOrderReceiptItemInDTO(BaseModel):
    order_item_id: int
    quantity_received: float


class PurchaseOrderReceiptItemSummaryDTO(BaseModel):
    order_item_id: int
    ingredient_id: int
    lot_id: int
    pack_quantity: Optional[float] = None
    pack_count: Optional[int] = None
    quantity_ordered: float
    quantity_received: float
    variance_quantity: float
    variance_status: Literal["matched", "short", "over"]
    unit: str
    receipt_status: Literal["received", "already_received"]


class PurchaseOrderReceiptSummaryDTO(BaseModel):
    order_id: int
    status: Literal["delivered"]
    actual_delivery_date: date
    receipt_mode: Literal["received", "resumed", "already_received"]
    requested_item_count: int
    newly_received_item_count: int
    already_received_item_count: int
    received_items: List[PurchaseOrderReceiptItemSummaryDTO]


class PurchaseOrderDTO(BaseModel):
    order_id: int
    restaurant_id: int
    supplier_id: Optional[int] = None
    supplier_name: Optional[str] = None
    order_date: date
    expected_delivery_date: Optional[date]
    actual_delivery_date: Optional[date]
    status: str
    total_order_price: float
    items: List[PurchaseOrderItemDTO]
    notes: Optional[str] = None
    expected_delivery_stale: bool = False
    expected_delivery_status_message: Optional[str] = None
    review_context: Optional[PurchaseOrderReviewContextDTO] = None


class PurchaseOrderCreateResultDTO(BaseModel):
    order_id: int
    total_order_price: float
    status: Literal["cart"]


class PurchaseOrderStatusUpdateResultDTO(BaseModel):
    order_id: int
    status: str
    expected_delivery_date: Optional[date] = None
    expected_delivery_refreshed: bool = False


class PurchaseOrderItemAddResultDTO(BaseModel):
    order_item_id: int
    order_total_price: float


class PurchaseOrderItemUpdateResultDTO(BaseModel):
    order_item_id: int
    order_id: int
    ingredient_id: int
    ingredient_supplier_id: Optional[int] = None
    pack_quantity: Optional[float] = None
    pack_count: Optional[int] = None
    quantity_ordered: float
    unit: str
    unit_price: float
    total_item_price: float
    order_total_price: float


class PurchaseOrderItemDeleteResultDTO(BaseModel):
    order_item_id: int
    removed: bool
    order_total_price: float


class PurchaseOrderDeleteResultDTO(BaseModel):
    order_id: int
    deleted: bool
    status_before_delete: str
    message: str
