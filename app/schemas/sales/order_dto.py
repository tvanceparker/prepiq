"""Sales request/response contracts; existing JSON shapes are preserved."""

from pydantic import BaseModel
from typing import List, Optional


class ModifierCreate(BaseModel):
    mod_type: str
    reference_id: Optional[int] = None
    quantity: Optional[float] = 1
    note: Optional[str] = None


class OrderItemCreate(BaseModel):
    menu_item_id: int
    quantity: int = 1
    unit_price: float
    instructions: Optional[str] = None
    modifiers: Optional[List[ModifierCreate]] = None


class OrderCreate(BaseModel):
    external_id: Optional[str] = None
    restaurant_id: Optional[int] = None
    sales_channel: Optional[str] = "in_person"
    items: List[OrderItemCreate]
    subtotal: float
    tax: float = 0.0
    discount: float = 0.0
    total: float
