"""Gross ingredient usage implied by actual sales and current catalog definitions.

This is the existing statistics fallback, not recorded physical consumption.
Missing history is interpreted by the caller's demand-observation policy.
"""

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Dict, List, Optional

from app.repositories.sales.sales_repo import SalesRepository
from app.services.catalog.material_demand_service import MaterialDemandService
from app.utils.business_date import sales_day


class SalesMaterialUsageService:
    def __init__(self, db, restaurant_id, subscription_tier=None, employee_id=None):
        self.sales_repo = SalesRepository(db, restaurant_id)
        self.material_demand = MaterialDemandService(db, restaurant_id)

    async def derive_ingredient_usage_from_sales(
        self, days: int = 30, *, as_of_date: Optional[date] = None
    ) -> Dict[int, Dict[date, Decimal]]:
        end_date = as_of_date or date.today()
        start_date = end_date - timedelta(days=max(days - 1, 0))
        sales = await self.sales_repo.get_sales_between_dates(start_date, end_date)

        fake_forecast: Dict[int, Dict[date, int]] = defaultdict(
            lambda: defaultdict(int)
        )
        for sale in sales:
            fake_forecast[sale.menu_item_id][sales_day(sale)] += sale.quantity_sold

        forecast_breakdown: List[Dict[str, Any]] = []
        for menu_item_id, date_map in fake_forecast.items():
            for forecast_date, predicted_quantity in date_map.items():
                forecast_breakdown.append(
                    {
                        "menu_item_id": menu_item_id,
                        "forecast_date": forecast_date,
                        "predicted_quantity": predicted_quantity,
                    }
                )

        batch_breakdown = await self.material_demand.generate_batch_recipe_breakdown(
            {
                mid: {"daily_breakdown": list(date_qty.items())}
                for mid, date_qty in fake_forecast.items()
            }
        )

        ingredient_usage = await self.material_demand.generate_ingredient_breakdown(
            forecast_breakdown, batch_breakdown
        )

        usage_by_ingredient: Dict[int, Dict[date, Decimal]] = defaultdict(
            lambda: defaultdict(Decimal)
        )
        for entry in ingredient_usage:
            ingredient_id = entry["ingredient_id"]
            forecast_date = entry["forecast_date"]
            quantity = Decimal(entry["quantity"])
            usage_by_ingredient[ingredient_id][forecast_date] += quantity

        return usage_by_ingredient
