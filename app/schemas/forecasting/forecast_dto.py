"""Forecasting request/response contracts; existing JSON shapes are preserved."""

from datetime import date, datetime
from pydantic import BaseModel
from typing import Literal, Optional


class ForecastTableRow(BaseModel):
    date: date
    menu_item_id: int
    menu_item_name: str
    forecasted_quantity: float


class ForecastTotalPerDay(BaseModel):
    date: date
    forecasted_quantity: float
    forecasted_revenue: float


class ForecastTotalAggregate(BaseModel):
    forecasted_quantity: float
    forecasted_revenue: float


class TopForecastedItem(BaseModel):
    menu_item_id: int
    name: str
    forecasted_quantity: float


class ForecastStateDTO(BaseModel):
    forecast_source: Literal["cached", "fresh"]
    forecast_source_type: Literal["eod", "on_demand"]
    forecast_run_date: Optional[date] = None
    forecast_generated_at: Optional[datetime]
    forecast_reused: bool
    forecast_stale: bool
    forecast_status: Literal["ready", "stale", "degraded", "failed"]
    forecast_status_message: Optional[str]
    forecast_authority: Literal["finalized_eod", "on_demand_preview", "unavailable"]
    forecast_usage_action: Literal["allow", "review", "block"]
    forecast_usage_message: Optional[str]
    forecast_confidence_score: Optional[float] = None
    forecast_version: Optional[int] = None


class ForecastAccuracyChartRow(BaseModel):
    date: date
    menu_item_id: int
    menu_item_name: str
    error_percentage: float
    forecast_error: float


class ForecastAccuracyTableRow(BaseModel):
    date: Optional[date]
    forecast_period_start: Optional[date]
    forecast_period_end: Optional[date]
    menu_item_id: int
    menu_item_name: str
    forecasted: float
    actual: float
    forecast_error: Optional[float]
    error_percentage: Optional[float]
    source: Literal["summary", "daily"]


class ComputedForecastAccuracyRow(BaseModel):
    date: date
    menu_item_id: int
    menu_item_name: str
    forecasted: float
    actual: int
    error: float
    error_percentage: Optional[float]
