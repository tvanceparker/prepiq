"""Bounded current/previous business-date reads for the quick dashboard report."""

from datetime import date, timedelta
from fastapi import HTTPException
from app.repositories.sales.sales_repo import SalesRepository
from app.repositories.restaurant.restaurants_repo import RestaurantRepository
from app.repositories.catalog.menu_items_repo import MenuItemRepository
from app.services.reporting.quick_analytics import build_quick_analytics
from app.utils.logger_helpers import log_method


class QuickAnalyticsService:
    def __init__(self, db, restaurant_id, subscription_tier=None, employee_id=None):
        self.restaurant_repo = RestaurantRepository(db, restaurant_id)
        self.sales_repo = SalesRepository(db, restaurant_id)
        self.menu_repo = MenuItemRepository(db, restaurant_id)

    @log_method()
    async def get_quick_analytics(self, days=7):
        if not 1 <= days <= 90:
            raise HTTPException(400, "days must be between 1 and 90")
        end = date.today()
        start = end - timedelta(days=days - 1)
        previous_end = start - timedelta(days=1)
        previous_start = previous_end - timedelta(days=days - 1)
        sales = await self.sales_repo.get_sales_between_dates(start, end)
        previous = await self.sales_repo.get_sales_between_dates(
            previous_start, previous_end
        )
        menu = await self.menu_repo.get_by_ids(
            list({s.menu_item_id for s in sales + previous})
        )
        restaurant = await self.restaurant_repo.get_own_id()
        return build_quick_analytics(
            sales,
            previous,
            {m.menu_item_id: m for m in menu},
            start,
            end,
            timezone_name=restaurant.timezone if restaurant else "UTC",
        )
