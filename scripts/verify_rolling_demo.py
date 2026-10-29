"""Exercise real read APIs for the locally enrolled demo, without running server lifespan jobs."""

import asyncio
from datetime import datetime, timedelta
import json
from pathlib import Path
import sys
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")


async def main():
    import httpx
    from main import app
    from app.demo.registry import read_registry
    from app.db.session import async_engine

    tenant = next(item for item in read_registry()["tenants"] if item["tier"] == "full")
    today = datetime.now(ZoneInfo("America/Boise")).date()
    past = f"start_date={today-timedelta(days=30)}&end_date={today}"
    future = f"start_date={today}&end_date={today+timedelta(days=14)}"
    paths = [
        "/auth/me",
        "/dashboard/daily_overview",
        "/dashboard/pro-overview",
        "/dashboard/quick-analytics",
        "/sales_forecast/forecast_state",
        f"/sales_forecast/upcoming_forecast/table?{future}",
        f"/sales_forecast/accuracy-chart?{past}",
        f"/sales_forecast/accuracy-table?{past}",
        f"/sales_forecast/accuracy-computation?{past}",
        f"/sales_forecast/sales_breakdown?{past}",
        f"/sales_forecast/sales_over_time?{past}",
        f"/sales_forecast/sales_breakdown_pro?{past}",
        f"/sales_forecast/patterns/sales_over_time_by_item?{past}",
        f"/sales_forecast/patterns/heatmap_data?{past}",
        f"/sales_forecast/patterns/weekday_avg?{past}",
        f"/sales_forecast/patterns/channel_breakdown?{past}",
        f"/sales_forecast/sales_explorer/table?{past}",
        f"/profit_analytics/ingredient_cost_trends?{past}",
        f"/profit_analytics/dish_profitability?{past}",
        f"/waste_analytics/summary?{past}",
        "/inventory/view",
        "/inventory/ingredients/stock-levels",
        "/inventory/purchase_orders",
        "/inventory/purchase_orders?status=cart",
        "/inventory/purchase_orders?status=delivered",
        "/inventory/purchase_orders?status=pending",
        f"/inventory/stock_movements?{past}",
        "/inventory/suppliers",
        "/menu/get_menu_items",
        "/menu/recipes_with_ingredients",
        "/prep/view_batch_recipes",
        "/prep/schedule",
        "/prep/logs",
        "/prep/waste-logs",
        "/prep/recommendations",
        "/eod/summary",
        "/alerts/get_all",
        "/settings/restaurant_settings",
        "/settings/account-info",
        "/admin/tenant_info",
        "/admin/employees",
    ]
    results = []
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://demo.local/api/v1/",
        ) as client:
            login = await client.post(
                "auth/login",
                data={"username": tenant["username"], "password": tenant["password"]},
            )
            login.raise_for_status()
            client.headers["Authorization"] = f"Bearer {login.json()['access_token']}"
            for path in paths:
                response = await client.get(path.lstrip("/"))
                try:
                    body = response.json()
                except ValueError:
                    body = None
                result = {
                    "path": path,
                    "status": response.status_code,
                    "rows": len(body) if isinstance(body, list) else None,
                    "keys": sorted(body) if isinstance(body, dict) else None,
                }
                if response.status_code == 200 and isinstance(body, list) and not body:
                    raise AssertionError(f"Demo report unexpectedly empty: {path}")
                if (
                    path == "/settings/restaurant_settings"
                    and response.status_code == 200
                ):
                    assert "token" not in body["settings"]["prepiq_rolling_demo"]
                if path == "/dashboard/quick-analytics" and response.status_code == 200:
                    assert sum(body["hourly_pattern"]) > 0
                results.append(result)
                print(json.dumps(result))
        Path("/tmp/prepiq-demo-api-review.json").write_text(
            json.dumps(results, indent=2)
        )
        if any(item["status"] != 200 for item in results):
            raise SystemExit(1)
    finally:
        await async_engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
