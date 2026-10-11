"""Dashboard cross-domain reads; joined references remain inside the tenant."""

from datetime import datetime, time, timedelta
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import lazyload
from app.repositories.base_repository import BaseRepository
from app.db.models.inventory_orm import Inventory
from app.db.models.ingredients_orm import Ingredient
from app.db.models.prep_schedule_orm import PrepSchedule
from app.db.models.batch_recipes_orm import BatchRecipe
from app.db.models.recipes_orm import Recipe
from app.db.models.scheduled_shifts_orm import ScheduledShift
from app.db.models.clock_events_orm import ClockEvent
from app.db.models.employees_orm import Employee
from app.db.models.purchase_orders_orm import PurchaseOrder
from app.db.models.purchase_order_items_orm import PurchaseOrderItem
from app.db.models.supplier_orm import Supplier
from app.db.models.forecast_breakdown_orm import ForecastBreakdown
from app.db.models.forecasts_orm import Forecast
from app.db.models.menu_items_orm import MenuItem
from app.db.models.daily_forecast_accuracy_orm import DailyForecastAccuracy


class DashboardReportingRepository(BaseRepository):
    def __init__(self, db, restaurant_id):
        super().__init__(db, Inventory, restaurant_id, pk_field="inventory_id")

    async def forecasts_today(self, today):
        owned = (
            select(
                ForecastBreakdown.breakdown_id,
                func.max(ForecastBreakdown.forecast_id)
                .over(partition_by=ForecastBreakdown.menu_item_id)
                .label("latest"),
            )
            .join(
                Forecast,
                and_(
                    Forecast.forecast_id == ForecastBreakdown.forecast_id,
                    Forecast.menu_item_id == ForecastBreakdown.menu_item_id,
                ),
            )
            .join(MenuItem, MenuItem.menu_item_id == ForecastBreakdown.menu_item_id)
            .where(
                ForecastBreakdown.restaurant_id == self.restaurant_id,
                Forecast.restaurant_id == self.restaurant_id,
                MenuItem.restaurant_id == self.restaurant_id,
                ForecastBreakdown.forecast_date == today,
            )
            .subquery()
        )
        query = (
            select(ForecastBreakdown)
            .join(owned, owned.c.breakdown_id == ForecastBreakdown.breakdown_id)
            .where(ForecastBreakdown.forecast_id == owned.c.latest)
        )
        return (await self.db.scalars(query)).all()

    async def accuracy_for_date(self, day):
        query = (
            select(DailyForecastAccuracy)
            .join(MenuItem, MenuItem.menu_item_id == DailyForecastAccuracy.menu_item_id)
            .join(
                ForecastBreakdown,
                and_(
                    ForecastBreakdown.breakdown_id
                    == DailyForecastAccuracy.breakdown_id,
                    ForecastBreakdown.menu_item_id
                    == DailyForecastAccuracy.menu_item_id,
                ),
            )
            .join(
                Forecast,
                and_(
                    Forecast.forecast_id == ForecastBreakdown.forecast_id,
                    Forecast.menu_item_id == ForecastBreakdown.menu_item_id,
                ),
            )
            .where(
                DailyForecastAccuracy.restaurant_id == self.restaurant_id,
                MenuItem.restaurant_id == self.restaurant_id,
                ForecastBreakdown.restaurant_id == self.restaurant_id,
                Forecast.restaurant_id == self.restaurant_id,
                DailyForecastAccuracy.forecast_date == day,
            )
        )
        return (await self.db.scalars(query)).all()

    async def stock(self):
        query = (
            select(Inventory, Ingredient)
            .join(Ingredient, Ingredient.ingredient_id == Inventory.ingredient_id)
            .where(
                Inventory.restaurant_id == self.restaurant_id,
                Ingredient.restaurant_id == self.restaurant_id,
            )
        )
        return (await self.db.execute(query)).all()

    async def prep_today(self, today):
        query = (
            select(PrepSchedule, BatchRecipe.name)
            .options(lazyload(PrepSchedule.batch_recipe))
            .join(
                BatchRecipe, BatchRecipe.batch_recipe_id == PrepSchedule.batch_recipe_id
            )
            .where(
                PrepSchedule.restaurant_id == self.restaurant_id,
                BatchRecipe.restaurant_id == self.restaurant_id,
                PrepSchedule.prep_date == today,
            )
            .order_by(PrepSchedule.prep_id)
        )
        return (await self.db.execute(query)).all()

    async def recipe_count(self):
        return await self.db.scalar(
            select(func.count())
            .select_from(Recipe)
            .where(Recipe.restaurant_id == self.restaurant_id)
        )

    async def batch_count(self):
        return await self.db.scalar(
            select(func.count())
            .select_from(BatchRecipe)
            .where(BatchRecipe.restaurant_id == self.restaurant_id)
        )

    async def scheduled_staff(self, today):
        start = datetime.combine(today, time.min)
        end = start + timedelta(days=1)
        query = (
            select(func.count(func.distinct(ScheduledShift.employee_id)))
            .join(Employee, Employee.employee_id == ScheduledShift.employee_id)
            .where(
                ScheduledShift.restaurant_id == self.restaurant_id,
                Employee.restaurant_id == self.restaurant_id,
                ScheduledShift.shift_start < end,
                ScheduledShift.shift_end > start,
            )
        )
        return await self.db.scalar(query)

    async def clocked_staff(self, today):
        start = datetime.combine(today, time.min)
        query = (
            select(func.count(func.distinct(ClockEvent.employee_id)))
            .join(Employee, Employee.employee_id == ClockEvent.employee_id)
            .where(
                ClockEvent.restaurant_id == self.restaurant_id,
                Employee.restaurant_id == self.restaurant_id,
                ClockEvent.clock_in >= start,
                ClockEvent.clock_in < start + timedelta(days=1),
                ClockEvent.clock_out.is_(None),
            )
        )
        return await self.db.scalar(query)

    async def deliveries_today(self, today):
        query = (
            select(PurchaseOrder, Supplier.name)
            .outerjoin(
                Supplier,
                and_(
                    Supplier.supplier_id == PurchaseOrder.supplier_id,
                    Supplier.restaurant_id == self.restaurant_id,
                ),
            )
            .where(
                PurchaseOrder.restaurant_id == self.restaurant_id,
                PurchaseOrder.expected_delivery_date == today,
                PurchaseOrder.status.in_(["pending", "confirmed", "in_transit"]),
                or_(
                    PurchaseOrder.supplier_id.is_(None),
                    Supplier.supplier_id.is_not(None),
                ),
            )
            .order_by(PurchaseOrder.order_id)
        )
        orders = (await self.db.execute(query)).all()
        item_query = (
            select(PurchaseOrderItem, Ingredient.name)
            .join(
                Ingredient, Ingredient.ingredient_id == PurchaseOrderItem.ingredient_id
            )
            .where(
                PurchaseOrderItem.restaurant_id == self.restaurant_id,
                Ingredient.restaurant_id == self.restaurant_id,
                PurchaseOrderItem.order_id.in_([po.order_id for po, _ in orders]),
            )
            .order_by(PurchaseOrderItem.order_item_id)
        )
        return orders, (await self.db.execute(item_query)).all()
