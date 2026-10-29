"""Populated response contracts retain fractional forecasts through real routes."""

from datetime import datetime, time, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import event

from app.api.dependencies import get_current_user
from app.api.v1.sales_forecast_routes import router
from app.db.models.daily_forecast_accuracy_orm import DailyForecastAccuracy
from app.db.models.forecast_accuracy_orm import ForecastAccuracy
from app.db.models.forecast_breakdown_orm import ForecastBreakdown
from app.db.models.sales_orm import Sales
from app.db.session import get_db
from tests.reporting.conftest import DAY


def application(db, tier="full"):
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")

    async def database():
        yield db

    app.dependency_overrides[get_db] = database
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        username="chef",
        restaurant_id=1,
        subscription_tier=tier,
        employee_id=None,
        role_id=None,
    )
    return app


async def seed_fractional_forecasts(db):
    row = await db.get(ForecastBreakdown, 121)
    row.forecast_date = DAY
    row.forecasted_quantity = Decimal("3.125")
    accuracy = await db.get(DailyForecastAccuracy, 131)
    accuracy.forecast_date = DAY
    accuracy.predicted_quantity = Decimal("3.125")
    accuracy.actual_quantity = 4
    accuracy.forecast_error = Decimal("-0.875")
    accuracy.error_percentage = Decimal("21.88")
    db.add_all(
        [
            Sales(
                sale_id=141,
                restaurant_id=1,
                menu_item_id=11,
                quantity_sold=2,
                business_date=DAY,
                sale_timestamp=datetime.combine(DAY, time(12)),
                sales_channel="Walk-in",
            ),
            ForecastBreakdown(
                breakdown_id=142,
                restaurant_id=1,
                forecast_id=111,
                menu_item_id=12,
                forecast_date=DAY,
                forecasted_quantity=Decimal("0.25"),
            ),
            ForecastBreakdown(
                breakdown_id=143,
                restaurant_id=1,
                forecast_id=111,
                menu_item_id=11,
                forecast_date=DAY + timedelta(days=1),
                forecasted_quantity=Decimal("1.25"),
            ),
            ForecastBreakdown(
                breakdown_id=144,
                restaurant_id=2,
                forecast_id=112,
                menu_item_id=21,
                forecast_date=DAY,
                forecasted_quantity=Decimal("999.125"),
            ),
            ForecastAccuracy(
                accuracy_id=145,
                restaurant_id=1,
                forecast_id=111,
                menu_item_id=11,
                forecast_version=1,
                forecast_period_start=DAY,
                forecast_period_end=DAY + timedelta(days=1),
                predicted_quantity=3.125,
                actual_quantity=4,
                forecast_error=-0.875,
                error_percentage=21.88,
            ),
        ]
    )
    await db.commit()


@pytest.mark.asyncio
async def test_fractional_forecast_and_accuracy_routes_serialize_json_numbers_without_writes(
    reporting_db,
):
    await seed_fractional_forecasts(reporting_db)
    app = application(reporting_db)
    params = {
        "start_date": DAY.isoformat(),
        "end_date": (DAY + timedelta(days=1)).isoformat(),
    }
    verbs = []

    def capture(connection, cursor, statement, parameters, context, many):
        verbs.append(statement.strip().split()[0].upper())

    engine = reporting_db.bind.sync_engine
    event.listen(engine, "before_cursor_execute", capture)
    original_commit = reporting_db.commit
    reporting_db.commit = AsyncMock(
        side_effect=AssertionError("Read APIs must not commit")
    )
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test/api/v1/sales_forecast/",
        ) as client:
            table = await client.get("upcoming_forecast/table", params=params)
            assert table.status_code == 200
            assert {
                (row["date"], row["menu_item_id"]): row["forecasted_quantity"]
                for row in table.json()
            } == {
                (DAY.isoformat(), 11): 3.125,
                (DAY.isoformat(), 12): 0.25,
                ((DAY + timedelta(days=1)).isoformat(), 11): 1.25,
            }
            daily = await client.get("upcoming_forecast/totals", params=params)
            assert daily.status_code == 200
            assert daily.json()[0] == {
                "date": DAY.isoformat(),
                "forecasted_quantity": 3.375,
                "forecasted_revenue": 32.0,
            }
            total = await client.get(
                "upcoming_forecast/totals", params={**params, "mode": "total"}
            )
            assert total.status_code == 200 and total.json() == {
                "forecasted_quantity": 4.625,
                "forecasted_revenue": 44.5,
            }
            top = await client.get("upcoming_forecast/top_items", params=params)
            assert (
                top.status_code == 200 and top.json()[0]["forecasted_quantity"] == 4.375
            )
            chart = await client.get("accuracy-chart", params=params)
            assert chart.status_code == 200
            assert (
                chart.json()[0]["date"] == DAY.isoformat()
                and chart.json()[0]["forecast_error"] == -0.875
            )
            stored = await client.get("accuracy-table", params=params)
            assert stored.status_code == 200 and {
                row["source"] for row in stored.json()
            } == {"summary", "daily"}
            assert all(
                row["forecasted"] == 3.125 and row["forecast_error"] == -0.875
                for row in stored.json()
            )
            computed = await client.get("accuracy-computation", params=params)
            assert computed.status_code == 200
            rows = {(row["date"], row["menu_item_id"]): row for row in computed.json()}
            assert rows[(DAY.isoformat(), 11)]["forecasted"] == 3.125
            assert rows[(DAY.isoformat(), 11)]["actual"] == 4
            assert rows[(DAY.isoformat(), 11)]["error"] == 0.875
            assert rows[(DAY.isoformat(), 11)]["error_percentage"] == pytest.approx(
                21.875
            )
            assert (
                rows[((DAY + timedelta(days=1)).isoformat(), 11)]["error_percentage"]
                is None
            )
            assert not any(row["menu_item_id"] == 21 for row in computed.json())
        assert set(verbs) <= {"BEGIN", "SELECT", "SAVEPOINT", "RELEASE"}
        assert (
            not reporting_db.new and not reporting_db.dirty and not reporting_db.deleted
        )
        reporting_db.commit.assert_not_called()
    finally:
        reporting_db.commit = original_commit
        event.remove(engine, "before_cursor_execute", capture)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "tier, status",
    [("basic", 403), ("full", 200), ("pro", 200), ("master", 200), ("unknown", 403)],
)
async def test_full_sales_report_routes_use_injected_tier_and_keep_tenant_scoping(
    reporting_db, tier, status
):
    app = application(reporting_db, tier)
    params = {"start_date": DAY.isoformat(), "end_date": DAY.isoformat()}
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test/api/v1/sales_forecast/",
    ) as client:
        for path in [
            "sales_breakdown_pro",
            "sales_over_time_pro",
            "top_bottom_items_pro",
        ]:
            response = await client.get(path, params=params)
            assert response.status_code == status, (path, response.text)
            if status == 200:
                assert response.json()
                assert {row["menu_item_id"] for row in response.json()} <= {11, 12}
