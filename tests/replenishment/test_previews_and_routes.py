"""Forecast source recovery and unchanged HTTP contracts with real persistence."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import func, select

from app.db.models.forecast_run_ledger_orm import ForecastRunLedger
from app.db.models.ingredients_orm import Ingredient
from app.db.models.purchase_orders_orm import PurchaseOrder
from app.db.models.restaurants_orm import Restaurant
from app.services.forecasting.snapshot import encode
from app.services.replenishment.preview_service import ReplenishmentPreviewService
from app.services.replenishment.stock_watch_service import StockWatchService
from tests.replenishment.conftest import DAY
from tests.replenishment.test_forecast_reads import snapshot
from tests.replenishment.test_recommendations import forecast


@pytest.fixture
def planning_clock(monkeypatch):
    class FixedDatetime(datetime):
        @classmethod
        def utcnow(cls):
            return cls(2026, 4, 20, 5)

        @classmethod
        def now(cls, tz=None):
            value = cls(2026, 4, 20, 5, tzinfo=timezone.utc)
            return value.astimezone(tz) if tz else value.replace(tzinfo=None)

    monkeypatch.setattr(
        "app.services.replenishment.preview_service.datetime", FixedDatetime
    )
    monkeypatch.setattr(
        "app.services.replenishment.stock_watch_service.datetime", FixedDatetime
    )


async def finalized(db, *, review=False):
    ledger = ForecastRunLedger(
        restaurant_id=1,
        run_date=DAY - timedelta(days=1),
        finalized=True,
        finished_at=datetime(2026, 4, 20, 4),
        result_snapshot=encode(snapshot(review=review)),
    )
    db.add(ledger)
    await db.commit()
    return ledger


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["empty", "database"])
async def test_fresh_failure_reuses_frozen_source_with_correct_origin_and_keeps_caller_changes(
    replenishment_db, planning_clock, monkeypatch, failure
):
    db = replenishment_db
    await finalized(db)
    ingredient = await db.get(Ingredient, 101)
    ingredient.name = "Caller change"
    await db.flush()
    calls = []

    class FreshPipeline:
        def __init__(self, *args):
            self.latest_material_plan = {}
            self.latest_menu_item_forecasts = {}

        async def run_forecasting_pipeline(self, **kwargs):
            calls.append(kwargs)
            ingredient = await db.get(Ingredient, 102)
            ingredient.name = "Failed forecast change"
            await db.flush()
            if failure == "database":
                # A real flush error leaves the session unusable until its savepoint rolls back.
                db.add(Restaurant(restaurant_id=1, name="Duplicate"))
                await db.flush()
            return {}

    monkeypatch.setattr(
        "app.services.forecasting.pipeline.ForecastingEngine", FreshPipeline
    )
    result = await ReplenishmentPreviewService(
        db, 1, "full"
    ).generate_purchase_order_suggestions(use_cached_forecast=False)
    assert calls[0]["commit"] is False
    assert calls[0]["forecast_date"] == DAY - timedelta(days=1)
    assert result["forecast_source"] == "cached"
    assert result["forecast_reused"] is True
    assert result["forecast_status"] == "degraded"
    assert result["forecast_run_date"] == DAY - timedelta(days=1)
    assert result["forecast_confidence_score"] == 0.8
    assert result["all_items"][0]["ingredient_name"] == "Caller change"
    if failure == "database":
        assert (await db.get(Ingredient, 102)).name == "Garlic"
    assert await db.scalar(select(func.count()).select_from(PurchaseOrder)) == 0
    await db.rollback()
    assert (await db.get(Ingredient, 101)).name == "Tomato"


@pytest.mark.asyncio
async def test_fresh_review_has_its_own_provenance_and_does_not_create_or_commit_carts(
    replenishment_db, planning_clock, monkeypatch
):
    db = replenishment_db
    await finalized(db)

    class FreshPipeline:
        def __init__(self, *args):
            self.latest_material_plan = {"review_required": True}
            self.latest_menu_item_forecasts = {}

        async def run_forecasting_pipeline(self, **kwargs):
            assert kwargs["commit"] is False
            ingredient = await db.get(Ingredient, 102)
            ingredient.name = "Uncommitted forecast work"
            await db.flush()
            return forecast()

    monkeypatch.setattr(
        "app.services.forecasting.pipeline.ForecastingEngine", FreshPipeline
    )
    result = await ReplenishmentPreviewService(
        db, 1, "full"
    ).generate_purchase_order_suggestions(use_cached_forecast=False)
    assert result["forecast_source"] == "fresh"
    assert result["forecast_source_type"] == "on_demand"
    assert result["forecast_reused"] is False
    assert result["forecast_status"] == "degraded"
    assert result["all_items"][0]["review_required"] is True
    assert result["all_items"][0]["explanation"]["review_required"] is True
    assert await db.scalar(select(func.count()).select_from(PurchaseOrder)) == 0
    await db.rollback()
    assert (await db.get(Ingredient, 102)).name == "Garlic"


@pytest.mark.asyncio
async def test_missing_and_nonfinalized_forecasts_report_failed_without_running_a_fresh_forecast(
    replenishment_db, planning_clock
):
    db = replenishment_db
    service = ReplenishmentPreviewService(db, 1, "full")
    assert (await service.generate_purchase_order_suggestions())[
        "forecast_status"
    ] == "failed"
    restaurant = await db.get(Restaurant, 1)
    restaurant.last_eod_run_date = DAY
    db.add(ForecastRunLedger(restaurant_id=1, run_date=DAY, finalized=False))
    await db.flush()
    result = await service.generate_purchase_order_suggestions()
    assert result["all_items"] == result["suggestions"] == []
    assert result["forecast_status"] == "failed"
    assert result["last_eod_run_date"] == DAY.isoformat()


@pytest.mark.asyncio
async def test_stale_finalized_source_preserves_quality_metadata(
    replenishment_db, planning_clock
):
    db = replenishment_db
    await finalized(db, review=True)
    restaurant = await db.get(Restaurant, 1)
    restaurant.last_eod_run_date = DAY
    db.add(ForecastRunLedger(restaurant_id=1, run_date=DAY, finalized=False))
    await db.flush()
    result = await ReplenishmentPreviewService(
        db, 1, "full"
    ).generate_purchase_order_suggestions()
    assert result["forecast_stale"] is True
    assert result["forecast_status"] == "degraded"
    assert result["forecast_confidence_score"] == 0.8
    assert result["forecast_version"] == 2
    assert result["all_items"][0]["review_required"] is True


@pytest.mark.asyncio
async def test_stock_watch_uses_restaurant_business_date_and_disables_alert_writes(
    replenishment_db, planning_clock, monkeypatch
):
    db = replenishment_db
    await finalized(db)
    restaurant = await db.get(Restaurant, 1)
    restaurant.timezone = "America/Boise"
    await db.flush()
    from app.services.replenishment.engine import ReorderForecastEngine

    original = ReorderForecastEngine.build_reorder_decision
    calls = []

    async def decision(self, **kwargs):
        calls.append(kwargs)
        return await original(self, **kwargs)

    monkeypatch.setattr(ReorderForecastEngine, "build_reorder_decision", decision)
    rows = await StockWatchService(db, 1, "full").get_ingredients_with_stock_levels()
    assert calls[0]["as_of_date"] == DAY - timedelta(days=1)
    assert calls[0]["manage_alerts"] is False
    assert {row["ingredient_id"] for row in rows} == {101, 102}
    from app.db.models.alerts_orm import Alert

    assert await db.scalar(select(func.count()).select_from(Alert)) == 0


@pytest.mark.asyncio
async def test_existing_http_urls_inject_focused_owners_and_validate_horizon(
    replenishment_db, planning_clock
):
    from app.api.dependencies import get_current_user
    from app.db.session import get_db
    from app.api.v1.inventory_routes import router

    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    db = replenishment_db
    await finalized(db)

    async def database():
        yield db

    app.dependency_overrides[get_db] = database
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        restaurant_id=1,
        subscription_tier="full",
        employee_id=None,
        username="chef",
        role_id=None,
    )
    root = "/api/v1/inventory"
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        result = await client.post(root + "/purchase_orders/generate-suggestions")
        assert result.status_code == 200, result.text
        data = result.json()
        assert data["suggestions"][0]["items"] == data["all_items"]
        assert data["all_items"][0]["ingredient_id"] == 101
        assert (
            await client.post(
                root + "/purchase_orders/generate-suggestions",
                params={"horizon_days": 0},
            )
        ).status_code == 422
        assert (await client.get(root + "/last-eod-date")).json()[
            "last_eod_run_date"
        ] == (DAY - timedelta(days=1)).isoformat()
        stock = await client.get(root + "/ingredients/stock-levels")
        assert stock.status_code == 200, stock.text
        assert {row["ingredient_id"] for row in stock.json()} == {101, 102}
        empty = await client.post(
            root + "/purchase_orders/create-from-suggestions", json={"suggestions": []}
        )
        assert empty.status_code == 400
        # The HTTP DTO accepts the existing flat item contract; internal grouping stays supported.
        created = await client.post(
            root + "/purchase_orders/create-from-suggestions",
            json={"suggestions": data["all_items"], "notes": "Reviewed"},
        )
        assert created.status_code == 200, created.text
        assert len(created.json()) == 1

        bad = {
            **data["all_items"][0],
            "ingredient_id": 103,
            "ingredient_supplier_id": 203,
            "supplier_id": 302,
        }
        rejected = await client.post(
            root + "/purchase_orders/create-from-suggestions",
            json={
                "suggestions": [data["all_items"][0], bad],
            },
        )
        assert rejected.status_code == 400
        assert await db.scalar(select(func.count()).select_from(PurchaseOrder)) == 1
