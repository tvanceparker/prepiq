"""Reporting request/response contracts; existing JSON shapes are preserved."""

from datetime import date
from pydantic import BaseModel
from typing import Any, List, Optional


class SalesBreakdownItem(BaseModel):
    menu_item_id: int
    menu_item_name: str
    category: Optional[str]
    sales_channel: Optional[str]
    metric: float
    percent_of_total: float


class SalesOverTimeItem(BaseModel):
    sale_date: str
    menu_item_id: int
    menu_item_name: str
    metric: float


class TopBottomItem(BaseModel):
    menu_item_id: int
    menu_item_name: str
    metric: float


class SalesOverTimeByItem(BaseModel):
    date: date
    menu_item_id: int
    menu_item_name: str
    value: float


class WeekdaySalesAverage(BaseModel):
    weekday: int
    average_value: float


class SalesChannelBreakdown(BaseModel):
    sales_channel: str
    value: float
    percent_of_total: float


class DailyQuantity(BaseModel):
    date: date
    value: float


class MenuItemHeatmapEntry(BaseModel):
    menu_item_id: int
    menu_item_name: str
    date: date
    value: float
    normalized_value: Optional[float] = None


class CategoryHeatmapEntry(BaseModel):
    category: str
    date: date
    value: float
    normalized_value: Optional[float] = None


class SalesHeatmapData(BaseModel):
    overall: List[DailyQuantity]
    by_menu_item: List[MenuItemHeatmapEntry]
    by_category: List[CategoryHeatmapEntry]


class StandardResponse(BaseModel):
    success: bool
    message: str
    data: Optional[Any] = None


class SalesBreakdownProItem(BaseModel):
    """Full tier sales breakdown with cost analysis"""

    menu_item_id: int
    menu_item_name: str
    category: Optional[str]
    sales_channel: Optional[str]
    quantity_sold: int
    revenue: float
    recipe_cost: float
    total_cost: float
    contribution_margin: float
    gross_margin_pct: float
    food_cost_pct: float
    metric: float
    percent_of_total: float


class SalesOverTimeProItem(BaseModel):
    """Full tier sales over time with profitability"""

    sale_date: date
    menu_item_id: int
    menu_item_name: str
    quantity: int
    revenue: float
    cost: float
    contribution_margin: float
    metric: float


class TopBottomProItem(BaseModel):
    """Full tier top/bottom items with profitability"""

    menu_item_id: int
    menu_item_name: str
    quantity_sold: int
    revenue: float
    recipe_cost: float
    total_cost: float
    contribution_margin: float
    gross_margin_pct: float
    food_cost_pct: float
    metric: float
