from datetime import date, datetime, time, timedelta
import pytest
from sqlalchemy import text
from fastapi import HTTPException
from app.schemas.reporting.dashboard_dto import LiveOperationsOut, QuickAnalyticsOut
from app.services.reporting.dashboard_query_service import DashboardQueryService
from app.services.reporting.quick_analytics_service import QuickAnalyticsService
from app.services.reporting.live_operations_query_service import (
    LiveOperationsQueryService,
)
from app.db.models.sales_orm import Sales
from app.db.models.employees_orm import Employee
from app.db.models.scheduled_shifts_orm import ScheduledShift
from app.db.models.clock_events_orm import ClockEvent
from app.db.models.orders_orm import Order
from app.db.models.inventory_orm import Inventory
from tests.reporting.conftest import DAY


@pytest.mark.asyncio
async def test_basic_and_full_overview_use_real_fields_and_scoped_references(
    reporting_db,
):
    db = reporting_db
    today = date.today()
    db.add_all(
        [
            Sales(
                sale_id=94,
                restaurant_id=1,
                menu_item_id=11,
                quantity_sold=2,
                business_date=today,
                sale_timestamp=datetime.combine(today + timedelta(days=1), time(1)),
            ),
            Employee(
                employee_id=141,
                restaurant_id=1,
                name="Chef",
                username="chef",
                email="chef@test",
                password_hash="unused",
            ),
            Employee(
                employee_id=142,
                restaurant_id=2,
                name="Private chef",
                username="foreign",
                email="foreign@test",
                password_hash="unused",
            ),
            ScheduledShift(
                shift_id=151,
                restaurant_id=1,
                employee_id=141,
                shift_start=datetime.combine(today - timedelta(days=1), time(20)),
                shift_end=datetime.combine(today, time(4)),
            ),
            ScheduledShift(
                shift_id=152,
                restaurant_id=1,
                employee_id=142,
                shift_start=datetime.combine(today, time(8)),
                shift_end=datetime.combine(today, time(16)),
            ),
        ]
    )
    await db.commit()
    service = DashboardQueryService(db, 1)
    basic = await service.get_daily_overview_data()
    assert basic.forecasted_sales_today.forecasted_quantity == 3
    assert basic.forecasted_sales_today.forecasted_revenue == 30
    assert basic.top_5_items_today[0].name == "Burger"
    assert basic.accuracy_yesterday.accuracy_percent == 90
    full = await service.get_pro_daily_overview()
    assert full.inventory_summary.model_dump() == dict(
        total_ingredients=3,
        critical_stock=1,
        low_stock=1,
        healthy_stock=1,
        total_value=40,
    )
    assert {a.ingredient_name for a in full.inventory_alerts} == {"Tomato", "Garlic"}
    assert full.prep_tasks_today[0].batch_recipe_name == "Sauce"
    assert full.prep_tasks_today[0].scheduled_quantity == 10
    assert full.batch_recipe_summary.completed_today == 1
    assert full.batch_recipe_summary.avg_completion_rate == 100
    assert (
        full.staff_scheduled_today == 1
        and full.total_recipes == 1
        and full.active_menu_items == 2
    )
    burger = full.menu_performance_today[0]
    assert burger.sales_today == 2 and burger.revenue_today == 20
    assert burger.forecast_today == 3 and burger.variance == -33.33
    delivery = full.expected_deliveries_today[0]
    assert delivery.order_id == 50 and delivery.supplier_name == "Produce Co"
    assert delivery.total_items == 1 and delivery.items[0].ingredient_name == "Tomato"


@pytest.mark.asyncio
async def test_dashboard_stock_value_converts_units_and_excludes_unsupported(
    reporting_db,
):
    inventory = await reporting_db.get(Inventory, 11)
    inventory.unit = "g"
    inventory.quantity_on_hand = 5000
    await reporting_db.commit()
    result = await DashboardQueryService(reporting_db, 1).get_pro_daily_overview()
    assert result.inventory_summary.total_value == 40
    inventory.unit = "liter"
    await reporting_db.commit()
    result = await DashboardQueryService(reporting_db, 1).get_pro_daily_overview()
    assert result.inventory_summary.total_value == 0


class BusinessDay(date):
    @classmethod
    def today(cls):
        return DAY


@pytest.mark.asyncio
async def test_quick_analytics_business_dates_previous_window_and_empty(
    reporting_db, monkeypatch
):
    monkeypatch.setattr(
        "app.services.reporting.quick_analytics_service.date", BusinessDay
    )
    reporting_db.add(
        Sales(
            sale_id=94,
            restaurant_id=1,
            menu_item_id=11,
            quantity_sold=1,
            business_date=DAY - timedelta(days=1),
            sale_timestamp=datetime.combine(DAY, time(1)),
        )
    )
    await reporting_db.commit()
    service = QuickAnalyticsService(reporting_db, 1)
    report = QuickAnalyticsOut.model_validate(await service.get_quick_analytics(1))
    assert report.summary.total_sales == 23
    assert report.summary.total_orders == 3 and report.summary.total_customers == 3
    assert report.summary.avg_order_value == 7.67
    assert report.summary.wow_sales_change == 130
    assert report.daily_sales[0].date == DAY.isoformat()
    assert report.top_items[0].name == "Burger" and report.top_items[0].revenue == 20
    assert len(report.hourly_pattern) == 24
    assert sum(report.hourly_pattern) == 3
    empty = await QuickAnalyticsService(reporting_db, 999).get_quick_analytics()
    assert empty["summary"]["total_sales"] == 0 and len(empty["daily_sales"]) == 7
    assert empty["bottom_items"] == []
    with pytest.raises(HTTPException) as error:
        await service.get_quick_analytics(0)
    assert error.value.status_code == 400


@pytest.mark.asyncio
async def test_live_operations_scope_deliveries_and_database_failure_recovery(
    reporting_db,
):
    today = date.today()
    reporting_db.add_all(
        [
            Employee(
                employee_id=141,
                restaurant_id=1,
                name="Chef",
                username="chef",
                email="chef@test",
                password_hash="unused",
            ),
            Employee(
                employee_id=142,
                restaurant_id=2,
                name="Private chef",
                username="foreign",
                email="foreign@test",
                password_hash="unused",
            ),
            ClockEvent(
                clock_id=151,
                restaurant_id=1,
                employee_id=141,
                clock_in=datetime.combine(today, time(8)),
            ),
            ClockEvent(
                clock_id=152,
                restaurant_id=1,
                employee_id=142,
                clock_in=datetime.combine(today, time(8)),
            ),
            Order(
                order_id=161,
                restaurant_id=1,
                order_status="open",
                sales_channel="Takeaway",
            ),
            Order(order_id=162, restaurant_id=1, order_status="in_progress"),
            Order(order_id=163, restaurant_id=2, order_status="open"),
        ]
    )
    await reporting_db.commit()
    service = LiveOperationsQueryService(reporting_db, 1)
    result = LiveOperationsOut.model_validate(await service.get_live_operations())
    assert result.current_shift.clocked_in == 1
    assert result.order_flow.pending == 1 and result.order_flow.in_progress == 1
    assert {o.order_id for o in result.active_orders} == {161, 162}
    assert result.upcoming_deliveries[0].supplier == "Produce Co"

    async def failing_read():
        await reporting_db.execute(
            text("SELECT * FROM missing_reporting_contract_table")
        )

    assert await service._optional("missing source", failing_read, []) == []
    assert await reporting_db.scalar(text("SELECT 1")) == 1

    # An unexpected implementation error must be visible, not disguised as empty data.
    async def broken():
        raise ValueError("programming error")

    with pytest.raises(ValueError):
        await service._optional("broken", broken, [])


@pytest.mark.asyncio
async def test_empty_full_dashboard_is_valid(reporting_db):
    result = await DashboardQueryService(reporting_db, 999).get_pro_daily_overview()
    assert result.inventory_summary.total_ingredients == 0
    assert result.batch_recipe_summary.avg_completion_rate == 0
    assert result.accuracy_yesterday.accuracy_percent is None
    assert result.expected_deliveries_today == []


def test_quick_hourly_pattern_uses_observed_units_in_restaurant_timezone():
    from types import SimpleNamespace
    from datetime import date, datetime, timezone
    from app.services.reporting.quick_analytics import build_quick_analytics

    day = date(2026, 10, 28)
    sales = [
        SimpleNamespace(
            menu_item_id=1,
            quantity_sold=3,
            business_date=day,
            sale_timestamp=datetime(2026, 10, 28, 18, 30),
        ),
        SimpleNamespace(
            menu_item_id=1,
            quantity_sold=2,
            business_date=day,
            sale_timestamp=datetime(2026, 10, 28, 18, 50, tzinfo=timezone.utc),
        ),
    ]
    result = build_quick_analytics(
        sales,
        [],
        {1: SimpleNamespace(price=10, name="Demo bowl")},
        day,
        day,
        timezone_name="America/Boise",
    )
    assert len(result["hourly_pattern"]) == 24
    assert result["hourly_pattern"][12] == 5
    assert sum(result["hourly_pattern"]) == 5
    assert result["summary"]["total_sales"] == 50
