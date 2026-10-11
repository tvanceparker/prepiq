import ast
import json
from pathlib import Path
from types import SimpleNamespace
import httpx
import pytest
from fastapi import FastAPI
from app.api.dependencies import get_current_user
from app.db.session import get_db
from app.api.v1 import (
    dashboard_routes,
    sales_forecast_routes,
    pos_mappings_routes,
    settings_routes,
    admin_routes,
)


def route_contract(source):
    result = []
    for node in ast.parse(source).body:
        if not isinstance(node, ast.AsyncFunctionDef):
            continue
        for dec in node.decorator_list:
            if (
                isinstance(dec, ast.Call)
                and isinstance(dec.func, ast.Attribute)
                and isinstance(dec.func.value, ast.Name)
                and dec.func.value.id == "router"
            ):
                result.append(
                    {
                        "method": dec.func.attr.upper(),
                        "path": dec.args[0].value,
                        "response_model": next(
                            (
                                ast.unparse(k.value)
                                for k in dec.keywords
                                if k.arg == "response_model"
                            ),
                            None,
                        ),
                        "status_code": next(
                            (
                                ast.unparse(k.value)
                                for k in dec.keywords
                                if k.arg == "status_code"
                            ),
                            None,
                        ),
                    }
                )
    return result


def test_existing_route_contracts_and_removed_writers():
    baseline = json.loads(Path(__file__).with_name("route_contracts.json").read_text())
    for domain, expected in baseline.items():
        assert route_contract(Path(f"app/api/v1/{domain}.py").read_text()) == expected
    # This boundary is implemented now, so prevent future route/repository shortcuts.
    for module in [pos_mappings_routes]:
        assert "app.repositories" not in Path(module.__file__).read_text()
    from app.services.reporting.dashboard_query_service import DashboardQueryService
    from app.services.forecasting.query_service import ForecastQueryService
    from app.services.restaurant.settings_service import RestaurantSettingsService
    from app.services.identity.role_administration_service import RoleAdministrationService

    assert not hasattr(DashboardQueryService, "upload_sales_data")
    assert not hasattr(ForecastQueryService, "create_sale")
    assert not Path("app/services/sales_forecast_service.py").exists()
    assert not hasattr(RestaurantSettingsService, "update_pos_mode_settings")
    assert not hasattr(RoleAdministrationService, "check_sales_data_quality")
    for package in ["sales", "integrations"]:
        for path in Path(f"app/services/{package}").glob("*.py"):
            assert ".commit(" not in path.read_text()


@pytest.mark.asyncio
async def test_existing_sales_and_mapping_urls_use_domain_owners(sales_db):
    app = FastAPI()
    for module in [
        dashboard_routes,
        sales_forecast_routes,
        pos_mappings_routes,
        settings_routes,
        admin_routes,
    ]:
        app.include_router(module.router, prefix="/api/v1")

    async def database():
        yield sales_db

    app.dependency_overrides[get_db] = database
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        username="chef",
        restaurant_id=1,
        subscription_tier="basic",
        employee_id=None,
        role_id=None,
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        created = await client.post(
            "/api/v1/sales_forecast/sales",
            json={
                "menu_item_id": 11,
                "quantity_sold": 2,
                "sales_channel": "Delivery",
                "sale_timestamp": "2026-04-20T12:00:00",
            },
        )
        assert created.status_code == 200, created.text
        sale_id = created.json()["data"]["sale_id"]
        updated = await client.patch(
            f"/api/v1/sales_forecast/sales/{sale_id}", json={"quantity_sold": 5}
        )
        assert (
            updated.status_code == 200 and updated.json()["data"]["quantity_sold"] == 5
        )
        assert (
            await client.patch(
                f"/api/v1/sales_forecast/sales/{sale_id}", json={"menu_item_id": 21}
            )
        ).status_code == 400
        assert (
            await client.get(
                "/api/v1/sales_forecast/sales_explorer/table",
                params={"start_date": "2026-04-19", "end_date": "2026-04-22"},
            )
        ).status_code == 200
        imported = await client.post(
            "/api/v1/dashboard/upload-sales-manual",
            json={
                "sale_date": "2026-04-21",
                "entries": [
                    {"menu_item_id": 11, "quantity_sold": 3, "sales_channel": "Walk-in"}
                ],
            },
        )
        assert imported.status_code == 200 and imported.json()["inserted_rows"] == 1
        assert (
            await client.post(
                "/api/v1/dashboard/upload-sales-manual",
                json={
                    "sale_date": "2026-04-21",
                    "entries": [
                        {
                            "menu_item_id": 11,
                            "quantity_sold": 3,
                            "sales_channel": "Walk-in",
                        }
                    ],
                },
            )
        ).status_code == 409
        assert (
            await client.get(
                "/api/v1/dashboard/sales-exist", params={"sale_date": "2026-04-21"}
            )
        ).json()["conflicts"] == {"Walk-in": 1}
        template = await client.get("/api/v1/dashboard/sales-upload-template")
        assert template.status_code == 200 and template.content.startswith(b"PK")
        mapping = await client.post(
            "/api/v1/pos/mappings",
            json={
                "external_item_id": "sq1",
                "pos_provider": "square",
                "menu_item_id": 11,
                "mapping_status": "manual",
            },
        )
        assert mapping.status_code == 200, mapping.text
        assert (await client.get("/api/v1/pos/mappings")).json()[
            "manual_mapped_count"
        ] == 1
        assert (await client.get("/api/v1/settings/pos/mode")).status_code == 200
        assert (await client.get("/api/v1/settings/pos/sync-status")).json()[
            "provider"
        ] == "square"


@pytest.mark.asyncio
async def test_mapping_routes_still_require_authentication():
    app = FastAPI()
    app.include_router(pos_mappings_routes.router, prefix="/api/v1")
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        assert (await client.get("/api/v1/pos/mappings")).status_code == 401
