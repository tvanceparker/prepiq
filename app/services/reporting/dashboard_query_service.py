"""Dashboard reads compose focused report sections; no catalog or sales writes."""

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from app.repositories.reporting.dashboard_reporting_repo import DashboardReportingRepository
from app.repositories.reporting.reporting_cost_repo import ReportingCostRepository
from app.repositories.catalog.menu_items_repo import MenuItemRepository
from app.repositories.sales.sales_repo import SalesRepository
from app.services.forecasting.metrics import mape
from app.services.reporting.dashboard_sections import (
    inventory_section,
    prep_section,
    menu_performance,
    delivery_section,
)
from app.schemas.reporting.dashboard_dto import DailyOverviewOut, ProDailyOverviewOut
from app.utils.logger_helpers import log_method


class DashboardQueryService:
    def __init__(self, db, restaurant_id, subscription_tier=None, employee_id=None):
        self.repo = DashboardReportingRepository(db, restaurant_id)
        self.cost_repo = ReportingCostRepository(db, restaurant_id)
        self.menu_repo = MenuItemRepository(db, restaurant_id)
        self.sales_repo = SalesRepository(db, restaurant_id)

    async def _basic_data(self, today):
        forecasts = await self.repo.forecasts_today(today)
        menu = await self.menu_repo.get_by_ids(
            list({r.menu_item_id for r in forecasts})
        )
        lookup = {m.menu_item_id: m for m in menu}
        totals = defaultdict(int)
        revenue = Decimal(0)
        for row in forecasts:
            if row.menu_item_id in lookup:
                totals[row.menu_item_id] += row.forecasted_quantity
                revenue += Decimal(row.forecasted_quantity) * Decimal(
                    str(lookup[row.menu_item_id].price or 0)
                )
        top = [
            dict(menu_item_id=mid, name=lookup[mid].name, forecasted_quantity=int(qty))
            for mid, qty in sorted(totals.items(), key=lambda x: x[1], reverse=True)
            if lookup[mid].is_active
        ][:5]
        # Preserve the dashboard's latest-per-item forecast and unweighted MAPE definition.
        accuracy = await self.repo.accuracy_for_date(today - timedelta(days=1))
        errors = [mape(a.predicted_quantity, a.actual_quantity) for a in accuracy]
        percent = (
            round(max(0.0, 100 - sum(errors) / len(errors)), 2) if errors else None
        )
        note = (
            "No forecast accuracy data available"
            if percent is None
            else ("Accurate" if percent >= 85 else "Needs Improvement")
        )
        return (
            dict(
                forecasted_sales_today=dict(
                    forecasted_quantity=int(sum(totals.values())),
                    forecasted_revenue=float(round(revenue, 2)),
                ),
                top_5_items_today=top,
                accuracy_yesterday=dict(accuracy_percent=percent, note=note),
            ),
            forecasts,
        )

    @log_method()
    async def get_daily_overview_data(self):
        data, _ = await self._basic_data(date.today())
        return DailyOverviewOut(**data)

    @log_method()
    async def get_pro_daily_overview(self):
        today = date.today()
        basic, forecasts = await self._basic_data(today)
        stock, alerts = inventory_section(
            await self.repo.stock(), await self.cost_repo.offers(active_only=True)
        )
        tasks, batches = prep_section(
            await self.repo.prep_today(today), await self.repo.batch_count()
        )
        menu = await self.menu_repo.get_all()
        performance = menu_performance(
            menu, forecasts, await self.sales_repo.get_by_date(today)
        )
        orders, items = await self.repo.deliveries_today(today)
        return ProDailyOverviewOut(
            **basic,
            inventory_summary=stock,
            inventory_alerts=alerts,
            prep_tasks_today=tasks,
            batch_recipe_summary=batches,
            menu_performance_today=performance,
            expected_deliveries_today=delivery_section(orders, items),
            total_recipes=await self.repo.recipe_count(),
            active_menu_items=sum(1 for item in menu if item.is_active),
            staff_scheduled_today=await self.repo.scheduled_staff(today)
        )
