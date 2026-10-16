from datetime import datetime
from unittest.mock import AsyncMock
import pytest
from sqlalchemy import select, func
from app.db.models.orders_orm import Order
from app.db.models.sales_orm import Sales
from app.db.models.restaurants_orm import Restaurant
from app.schemas.integrations.pos_dto import POSItemMappingCreate
from app.services.integrations.sync_service import POSSyncService


def normalized(external_id="sq1", item="item1", name="Burger", qty=2):
    return {
        "external_id": external_id,
        "order_timestamp": "2026-04-20T01:00:00Z",
        "metadata": {"provider": "square"},
        "sales_channel": "Delivery",
        "subtotal": 20,
        "tax": 2,
        "discount": 0,
        "total": 22,
        "items": [
            {"external_item_id": item, "name": name, "quantity": qty, "unit_price": 10}
        ],
    }


def service(db):
    return POSSyncService(db, 1, "basic", None)


class Provider:
    def __init__(self, pages):
        self.pages = pages
        self.fetch_orders = AsyncMock(side_effect=pages)

    def transform_order(self, order):
        return normalized(**order)


@pytest.mark.asyncio
async def test_ingestion_missing_identity_unmapped_and_replay(sales_db):
    svc = service(sales_db)
    assert (await svc.ingest_provider_order({}))["reason"] == "missing_external_id"
    assert (await svc.ingest_provider_order(normalized(name="zzzz", item="unknown")))[
        "reason"
    ] == "no_mappable_items"
    assert (await svc.mapping_service.get_unmapped_items("square"))["count"] == 1
    assert await sales_db.scalar(select(func.count()).select_from(Order)) == 0
    result = await svc.ingest_provider_order(normalized())
    assert result["status"] == "ingested"
    assert (await svc.ingest_provider_order(normalized()))["status"] == "duplicate"
    assert await sales_db.scalar(select(func.count()).select_from(Sales)) == 1


@pytest.mark.asyncio
async def test_partially_mapped_order_waits_for_review(sales_db):
    svc = service(sales_db)
    data = normalized()
    data["items"].append(
        {"external_item_id": "unknown", "name": "zzzz", "quantity": 1, "unit_price": 3}
    )
    result = await svc.ingest_provider_order(data)
    assert result["reason"] == "unmapped_items"
    assert await sales_db.scalar(select(func.count()).select_from(Sales)) == 0
    await svc.mapping_service.create_mapping(
        POSItemMappingCreate(
            external_item_id="unknown",
            pos_provider="square",
            menu_item_id=12,
            mapping_status="manual",
        )
    )
    assert (await svc.ingest_provider_order(data))["items_synced"] == 2
    assert await sales_db.scalar(select(func.count()).select_from(Sales)) == 2


@pytest.mark.asyncio
async def test_sync_recovers_after_real_constraint_failure(sales_db, monkeypatch):
    svc = service(sales_db)
    provider = Provider(
        [
            {
                "orders": [
                    {"external_id": "fail", "name": "zzzz", "item": "new", "qty": 1},
                    {"external_id": "good"},
                ],
                "cursor": None,
            }
        ]
    )
    # A database NOT NULL violation on a mapped order rolls back that order and its mappings.
    original = svc.ingestion.sales.sales_repo.create_many

    async def fail_one(rows):
        if (
            await sales_db.scalar(
                select(Order.external_id).order_by(Order.order_id.desc()).limit(1)
            )
            == "fail"
        ):
            rows[0]["sale_timestamp"] = None
        return await original(rows)

    monkeypatch.setattr(svc.ingestion.sales.sales_repo, "create_many", fail_one)
    # Use mappable name for the failing order so persistence really reaches the DB.
    provider.pages[0]["orders"][0]["name"] = "Fries"
    monkeypatch.setattr(
        "app.services.integrations.sync_service.provider_for_restaurant",
        lambda *args: provider,
    )
    summary = await svc.sync_orders(datetime(2026, 4, 19), datetime(2026, 4, 21))
    assert (
        summary.status,
        summary.total_orders_ingested,
        summary.total_orders_failed,
    ) == ("partial", 1, 1)
    assert (await sales_db.scalars(select(Order.external_id))).all() == ["good"]
    assert (await sales_db.get(Restaurant, 1)).pos_last_sync is None
    assert (await svc.mapping_service.list_mappings()).total == 1


@pytest.mark.asyncio
async def test_sync_success_checkpoint_and_duplicate_replay(sales_db, monkeypatch):
    svc = service(sales_db)
    provider = Provider(
        [
            {"orders": [{"external_id": "sq1"}], "cursor": "next"},
            {"orders": [{"external_id": "sq2"}], "cursor": None},
        ]
    )
    monkeypatch.setattr(
        "app.services.integrations.sync_service.provider_for_restaurant",
        lambda *args: provider,
    )
    start, end = datetime(2026, 4, 19), datetime(2026, 4, 21)
    summary = await svc.sync_orders(start, end)
    assert summary.status == "success" and summary.total_orders_ingested == 2
    assert (await sales_db.get(Restaurant, 1)).pos_last_sync == end
    provider.fetch_orders = AsyncMock(
        return_value={
            "orders": [{"external_id": "sq1"}, {"external_id": "sq2"}],
            "cursor": None,
        }
    )
    summary = await svc.sync_orders(start, end)
    assert summary.duplicate_orders == 2 and summary.total_orders_ingested == 0
    assert await sales_db.scalar(select(func.count()).select_from(Sales)) == 2


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "pages,max_pages,reason",
    [
        ([RuntimeError("provider failed")], 1, "provider failed"),
        (
            [{"orders": [{"external_id": "sq1"}], "cursor": "more"}],
            1,
            "pagination_limit_reached",
        ),
    ],
)
async def test_fetch_failures_and_truncation_keep_checkpoint(
    sales_db, monkeypatch, pages, max_pages, reason
):
    provider = Provider(pages)
    monkeypatch.setattr(
        "app.services.integrations.sync_service.provider_for_restaurant",
        lambda *args: provider,
    )
    summary = await service(sales_db).sync_orders(
        datetime(2026, 4, 19), datetime(2026, 4, 21), max_pages
    )
    assert summary.status in {"failed", "partial"}
    assert summary.failed_orders[0].reason == reason
    assert (await sales_db.get(Restaurant, 1)).pos_last_sync is None


@pytest.mark.asyncio
async def test_disconnected_and_invalid_sync_ranges(sales_db, monkeypatch):
    svc = service(sales_db)
    with pytest.raises(ValueError):
        await svc.sync_orders(datetime(2026, 4, 21), datetime(2026, 4, 19))
    with pytest.raises(ValueError):
        await svc.sync_orders(max_pages=0)
    restaurant = await sales_db.get(Restaurant, 1)
    restaurant.pos_connected = False
    await sales_db.flush()
    with pytest.raises(ValueError):
        await svc.sync_orders()
    with pytest.raises(ValueError):
        await svc.ingest_provider_order(normalized())
