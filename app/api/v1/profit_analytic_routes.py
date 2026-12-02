# app/api/v1/profit_analytic_routes.py

from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import get_profit_analytics_service
from app.schemas.reporting.profit_analytics_dto import IngredientCostTrendsResponse, DishProfitabilityResponse
from app.services.reporting.profit_analytics_service import ProfitAnalyticsService
from app.utils.logger_helpers import log_route

router = APIRouter(prefix="/profit_analytics", tags=["Profit Analytics"])


@router.get("/get_sales")
async def get_sales(
    profit_analytics_service: ProfitAnalyticsService = Depends(
        get_profit_analytics_service
    ),
):
    return await profit_analytics_service.get_sales()


@router.get(
    "/ingredient_cost_trends",
    response_model=IngredientCostTrendsResponse,
    summary="Aggregated ingredient spend over time",
)
@log_route("Get Ingredient Cost Trends")
async def ingredient_cost_trends(
    start_date: date = Query(..., description="Inclusive start date"),
    end_date: date = Query(..., description="Inclusive end date"),
    granularity: str = Query("weekly", json_schema_extra={"enum": ["daily", "weekly"]}),
    ingredient_ids: Optional[List[int]] = Query(None),
    supplier_ids: Optional[List[int]] = Query(None),
    profit_analytics_service: ProfitAnalyticsService = Depends(
        get_profit_analytics_service
    ),
):
    return await profit_analytics_service.get_ingredient_cost_trends(
        start_date=start_date,
        end_date=end_date,
        granularity=granularity,  # type: ignore[arg-type]
        ingredient_ids=ingredient_ids,
        supplier_ids=supplier_ids,
    )


@router.get(
    "/dish_profitability",
    response_model=DishProfitabilityResponse,
    summary="Per-dish food cost and margin",
)
@log_route("Get Dish Profitability")
async def dish_profitability(
    start_date: Optional[date] = Query(None, description="Optional report start metadata; costs use latest prices"),
    end_date: Optional[date] = Query(None, description="Optional report end metadata; costs use latest prices"),
    profit_analytics_service: ProfitAnalyticsService = Depends(
        get_profit_analytics_service
    ),
):
    return await profit_analytics_service.get_dish_profitability(
        start_date=start_date,
        end_date=end_date,
    )
