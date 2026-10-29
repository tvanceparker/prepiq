"""Sales reporting reads with one source loader and an explicit valuation policy."""

from fastapi import HTTPException
from app.repositories.sales.sales_repo import SalesRepository
from app.repositories.catalog.menu_items_repo import MenuItemRepository
from app.services.reporting.costing import CurrentSupplierRecipeValuation
from app.services.reporting import sales_summaries, sales_patterns, sales_margins
from app.utils.logger_helpers import log_method


class SalesAnalyticsService:
    def __init__(self, db, restaurant_id, subscription_tier=None, employee_id=None):
        self.db = db
        self.restaurant_id = restaurant_id
        self.subscription_tier = subscription_tier
        self.employee_id = employee_id
        self.sale_repo = SalesRepository(db, restaurant_id)
        self.menu_repo = MenuItemRepository(db, restaurant_id)
        self.valuation = CurrentSupplierRecipeValuation(db, restaurant_id)

    async def _source(self, start_date, end_date):
        if start_date and end_date and start_date > end_date:
            raise HTTPException(400, "start_date must be on or before end_date")
        sales = await self.sale_repo.get_sales_between_dates(start_date, end_date)
        menu = await self.menu_repo.get_by_ids(list({s.menu_item_id for s in sales}))
        return sales, {m.menu_item_id: m for m in menu if m.is_active}

    @log_method()
    async def get_sales_breakdown(self, start_date, end_date, by_revenue=False):
        sales, menu_lookup = await self._source(start_date, end_date)
        return sales_summaries.get_sales_breakdown(sales, menu_lookup, by_revenue)

    @log_method()
    async def get_sales_over_time(self, start_date, end_date, by_revenue=False):
        sales, menu_lookup = await self._source(start_date, end_date)
        return sales_summaries.get_sales_over_time(sales, menu_lookup, by_revenue)

    @log_method()
    async def get_top_bottom_items(
        self, start_date, end_date, by_revenue=False, top=True, count=3
    ):
        sales, menu_lookup = await self._source(start_date, end_date)
        return sales_summaries.get_top_bottom_items(
            sales, menu_lookup, by_revenue, top, count
        )

    @log_method()
    async def get_sales_over_time_by_item(self, start_date, end_date, by_revenue=False):
        sales, menu_lookup = await self._source(start_date, end_date)
        return sales_patterns.get_sales_over_time_by_item(
            sales, menu_lookup, by_revenue
        )

    @log_method()
    async def get_sales_heatmap_data(
        self, start_date, end_date, by_revenue=False, normalize=False
    ):
        sales, menu_lookup = await self._source(start_date, end_date)
        return sales_patterns.get_sales_heatmap_data(
            sales, menu_lookup, by_revenue, normalize
        )

    @log_method()
    async def get_weekday_sales_avg(self, start_date, end_date, by_revenue=False):
        sales, menu_lookup = await self._source(start_date, end_date)
        return sales_patterns.get_weekday_sales_avg(sales, menu_lookup, by_revenue)

    @log_method()
    async def get_sales_channel_breakdown(self, start_date, end_date, by_revenue=False):
        sales, menu_lookup = await self._source(start_date, end_date)
        return sales_patterns.get_sales_channel_breakdown(
            sales, menu_lookup, by_revenue
        )

    @log_method()
    async def get_sales_breakdown_pro(self, start_date, end_date, by_revenue=False):
        sales, menu_lookup = await self._source(start_date, end_date)
        cost_cache = await self.valuation.for_menu_items(list(menu_lookup))
        return sales_margins.get_sales_breakdown_pro(
            sales, menu_lookup, cost_cache, by_revenue
        )

    @log_method()
    async def get_sales_over_time_pro(self, start_date, end_date, by_revenue=False):
        sales, menu_lookup = await self._source(start_date, end_date)
        cost_cache = await self.valuation.for_menu_items(list(menu_lookup))
        return sales_margins.get_sales_over_time_pro(
            sales, menu_lookup, cost_cache, by_revenue
        )

    @log_method()
    async def get_top_bottom_items_pro(
        self, start_date, end_date, by_revenue=False, top=True, count=10
    ):
        sales, menu_lookup = await self._source(start_date, end_date)
        cost_cache = await self.valuation.for_menu_items(list(menu_lookup))
        return sales_margins.get_top_bottom_items_pro(
            sales, menu_lookup, cost_cache, by_revenue, top, count
        )
