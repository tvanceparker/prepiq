"""Eod request/response contracts; existing JSON shapes are preserved."""

from pydantic import BaseModel


class CheckEntry(BaseModel):
    count: int
    exists: bool


class EndOfDayCheckResponse(BaseModel):
    forecasts: CheckEntry
    forecast_accuracy: CheckEntry
    daily_forecast_accuracy: CheckEntry
    forecast_breakdown: CheckEntry
    sales_data: CheckEntry
    overall_status: str
