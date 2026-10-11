from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock
import httpx
import pytest
from sqlalchemy import event
from fastapi import FastAPI
from app.api.dependencies import get_current_user
from app.api.v1 import dashboard_routes, profit_analytic_routes, waste_analytics_routes
from app.db.session import get_db
from tests.reporting.conftest import DAY


@pytest.mark.asyncio
async def test_reporting_urls_contracts_and_no_write_paths(reporting_db):
    application = FastAPI()
    for module in [dashboard_routes, profit_analytic_routes, waste_analytics_routes]:
        application.include_router(module.router, prefix="/api/v1")

    async def database():
        yield reporting_db

    application.dependency_overrides[get_db] = database
    application.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        username="chef",
        restaurant_id=1,
        subscription_tier="full",
        employee_id=None,
        role_id=None,
    )
    statements = []

    def record_sql(connection, cursor, statement, parameters, context, many):
        statements.append(statement.strip().split()[0].upper())

    engine = reporting_db.bind.sync_engine
    event.listen(engine, "before_cursor_execute", record_sql)
    original_commit = reporting_db.commit
    reporting_db.commit = AsyncMock(
        side_effect=AssertionError("Reporting must not commit")
    )
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=application), base_url="http://test"
        ) as client:
            for path in [
                "/dashboard/daily_overview",
                "/dashboard/pro-overview",
                "/dashboard/quick-analytics",
                "/dashboard/live-operations",
                "/profit_analytics/get_sales",
                "/profit_analytics/dish_profitability",
            ]:
                response = await client.get("/api/v1" + path)
                assert response.status_code == 200, (path, response.text)
            params = dict(start_date=DAY.isoformat(), end_date=DAY.isoformat())
            costs = await client.get(
                "/api/v1/profit_analytics/ingredient_cost_trends", params=params
            )
            assert costs.status_code == 200 and costs.json()["total_cost"] == 70
            waste = await client.get("/api/v1/waste_analytics/summary", params=params)
            assert waste.status_code == 200 and waste.json()["total_waste_cost"] == 16
            invalid = dict(
                start_date=DAY.isoformat(),
                end_date=(DAY - timedelta(days=1)).isoformat(),
            )
            for path in [
                "/profit_analytics/ingredient_cost_trends",
                "/profit_analytics/dish_profitability",
                "/waste_analytics/summary",
            ]:
                assert (
                    await client.get("/api/v1" + path, params=invalid)
                ).status_code == 400
            assert (
                await client.get(
                    "/api/v1/profit_analytics/ingredient_cost_trends",
                    params={**params, "granularity": "monthly"},
                )
            ).status_code == 400
            assert (
                await client.get(
                    "/api/v1/dashboard/quick-analytics", params={"days": 0}
                )
            ).status_code == 422
        assert set(statements) <= {"BEGIN", "SELECT", "SAVEPOINT", "RELEASE"}
        assert (
            not reporting_db.new and not reporting_db.dirty and not reporting_db.deleted
        )
        reporting_db.commit.assert_not_called()
    finally:
        reporting_db.commit = original_commit
        event.remove(engine, "before_cursor_execute", record_sql)


def test_superseded_services_are_deleted_and_reporting_has_no_mutations():
    for filename in [
        "dashboard_service.py",
        "profit_analytics_service.py",
        "waste_analytics_service.py",
    ]:
        assert not Path("app/services", filename).exists()
    for filename in Path("app/services/reporting").glob("*.py"):
        source = filename.read_text()
        assert (
            ".commit(" not in source
            and ".flush(" not in source
            and ".add(" not in source
        )
