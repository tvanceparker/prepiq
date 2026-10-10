from datetime import datetime, timezone, date
from unittest.mock import AsyncMock
import pytest
from sqlalchemy import select, func
from app.db.models.orders_orm import Order
from app.db.models.order_items_orm import OrderItem
from app.db.models.order_item_modifiers_orm import OrderItemModifier
from app.db.models.sales_orm import Sales
from app.schemas.order_dto import OrderCreate, OrderItemCreate, ModifierCreate
from app.services.sales.order_ingestion_service import OrderIngestionService
from app.services.order_service import OrderService


def order(external_id="sq1", item=11):
    return OrderCreate(
        external_id=external_id,
        restaurant_id=2,
        sales_channel="Delivery",
        subtotal=20,
        tax=2,
        total=22,
        items=[
            OrderItemCreate(
                menu_item_id=item,
                quantity=2,
                unit_price=10,
                modifiers=[ModifierCreate(mod_type="add", quantity=1, note="Extra")],
            )
        ],
    )


def service(db, tier="basic", tenant=1):
    return OrderIngestionService(db, tenant, tier, None)


@pytest.mark.asyncio
async def test_ingestion_order_items_modifiers_sales_and_replay(sales_db):
    svc = service(sales_db)
    result = await svc.ingest_order(
        order(), datetime(2026, 4, 20, 1, tzinfo=timezone.utc), "square"
    )
    assert (result["status"], result["items_synced"], result["deduction_state"]) == (
        "ingested",
        1,
        "pending",
    )
    replay = await svc.ingest_order(order(), datetime(2026, 4, 20, 1), "square")
    assert replay["status"] == "duplicate" and replay["order_id"] == result["order_id"]
    assert (await svc.find_duplicate("absent")) is None
    saved = (await sales_db.scalars(select(Order))).one()
    assert saved.restaurant_id == 1 and saved.order_timestamp == datetime(
        2026, 4, 20, 1
    )
    assert saved.order_metadata == {"provider": "square", "sales_recorded": True}
    assert await sales_db.scalar(select(func.count()).select_from(OrderItem)) == 1
    assert (
        await sales_db.scalar(select(func.count()).select_from(OrderItemModifier)) == 1
    )
    sale = (await sales_db.scalars(select(Sales))).one()
    assert sale.quantity_sold == 2 and sale.business_date == date(2026, 4, 19)
    assert (
        await svc.sales.record_order_sales(
            saved.order_id, order().items, datetime.utcnow()
        )
        == []
    )


@pytest.mark.asyncio
async def test_same_external_id_is_tenant_scoped(sales_db):
    first = await service(sales_db).ingest_order(
        order(), datetime(2026, 4, 20, 12), "square"
    )
    second = await service(sales_db, tenant=2).ingest_order(
        order(item=21), datetime(2026, 4, 20, 12), "square"
    )
    assert first["order_id"] != second["order_id"]
    assert await sales_db.scalar(select(func.count()).select_from(Sales)) == 2


@pytest.mark.asyncio
async def test_ingestion_failure_rolls_back_order_and_recovers(sales_db, monkeypatch):
    svc = service(sales_db)
    original = svc.sales.sales_repo.create_many

    async def failure(rows):
        await original(rows)
        raise RuntimeError("insert failed")

    monkeypatch.setattr(svc.sales.sales_repo, "create_many", failure)
    with pytest.raises(RuntimeError):
        await svc.ingest_order(order(), datetime.utcnow(), "square")
    for model in (Order, OrderItem, OrderItemModifier, Sales):
        assert await sales_db.scalar(select(func.count()).select_from(model)) == 0
    monkeypatch.setattr(svc.sales.sales_repo, "create_many", original)
    assert (await svc.ingest_order(order(), datetime.utcnow(), "square"))[
        "status"
    ] == "ingested"
    await sales_db.rollback()
    assert await sales_db.scalar(select(func.count()).select_from(Order)) == 0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "change",
    [
        {"items": []},
        {"total": -1},
        {"items": [OrderItemCreate(menu_item_id=21, quantity=2, unit_price=10)]},
        {"items": [OrderItemCreate(menu_item_id=11, quantity=0, unit_price=10)]},
        {
            "items": [
                OrderItemCreate(menu_item_id=11, quantity=2, unit_price=float("nan"))
            ]
        },
    ],
)
async def test_invalid_order_rolls_back(sales_db, change):
    with pytest.raises(ValueError):
        await service(sales_db).create_order(order().model_copy(update=change))
    assert await sales_db.scalar(select(func.count()).select_from(Order)) == 0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "tier,result,expected",
    [
        ("basic", {"failures": []}, "pending"),
        ("full", {"failures": []}, "succeeded"),
        ("pro", {"skipped": True}, "skipped"),
        ("master", {"failures": ["no stock"]}, "failed"),
        ("full", RuntimeError("allocation failed"), "failed"),
    ],
)
async def test_deduction_modes_and_failure_state(sales_db, tier, result, expected):
    svc = service(sales_db, tier)
    svc.inventory.is_real_time_enabled = AsyncMock(return_value=True)
    svc.inventory.deduct_for_menu_items = AsyncMock(
        side_effect=result if isinstance(result, Exception) else None,
        return_value=result if isinstance(result, dict) else None,
    )
    summary = await svc.ingest_order(order(), datetime(2026, 4, 20, 12), "square")
    assert summary["deduction_state"] == expected
    assert (
        await sales_db.scalars(select(Order.inventory_deduction_state))
    ).one() == expected
    assert await sales_db.scalar(select(func.count()).select_from(Sales)) == 1
    if tier == "basic":
        svc.inventory.is_real_time_enabled.assert_not_awaited()
    else:
        assert svc.inventory.deduct_for_menu_items.await_args.kwargs[
            "business_date"
        ] == date(2026, 4, 20)


@pytest.mark.asyncio
async def test_native_creation_and_completion_share_sales_owner(sales_db, monkeypatch):
    svc = OrderService(sales_db, 1, "basic", None)
    monkeypatch.setattr("app.services.order_service.manager.send_message", AsyncMock())
    created = await svc.create_order(order(external_id=None))
    assert await sales_db.scalar(select(func.count()).select_from(Sales)) == 0
    await svc.complete_order(created["order_id"])
    await svc.complete_order(created["order_id"])
    assert await sales_db.scalar(select(func.count()).select_from(Sales)) == 1
    assert (await sales_db.scalars(select(Order.order_status))).one() == "completed"
    with pytest.raises(ValueError):
        await svc.complete_order(999)
    # Native completion after POS ingestion also respects the sales marker.
    imported = await service(sales_db).ingest_order(
        order(), datetime.utcnow(), "square"
    )
    await svc.complete_order(imported["order_id"])
    assert await sales_db.scalar(select(func.count()).select_from(Sales)) == 2
