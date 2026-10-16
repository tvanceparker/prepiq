"""Legacy live-operation snapshot reads; optional sources fail independently."""

from datetime import date
from sqlalchemy.exc import SQLAlchemyError
from app.repositories.reporting.dashboard_reporting_repo import DashboardReportingRepository
from app.repositories.sales.orders_repo import OrdersRepository
from app.core.logging import logger
from app.utils.logger_helpers import log_method


class LiveOperationsQueryService:
    def __init__(self, db, restaurant_id, subscription_tier=None, employee_id=None):
        self.db = db
        self.repo = DashboardReportingRepository(db, restaurant_id)
        self.orders_repo = OrdersRepository(db, restaurant_id)

    async def _optional(self, label, read, default):
        try:
            async with self.db.begin_nested():
                return await read()
        except SQLAlchemyError:
            logger.warning(
                "Live operations source unavailable: %s", label, exc_info=True
            )
            return default

    @log_method()
    async def get_live_operations(self):
        today = date.today()
        clocked = await self._optional(
            "clock events", lambda: self.repo.clocked_staff(today), 0
        )
        orders = await self._optional("orders", self.orders_repo.get_active_orders, [])
        deliveries, _ = await self._optional(
            "deliveries", lambda: self.repo.deliveries_today(today), ([], [])
        )
        pending = sum(1 for o in orders if o.order_status != "in_progress")
        in_progress = sum(1 for o in orders if o.order_status == "in_progress")
        # Preserve existing placeholders and bucket definitions for these legacy surfaces.
        return dict(
            current_shift=dict(clocked_in=clocked, scheduled=0, on_break=0),
            order_flow=dict(
                pending=pending,
                in_progress=in_progress,
                ready=0,
                completed_today=0,
                avg_prep_time=0.0,
            ),
            todays_pace=dict(
                current_sales=0.0,
                forecast_sales=0.0,
                percentage=0.0,
                pace_vs_forecast="on_track",
            ),
            active_orders=[
                dict(
                    order_id=o.order_id,
                    table=o.sales_channel or "",
                    items=0,
                    time_elapsed=0,
                    status=o.order_status,
                    server="",
                )
                for o in orders
            ],
            kitchen_status=dict(
                grill="normal", fryer="normal", salad="normal", dessert="normal"
            ),
            upcoming_deliveries=[
                dict(
                    supplier=name or "Unknown",
                    eta=po.expected_delivery_date.isoformat(),
                    items="order items",
                )
                for po, name in deliveries
            ],
        )
