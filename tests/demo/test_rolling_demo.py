from datetime import date, timedelta
from unittest.mock import patch
import json

import pytest
from sqlalchemy import insert, select, func

from app.db.session import Base
from app.demo.blueprint import (
    HISTORY_DAYS,
    MARKER_KEY,
    VERSION,
    sales_rows,
    validate_marker,
)
from app.demo.seed import seed_demo

DAY = date(2026, 10, 28)
TOKEN = "test-registration-proof"


def test_synthetic_sales_cover_a_rolling_year_without_future_business_dates():
    rows = list(sales_rows(DAY, 17, list(range(1, 7))))
    assert {r["restaurant_id"] for r in rows} == {17}
    assert min(r["business_date"] for r in rows) == DAY - timedelta(
        days=HISTORY_DAYS - 1
    )
    assert max(r["business_date"] for r in rows) == DAY
    assert len({r["business_date"] for r in rows}) == HISTORY_DAYS
    assert set(r["sales_channel"] for r in rows) == {"Dine in", "Takeaway"}
    assert all(r["quantity_sold"] > 0 for r in rows)
    assert rows == list(sales_rows(DAY, 17, list(range(1, 7))))


@pytest.mark.parametrize(
    "settings",
    [
        {},
        None,
        {MARKER_KEY: {"version": VERSION, "token": TOKEN, "enabled": False}},
        {MARKER_KEY: {"version": VERSION, "token": "someone-else", "enabled": True}},
    ],
)
def test_names_or_disabled_flags_cannot_authorize_a_refresh(settings):
    assert not validate_marker(settings, TOKEN)


async def tenant(db, tenant_id, demo=False):
    t = Base.metadata.tables
    await db.execute(
        insert(t["restaurants"]).values(
            restaurant_id=tenant_id,
            name="PrepIQ Full Demo" if demo else "Customer",
            timezone="America/Boise",
            subscription_tier="full",
            pos_mode="none",
            pos_connected=False,
            settings=(
                {MARKER_KEY: {"version": VERSION, "token": TOKEN, "enabled": True}}
                if demo
                else {}
            ),
        )
    )
    if demo:
        await db.execute(
            insert(t["roles"]).values(role_id=11, restaurant_id=tenant_id, name="Admin")
        )
        await db.execute(
            insert(t["employees"]).values(
                employee_id=12,
                restaurant_id=tenant_id,
                role_id=11,
                name="Demo Operator",
                username="fixture-demo",
                email="demo@example.test",
                password_hash="test-only",
            )
        )
    await db.commit()


@pytest.mark.asyncio
async def test_unregistered_tenant_is_rejected_before_any_deletes(db):
    await tenant(db, 1)
    with pytest.raises(ValueError, match="not the registered"):
        await seed_demo(db, 1, TOKEN, today=DAY)
    assert (
        await db.scalar(
            select(func.count()).select_from(Base.metadata.tables["restaurants"])
        )
        == 1
    )


@pytest.mark.asyncio
async def test_daily_refresh_keeps_credentials_and_other_tenants_and_moves_every_workflow(
    db,
):
    t = Base.metadata.tables
    await tenant(db, 1, True)
    await tenant(db, 2)
    await db.execute(
        insert(t["menu_items"]).values(restaurant_id=2, name="Customer menu", price=9)
    )
    await db.commit()
    with patch(
        "h2o.init",
        side_effect=AssertionError("Demo refresh must not start external training"),
    ):
        assert await seed_demo(db, 1, TOKEN, today=DAY)
        await db.commit()
        first_menu = await db.scalar(
            select(func.min(t["menu_items"].c.menu_item_id)).where(
                t["menu_items"].c.restaurant_id == 1
            )
        )
        assert not await seed_demo(db, 1, TOKEN, today=DAY)
        assert (
            await db.scalar(
                select(func.min(t["menu_items"].c.menu_item_id)).where(
                    t["menu_items"].c.restaurant_id == 1
                )
            )
            == first_menu
        )
        await db.commit()
        assert await seed_demo(db, 1, TOKEN, today=DAY + timedelta(days=1))
        await db.commit()
    assert (
        await db.scalar(
            select(t["employees"].c.username).where(t["employees"].c.employee_id == 12)
        )
        == "fixture-demo"
    )
    assert (
        await db.scalar(
            select(t["menu_items"].c.name).where(t["menu_items"].c.restaurant_id == 2)
        )
        == "Customer menu"
    )
    for table, column in [
        ("sales", "business_date"),
        ("inventory_usage_log", "business_date"),
        ("forecast_run_ledger", "run_date"),
        ("eod_run_ledger", "run_date"),
    ]:
        assert await db.scalar(
            select(func.max(t[table].c[column])).where(t[table].c.restaurant_id == 1)
        ) == DAY + timedelta(days=1)
    assert await db.scalar(
        select(func.min(t["inventory_lots"].c.spoilage_expected_date)).where(
            t["inventory_lots"].c.restaurant_id == 1,
            t["inventory_lots"].c.status == "available",
        )
    ) >= DAY + timedelta(days=2)
    assert await db.scalar(
        select(func.max(t["prep_schedule"].c.prep_date)).where(
            t["prep_schedule"].c.restaurant_id == 1
        )
    ) == DAY + timedelta(days=4)
    assert (
        await db.scalar(
            select(func.count())
            .select_from(t["daily_forecast_accuracy"])
            .where(t["daily_forecast_accuracy"].c.restaurant_id == 1)
        )
        > 0
    )
    assert (
        await db.scalar(
            select(t["eod_run_ledger"].c.finalized).where(
                t["eod_run_ledger"].c.restaurant_id == 1,
                t["eod_run_ledger"].c.run_date == DAY + timedelta(days=1),
            )
        )
        is True
    )


def test_registry_is_private_and_database_bound(tmp_path, monkeypatch):
    from app.demo import registry

    monkeypatch.setattr(registry, "REGISTRY", tmp_path / "private" / "registry.json")
    data = {"database": registry.fingerprint(), "tenants": []}
    registry.write_registry(data)
    assert registry.REGISTRY.stat().st_mode & 0o777 == 0o600
    assert registry.read_registry() == data
    registry.REGISTRY.write_text(json.dumps({**data, "database": "different"}))
    with pytest.raises(ValueError, match="different database"):
        registry.read_registry()


@pytest.mark.asyncio
async def test_seeded_queues_allow_cart_edits_and_completed_prep_replay(db):
    from decimal import Decimal
    from app.services.purchasing.order_service import PurchaseOrderService

    tables = Base.metadata.tables
    await tenant(db, 1, True)
    assert await seed_demo(db, 1, TOKEN, today=DAY)
    await db.commit()
    service = PurchaseOrderService(db, 1, "full", 12)
    queues = {
        status: await service.get_purchase_orders(status=status)
        for status in ["cart", "pending", "delivered"]
    }
    assert all(queues.values())
    assert {order["status"] for order in await service.get_purchase_orders()} <= {
        "cart",
        "pending",
        "delivered",
    }
    draft = next(
        order for order in queues["cart"] if order["notes"] == "Synthetic demo draft"
    )
    assert draft["items"] == []
    assert all(order["expected_delivery_date"] >= DAY for order in queues["pending"])
    assert all(order["actual_delivery_date"] <= DAY for order in queues["delivered"])
    offer = (
        (
            await db.execute(
                select(tables["ingredient_supplier"]).where(
                    tables["ingredient_supplier"].c.restaurant_id == 1,
                    tables["ingredient_supplier"].c.supplier_id == draft["supplier_id"],
                )
            )
        )
        .mappings()
        .first()
    )
    created = await service.add_item_to_purchase_order(
        draft["order_id"],
        {
            "ingredient_id": offer.ingredient_id,
            "ingredient_supplier_id": offer.ingredient_supplier_id,
            "quantity_ordered": 2.5,
            "unit": offer.unit,
            "unit_price": float(offer.cost_per_unit),
            "pack_quantity": 5,
        },
    )
    updated = await service.update_purchase_order_item(
        draft["order_id"], created["order_item_id"], {"quantity_ordered": 1.25}
    )
    assert updated["quantity_ordered"] == 1.25
    detail = await service.get_purchase_order_detail(draft["order_id"])
    assert detail["status"] == "cart"
    assert detail["items"][0]["ingredient_id"] == offer.ingredient_id
    assert detail["items"][0]["quantity_ordered"] == 1.25
    assert detail["total_order_price"] == float(Decimal("1.25") * offer.cost_per_unit)

    # Completed history is replay-safe production, not a legacy row that errors
    # or reconsumes raw materials when the operator opens and saves it again.
    from app.services.prep.schedule_service import PrepScheduleService

    completed = (
        (
            await db.execute(
                select(tables["prep_schedule"])
                .where(
                    tables["prep_schedule"].c.restaurant_id == 1,
                    tables["prep_schedule"].c.status == "completed",
                )
                .order_by(tables["prep_schedule"].c.prep_date.desc())
            )
        )
        .mappings()
        .first()
    )
    lot = (
        (
            await db.execute(
                select(tables["inventory_lots"]).where(
                    tables["inventory_lots"].c.restaurant_id == 1,
                    tables["inventory_lots"].c.prep_id == completed.prep_id,
                )
            )
        )
        .mappings()
        .one()
    )
    assert lot.quantity == 0 and lot.total_received == 10

    async def physical_state():
        inventory = (
            await db.execute(
                select(
                    tables["inventory"].c.inventory_id,
                    tables["inventory"].c.quantity_on_hand,
                )
                .where(tables["inventory"].c.restaurant_id == 1)
                .order_by(tables["inventory"].c.inventory_id)
            )
        ).all()
        counts = [
            await db.scalar(
                select(func.count())
                .select_from(tables[name])
                .where(tables[name].c.restaurant_id == 1)
            )
            for name in ["inventory_lots", "inventory_usage_log"]
        ]
        return inventory, counts

    before = await physical_state()
    replay = await PrepScheduleService(db, 1, "full", 12).update_prep_schedule(
        completed.prep_id,
        status="completed",
        prep_time_minutes_actual=completed.prep_time_minutes_actual,
        prep_batch_count=completed.prep_batch_count,
    )
    assert replay["status"] == "completed"
    assert replay["inventory_update"]["message"] == "Production already finalized"
    assert replay["inventory_update"]["deducted_ingredients"] == []
    assert await physical_state() == before

    from app.services.purchasing.receiving_service import PurchaseOrderReceivingService

    historical = queues["delivered"][0]
    before = await physical_state()
    receipt = await PurchaseOrderReceivingService(
        db, 1, "full", 12
    ).receive_purchase_order(
        historical["order_id"],
        actual_delivery_date=historical["actual_delivery_date"],
        received_items=[
            {
                "order_item_id": item["order_item_id"],
                "quantity_received": item["quantity_received"],
            }
            for item in historical["items"]
        ],
    )
    assert receipt["receipt_mode"] == "already_received"
    assert receipt["newly_received_item_count"] == 0
    assert receipt["already_received_item_count"] == len(historical["items"])
    assert await physical_state() == before


@pytest.mark.asyncio
async def test_automatic_refresh_failure_rolls_back_replacement_rows_and_anchor(
    db, monkeypatch
):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from unittest.mock import AsyncMock
    from sqlalchemy.ext.asyncio import async_sessionmaker
    from app.demo import runner, seed
    from app.services.forecasting.pipeline import ForecastingEngine

    await tenant(db, 1, True)
    assert await seed_demo(db, 1, TOKEN, today=DAY)
    await db.commit()

    async def snapshot():
        # Core reads avoid an ORM identity map masking deleted/replaced rows.
        return {
            table.name: [
                dict(row)
                for row in (
                    await db.execute(
                        select(table)
                        .where(table.c.restaurant_id == 1)
                        .order_by(*table.primary_key.columns)
                    )
                ).mappings()
            ]
            for table in Base.metadata.sorted_tables
            if "restaurant_id" in table.c
        }

    before = await snapshot()
    await db.commit()

    class NextDay(datetime):
        @classmethod
        def now(cls, tz=None):
            value = datetime(2026, 10, 29, 1, tzinfo=ZoneInfo("America/Boise"))
            return value.astimezone(tz) if tz else value.replace(tzinfo=None)

    monkeypatch.setattr(seed, "datetime", NextDay)
    failure = AsyncMock(
        side_effect=RuntimeError("Injected forecast persistence failure")
    )
    monkeypatch.setattr(ForecastingEngine, "run_forecasting_pipeline", failure)
    monkeypatch.setattr(
        runner,
        "read_registry",
        lambda: {"tenants": [{"restaurant_id": 1, "token": TOKEN}]},
    )
    monkeypatch.setattr(
        runner, "AsyncSessionLocal", async_sessionmaker(db.bind, expire_on_commit=False)
    )
    await runner.refresh_demo_restaurants()
    failure.assert_awaited_once()
    assert await snapshot() == before
    assert (
        before["restaurants"][0]["settings"][MARKER_KEY]["anchor_date"]
        == DAY.isoformat()
    )
