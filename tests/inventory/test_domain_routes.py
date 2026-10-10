"""HTTP contracts exercise actual extracted owners through dependency injection."""
from datetime import date
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from tests.domain_fixtures import db
from tests.purchasing.helpers import item
from app.api.v1 import inventory_routes, purchasing_routes
from app.api.dependencies import (get_supplier_service, get_purchase_order_service,
    get_purchase_order_receiving_service, get_inventory_query_service,
    get_inventory_adjustment_service, get_inventory_discrepancy_service)
from app.services.purchasing.supplier_service import SupplierService
from app.services.purchasing.order_service import PurchaseOrderService
from app.services.purchasing.receiving_service import PurchaseOrderReceivingService
from app.services.inventory.query_service import InventoryQueryService
from app.services.inventory.adjustment_service import InventoryAdjustmentService
from app.services.inventory.discrepancy_service import InventoryDiscrepancyService


def override_service(service):
    def dependency():
        return service
    return dependency


@pytest.mark.asyncio
async def test_purchasing_receipt_and_stock_http_flow_preserves_urls(db):
    app = FastAPI()
    app.include_router(inventory_routes.router, prefix="/api/v1")
    app.include_router(purchasing_routes.router, prefix="/api/v1")
    for dependency, cls in [(get_supplier_service, SupplierService),
        (get_purchase_order_service, PurchaseOrderService),
        (get_purchase_order_receiving_service, PurchaseOrderReceivingService),
        (get_inventory_query_service, InventoryQueryService),
        (get_inventory_adjustment_service, InventoryAdjustmentService),
        (get_inventory_discrepancy_service, InventoryDiscrepancyService)]:
        service = cls(db, 1, "full", 7)
        app.dependency_overrides[dependency] = override_service(service)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        root = "/api/v1/inventory"
        created = await client.post(root + "/purchase_orders", json={
            "supplier_id": 301, "expected_delivery_date": None, "items": [item()]})
        assert created.status_code == 200
        order_id = created.json()["order_id"]
        submitted = await client.patch(f"{root}/purchase_orders/{order_id}/status", params={"status": "pending"})
        assert submitted.status_code == 200
        receipt = await client.post(f"{root}/purchase_orders/{order_id}/receive", json={"actual_delivery_date": date.today().isoformat()})
        assert receipt.status_code == 200
        assert receipt.json()["newly_received_item_count"] == 1
        replay = await client.post(f"{root}/purchase_orders/{order_id}/receive", json={})
        assert replay.status_code == 200
        assert replay.json()["receipt_mode"] == "already_received"
        rows = await client.get(root + "/view")
        assert rows.status_code == 200
        inventory_id = rows.json()[0]["inventory_id"]
        assert rows.json()[0]["quantity_on_hand"] == 4
        for path in ["/ingredient_names", f"/details/{inventory_id}", "/adjustments",
                     "/deduction-discrepancies", "/ingredients/101/suppliers", "/ingredient-suppliers", "/suppliers"]:
            assert (await client.get(root + path)).status_code == 200, path
        assert (await client.get(root + "/lot-info/999")).status_code == 404
        invalid = await client.post(root + "/create-supplier", json={"name": "Attack", "restaurant_id": 2})
        assert invalid.status_code == 400
        supplier = await client.post(root + "/create-supplier", json={"name": "Another"})
        assert supplier.status_code == 200


def test_every_previous_inventory_url_is_registered_once():
    from collections import Counter
    from main import app
    from tests.inventory.route_contracts import INVENTORY_ROUTE_CONTRACTS
    routes = Counter((method, route.path) for route in app.routes for method in getattr(route, "methods", []))
    for key in INVENTORY_ROUTE_CONTRACTS:
        assert routes[key] == 1, key
