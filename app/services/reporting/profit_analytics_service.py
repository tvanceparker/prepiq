"""Profit reports compose scoped reads and their explicit valuation policy."""

from fastapi import HTTPException
from app.repositories.reporting.reporting_cost_repo import ReportingCostRepository
from app.repositories.catalog.menu_items_repo import MenuItemRepository
from app.repositories.sales.sales_repo import SalesRepository
from app.services.reporting.costing import latest_purchase_prices
from app.services.reporting.cost_trends import build_cost_trends
from app.services.reporting.dish_profitability import (
    ProfitabilityInputs,
    build_dish_profitability,
)
from app.utils.logger_helpers import log_method


class ProfitAnalyticsService:
    def __init__(self, db, restaurant_id, subscription_tier=None, employee_id=None):
        self.cost_repo = ReportingCostRepository(db, restaurant_id)
        self.menu_repo = MenuItemRepository(db, restaurant_id)
        self.sales_repo = SalesRepository(db, restaurant_id)

    @log_method()
    async def get_sales(self):
        # Preserve the registered legacy endpoint's raw-row shape and inactive items.
        return await self.sales_repo.get_all()

    @log_method()
    async def get_ingredient_cost_trends(
        self,
        start_date,
        end_date,
        granularity="weekly",
        ingredient_ids=None,
        supplier_ids=None,
    ):
        if start_date > end_date:
            raise HTTPException(400, "start_date must be on or before end_date")
        if granularity not in {"daily", "weekly"}:
            raise HTTPException(400, "granularity must be 'daily' or 'weekly'")
        rows = await self.cost_repo.purchase_spend(
            start_date, end_date, ingredient_ids, supplier_ids
        )
        return build_cost_trends(rows, start_date, end_date, granularity)

    @log_method()
    async def get_dish_profitability(self, start_date=None, end_date=None):
        if start_date and end_date and start_date > end_date:
            raise HTTPException(400, "start_date must be on or before end_date")
        # Dates remain report metadata. This is a current estimate, not historical costing.
        prices = latest_purchase_prices(
            await self.cost_repo.latest_purchase_prices(), await self.cost_repo.offers()
        )
        inputs = ProfitabilityInputs(
            menu=await self.menu_repo.get_all(),
            recipe_components=await self.cost_repo.recipe_components(),
            batch_components=await self.cost_repo.direct_batch_components(),
            menu_recipes=await self.cost_repo.menu_recipes(),
            menu_batches=await self.cost_repo.menu_batches(),
            ingredient_prices=prices,
        )
        return build_dish_profitability(inputs, start_date, end_date)
