from datetime import timedelta, date
from collections import defaultdict
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from sqlalchemy import and_
from app.services.forecasting.metrics import mape
from decimal import Decimal
from app.repositories.sales_repo import SalesRepository
from app.repositories.menu_items_repo import MenuItemRepository
from app.repositories.forecast_breakdown_repo import ForecastBreakdownRepository
from app.repositories.daily_forecast_accuracy_repo import DailyForecastAccuracyRepository
from app.repositories.inventory_repo import InventoryRepository
from app.repositories.ingredients_repo import IngredientRepository
from app.repositories.batch_recipes_repo import BatchRecipeRepository
from app.repositories.alerts_repo import AlertRepository
from app.repositories.clock_events_repo import ClockEventRepository
from app.repositories.orders_repo import OrdersRepository
from app.utils.logger_helpers import log_method
from app.core.logging import logger
from app.schemas.dashboard_dto import (
    DailyOverviewOut,
    ProDailyOverviewOut, DeliveryItemOut, ExpectedDeliveryOut
)
from app.db.models.purchase_orders_orm import PurchaseOrder

class DashboardService:
    def __init__(self, db: AsyncSession, restaurant_id: int, subscription_tier: str, employee_id: int):
        self.db = db
        self.restaurant_id = restaurant_id
        self.subscription_tier = subscription_tier
        self.employee_id = employee_id
        self.sales_repo = SalesRepository(db, restaurant_id)
        self.menu_repo = MenuItemRepository(db, restaurant_id)
        self.forecast_breakdown_repo = ForecastBreakdownRepository(db, restaurant_id)
        self.daily_accuracy_repo = DailyForecastAccuracyRepository(db,restaurant_id)
        self.inventory_repo = InventoryRepository(db, restaurant_id)
        self.ingredients_repo = IngredientRepository(db, restaurant_id)
        self.batch_recipes_repo = BatchRecipeRepository(db, restaurant_id)
        self.alerts_repo = AlertRepository(db, restaurant_id)
        self.clock_event_repo = ClockEventRepository(db, restaurant_id)
        self.orders_repo = OrdersRepository(db, restaurant_id)



    @log_method()
    async def get_live_operations(self):
        """
        Provide real-time operational snapshot required by LiveOperationsOut.
        Uses available repositories where possible; fills safe defaults otherwise.
        """
        try:
            today = date.today()

            # Current shift: count currently clocked-in employees (scheduled/on_break not tracked here)
            try:
                clocked_in = await self.clock_event_repo.get_clocked_in_employees(today)
                current_shift = {
                    "clocked_in": len(clocked_in),
                    "scheduled": 0,
                    "on_break": 0,
                }
            except Exception as e:
                logger.warning(f"Clock events unavailable: {e}", exc_info=True)
                current_shift = {"clocked_in": 0, "scheduled": 0, "on_break": 0}

            # Order flow: derive basic counts from orders table
            pending = in_progress = ready = completed_today = 0
            avg_prep_time = 0.0
            try:
                # Active orders
                active_orders = await self.orders_repo.get_active_orders()
                # Count by status for basic buckets
                for o in active_orders:
                    if getattr(o, "order_status", "open") == "in_progress":
                        in_progress += 1
                    else:
                        pending += 1
                # Completed today (simple filter on timestamp and status if present)
                # Note: If 'completed' status doesn't exist, this stays 0.
                # A richer repo method can refine this later.
            except Exception as e:
                logger.warning(f"Orders unavailable for flow: {e}", exc_info=True)
                active_orders = []

            order_flow = {
                "pending": pending,
                "in_progress": in_progress,
                "ready": ready,
                "completed_today": completed_today,
                "avg_prep_time": avg_prep_time,
            }

            # Today's pace vs forecast (placeholders unless forecasting is queried here)
            todays_pace = {
                "current_sales": 0.0,
                "forecast_sales": 0.0,
                "percentage": 0.0,
                "pace_vs_forecast": "on_track",
            }

            # Active orders list (minimal representation)
            active_orders_out = []
            try:
                for o in active_orders:
                    active_orders_out.append({
                        "order_id": int(o.order_id),
                        "table": getattr(o, "sales_channel", "") or "",
                        "items": 0,  # could be enriched by counting order_items
                        "time_elapsed": 0,
                        "status": getattr(o, "order_status", "open"),
                        "server": "",
                    })
            except Exception as e:
                logger.warning(f"Could not format active orders: {e}", exc_info=True)

            # Kitchen status (no direct signals yet; provide safe defaults)
            kitchen_status = {"grill": "normal", "fryer": "normal", "salad": "normal", "dessert": "normal"}

            # Upcoming deliveries (reuse purchase orders expected today)
            upcoming_deliveries = []
            try:
                stmt = (
                    select(PurchaseOrder)
                    .where(
                        and_(
                            PurchaseOrder.restaurant_id == self.restaurant_id,
                            PurchaseOrder.expected_delivery_date == today,
                            PurchaseOrder.status.in_(["pending", "confirmed", "in_transit"]),
                        )
                    )
                )
                res = await self.db.execute(stmt)
                for po in res.scalars().all():
                    supplier = getattr(getattr(po, "supplier", None), "supplier_name", None) or "Unknown"
                    eta = po.expected_delivery_date.isoformat() if getattr(po, "expected_delivery_date", None) else ""
                    # If items not eager-loaded, present a generic summary
                    items_str = "order items"
                    upcoming_deliveries.append({"supplier": supplier, "eta": eta, "items": items_str})
            except Exception as e:
                logger.warning(f"Upcoming deliveries unavailable: {e}", exc_info=True)

            return {
                "current_shift": current_shift,
                "order_flow": order_flow,
                "todays_pace": todays_pace,
                "active_orders": active_orders_out,
                "kitchen_status": kitchen_status,
                "upcoming_deliveries": upcoming_deliveries,
            }
        except Exception as e:
            logger.error(f"Error in get_live_operations: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail="Failed to fetch live operations")

    @log_method()
    async def get_quick_analytics(self, days: int = 7):
        """
        Return a lightweight analytics snapshot for the last N days.
        Computes revenue via MenuItem price * Sales.quantity_sold.
        Provides WoW deltas comparing the same length prior window.
        """
        try:
            end_date = date.today()
            start_date = end_date - timedelta(days=days - 1)

            # Current window sales
            sales = await self.sales_repo.get_sales_by_date_range(start_date, end_date)

            # Build a price cache to avoid repeated DB hits
            price_cache = {}
            async def get_price(mid: int) -> float:
                if mid in price_cache:
                    return price_cache[mid]
                mi = await self.menu_repo.get_by_id(mid)
                price = float(mi.price) if mi and mi.price is not None else 0.0
                price_cache[mid] = price
                return price

            # Aggregate by day and by item
            from collections import defaultdict
            daily = defaultdict(lambda: {"sales": 0.0, "orders": 0, "customers": 0})
            per_item = defaultdict(lambda: {"units": 0, "revenue": 0.0, "name": ""})

            for s in sales:
                d = s.sale_timestamp.date()
                qty = int(s.quantity_sold or 0)
                price = await get_price(int(s.menu_item_id))
                rev = qty * price
                daily[d]["sales"] += rev
                # Approximate orders and customers as quantity sold when order granularity not present
                daily[d]["orders"] += qty
                daily[d]["customers"] += qty

                # Per-item aggregation
                per_item[int(s.menu_item_id)]["units"] += qty
                per_item[int(s.menu_item_id)]["revenue"] += rev
                if not per_item[int(s.menu_item_id)]["name"]:
                    mi = await self.menu_repo.get_by_id(int(s.menu_item_id))
                    per_item[int(s.menu_item_id)]["name"] = getattr(mi, "name", f"Item {s.menu_item_id}")

            # Compose daily series for the window
            daily_sales = []
            cur = start_date
            total_sales = 0.0
            total_orders = 0
            total_customers = 0
            while cur <= end_date:
                day_data = daily.get(cur, {"sales": 0.0, "orders": 0, "customers": 0})
                daily_sales.append({
                    "date": cur.isoformat(),
                    "sales": round(day_data["sales"], 2),
                    "orders": int(day_data["orders"]),
                    "customers": int(day_data["customers"]),
                })
                total_sales += day_data["sales"]
                total_orders += day_data["orders"]
                total_customers += day_data["customers"]
                cur += timedelta(days=1)

            avg_order_value = (total_sales / total_orders) if total_orders > 0 else 0.0

            # WoW deltas: previous window of equal length
            prev_end = start_date - timedelta(days=1)
            prev_start = prev_end - timedelta(days=days - 1)
            prev_sales_rows = await self.sales_repo.get_sales_by_date_range(prev_start, prev_end)
            prev_total_sales = 0.0
            prev_total_orders = 0
            prev_total_customers = 0
            for s in prev_sales_rows:
                qty = int(s.quantity_sold or 0)
                price = await get_price(int(s.menu_item_id))
                prev_total_sales += qty * price
                prev_total_orders += qty
                prev_total_customers += qty

            def pct_change(cur_val: float, prev_val: float) -> float:
                if prev_val == 0:
                    return 100.0 if cur_val > 0 else 0.0
                return (cur_val - prev_val) / prev_val * 100.0

            wow_sales_change = pct_change(total_sales, prev_total_sales)
            wow_orders_change = pct_change(float(total_orders), float(prev_total_orders))
            wow_customers_change = pct_change(float(total_customers), float(prev_total_customers))
            wow_avg_change = pct_change(avg_order_value, (prev_total_sales / prev_total_orders) if prev_total_orders > 0 else 0.0)

            # Top/Bottom items by units (use revenue as secondary sort)
            items_sorted = sorted(
                per_item.values(), key=lambda x: (x["units"], x["revenue"]), reverse=True
            )
            def to_perf(it):
                return {
                    "name": it["name"],
                    "units": int(it["units"]),
                    "revenue": round(it["revenue"], 2),
                    "trend": "neutral",
                    "change": 0.0,
                }
            top_items = list(map(to_perf, items_sorted[:5]))
            bottom_items = list(map(to_perf, list(reversed(items_sorted))[:5])) if items_sorted else []

            # Hourly pattern placeholder (can be filled from sales timestamps later)
            hourly_pattern = [0] * 24

            return {
                "summary": {
                    "total_sales": round(total_sales, 2),
                    "total_orders": int(total_orders),
                    "avg_order_value": round(avg_order_value, 2),
                    "total_customers": int(total_customers),
                    "wow_sales_change": round(wow_sales_change, 2),
                    "wow_orders_change": round(wow_orders_change, 2),
                    "wow_avg_change": round(wow_avg_change, 2),
                    "wow_customers_change": round(wow_customers_change, 2),
                },
                "daily_sales": daily_sales,
                "top_items": top_items,
                "bottom_items": bottom_items,
                "hourly_pattern": hourly_pattern,
            }
        except Exception as e:
            logger.error(f"Error in get_quick_analytics: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail="Failed to fetch quick analytics")

    async def get_daily_overview_data(self):
        # Return the basic overview for all tiers to ensure a valid response.
        # Full-tier dashboards use a separate /pro-overview endpoint for compatibility.
        data = await self._get_basic_overview()
        return DailyOverviewOut(**data)

    @log_method("Get basic overview")
    async def _get_basic_overview(self):
        return {
            "forecasted_sales_today": await self._get_forecasted_sales_basic(),
            "top_5_items_today": await self._get_top_forecasted_items_basic(),
            "accuracy_yesterday": await self._get_yesterday_accuracy_basic()
        }

    @log_method("Get Forecasted Sales (Basic)")
    async def _get_forecasted_sales_basic(self):
        today = date.today()
        forecast_rows = await self.forecast_breakdown_repo.get_forecasts_by_date(today)

        total_quantity = 0
        total_revenue = Decimal("0.00")

        for row in forecast_rows:
            menu_item = await self.menu_repo.get_by_id(row.menu_item_id)
            if menu_item:
                total_quantity += row.forecasted_quantity
                price = Decimal(str(menu_item.price))
                total_revenue += Decimal(row.forecasted_quantity) * price

        return {
            "forecasted_quantity": total_quantity,
            "forecasted_revenue": float(round(total_revenue, 2))  # convert Decimal to float for JSON serialization
        }

    @log_method("Get Top Forecasted Items (Basic)")
    async def _get_top_forecasted_items_basic(self):
        today = date.today()
        forecast_rows = await self.forecast_breakdown_repo.get_forecasts_by_date(today)

        item_quantities = defaultdict(int)

        for row in forecast_rows:
            item_quantities[row.menu_item_id] += row.forecasted_quantity

        # Sort by quantity descending
        sorted_items = sorted(item_quantities.items(), key=lambda x: x[1], reverse=True)

        results = []
        for menu_item_id, quantity in sorted_items:
            if len(results) >= 6:
                break

            item = await self.menu_repo.get_by_id(menu_item_id)
            if item and item.restaurant_id == self.restaurant_id and getattr(item, "is_active", True):
                results.append({
                    "menu_item_id": menu_item_id,
                    "name": item.name,
                    "forecasted_quantity": quantity,
                })

        return results

    @log_method("Get Yesterday Accuracy (Basic)")
    async def _get_yesterday_accuracy_basic(self):


        yesterday = date.today() - timedelta(days=1)
        accuracy_entries = await self.daily_accuracy_repo.get_by_date(yesterday)

        if not accuracy_entries:
            return {
                "accuracy_percent": None,
                "note": "No forecast accuracy data available"
            }

        mape_values = []
        for row in accuracy_entries:
            mape_value = mape(row.predicted_quantity, row.actual_quantity)
            mape_values.append(mape_value)

        avg_mape = sum(mape_values) / len(mape_values)
        accuracy_percent = round(max(0.0, 100 - avg_mape), 2)

        note = "Accurate" if accuracy_percent >= 85 else "Needs Improvement"

        return {
            "accuracy_percent": accuracy_percent,
            "note": note
        }











    @log_method()
    async def get_pro_daily_overview(self) -> ProDailyOverviewOut:
        """
        Comprehensive daily overview for Full tier with:
        - Basic metrics
        - Inventory summary & alerts
        - Prep schedule & task completion
        - Menu performance (forecast vs actuals)
        - Expected deliveries today
        """
        try:
            today = date.today()
            logger.info(f"Fetching Full daily overview for restaurant {self.restaurant_id} on {today}")

            # Get basic overview data
            basic_data = await self._get_basic_overview()
            logger.info("Basic overview data retrieved successfully")

            # ===== INVENTORY SUMMARY & ALERTS =====
            all_inventory = await self.inventory_repo.get_all()

            critical_stock = []
            low_stock = []
            healthy_stock = []
            total_value = 0.0

            for inv in all_inventory:
                ingredient = await self.ingredients_repo.get_by_id(inv.ingredient_id)
                if not ingredient:
                    continue

                item_value = float(inv.quantity_available or 0) * float(ingredient.cost_per_unit or 0)
                total_value += item_value

                stock_item = {
                    "ingredient_id": inv.ingredient_id,
                    "ingredient_name": ingredient.ingredient_name,
                    "quantity_available": float(inv.quantity_available or 0),
                    "par_level": float(inv.par_level or 0),
                    "unit": ingredient.unit,
                    "value": item_value
                }

                if inv.quantity_available <= (inv.par_level * 0.25):
                    critical_stock.append(stock_item)
                elif inv.quantity_available <= inv.par_level:
                    low_stock.append(stock_item)
                else:
                    healthy_stock.append(stock_item)

            inventory_summary = {
                "critical_count": len(critical_stock),
                "low_count": len(low_stock),
                "healthy_count": len(healthy_stock),
                "total_value": total_value,
                "critical_items": critical_stock[:5],  # Top 5
                "low_items": low_stock[:5]
            }

            # Get alerts
            all_alerts = await self.alerts_repo.get_all()
            active_alerts = [
                {
                    "alert_id": alert.alert_id,
                    "alert_type": alert.alert_type,
                    "message": alert.message,
                    "severity": alert.severity,
                    "created_at": alert.created_at.isoformat() if alert.created_at else None
                }
                for alert in all_alerts
                if not alert.is_resolved
            ]

            # ===== PREP SCHEDULE & TASK COMPLETION =====
            batch_recipes = await self.batch_recipes_repo.get_all()

            prep_tasks = []
            total_tasks = len(batch_recipes)

            for recipe in batch_recipes:
                prep_tasks.append({
                    "batch_recipe_id": recipe.batch_recipe_id,
                    "batch_name": recipe.batch_name,
                    "is_completed": False,  # TODO: Track prep completion
                    "target_quantity": float(recipe.target_quantity or 0),
                    "unit": recipe.unit
                })

            prep_schedule = {
                "total_tasks": total_tasks,
                "completed_tasks": 0,  # TODO: Count completed tasks
                "completion_rate": 0,  # TODO: Calculate completion rate
                "tasks": prep_tasks
            }

            # ===== MENU PERFORMANCE (Forecast vs Actuals) =====
            # Get today's forecast breakdown
            forecast_items = await self.forecast_breakdown_repo.get_by_date(today)

            # Get today's actual sales
            actual_sales = await self.sales_repo.get_by_date(today)

            # Build actual sales by menu item
            actual_by_item = {}
            for sale in actual_sales:
                menu_item_id = sale.menu_item_id
                actual_by_item[menu_item_id] = actual_by_item.get(menu_item_id, 0) + (sale.quantity or 0)

            menu_performance = []
            for forecast in forecast_items:
                menu_item = await self.menu_repo.get_by_id(forecast.menu_item_id)
                if not menu_item:
                    continue

                forecasted_qty = float(forecast.predicted_quantity or 0)
                actual_qty = float(actual_by_item.get(forecast.menu_item_id, 0))
                variance = actual_qty - forecasted_qty
                variance_pct = (variance / forecasted_qty * 100) if forecasted_qty > 0 else 0

                menu_performance.append({
                    "menu_item_id": forecast.menu_item_id,
                    "item_name": menu_item.item_name,
                    "forecasted_quantity": forecasted_qty,
                    "actual_quantity": actual_qty,
                    "variance": variance,
                    "variance_percent": variance_pct
                })

            # ===== EXPECTED DELIVERIES TODAY =====
            stmt = (
                select(PurchaseOrder)
                .options(selectinload(PurchaseOrder.supplier))
                .options(selectinload(PurchaseOrder.purchase_order_items))
                .where(
                    and_(
                        PurchaseOrder.restaurant_id == self.restaurant_id,
                        PurchaseOrder.expected_delivery_date == today,
                        PurchaseOrder.status.in_(["pending", "confirmed", "in_transit"])
                    )
                )
            )
            result = await self.db.execute(stmt)
            orders = result.scalars().all()

            expected_deliveries = []
            for order in orders:
                # Build delivery items
                delivery_items = []
                for item in order.purchase_order_items:
                    ingredient = await self.ingredients_repo.get_by_id(item.ingredient_id)
                    if ingredient:
                        delivery_items.append(DeliveryItemOut(
                            ingredient_name=ingredient.ingredient_name,
                            quantity_ordered=float(item.quantity_ordered or 0),
                            unit=ingredient.unit
                        ))

                expected_deliveries.append(ExpectedDeliveryOut(
                    order_id=order.purchase_order_id,
                    supplier_name=order.supplier.supplier_name if order.supplier else "Unknown",
                    expected_delivery_date=order.expected_delivery_date.isoformat() if order.expected_delivery_date else None,
                    order_date=order.order_date.isoformat() if order.order_date else None,
                    status=order.status or "pending",
                    total_items=len(delivery_items),
                    total_order_price=float(order.total_order_price or 0),
                    items=delivery_items
                ))

            logger.info(f"Full overview compiled successfully: {len(expected_deliveries)} expected deliveries")

            return ProDailyOverviewOut(
                **basic_data,
                inventory_summary=inventory_summary,
                active_alerts=active_alerts,
                prep_schedule=prep_schedule,
                menu_performance=menu_performance,
                expected_deliveries_today=expected_deliveries
            )

        except Exception as e:
            logger.error(f"Error in get_pro_daily_overview: {e}", exc_info=True)
            raise HTTPException(
                status_code=500,
                detail=f"Failed to fetch Full daily overview: {str(e)}"
            )
