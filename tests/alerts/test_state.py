import pytest
from fastapi import HTTPException
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from app.db.models.alerts_orm import Alert
from app.db.models.employees_orm import Employee
from app.db.models.activity_logs_orm import ActivityLog
from app.db.models.eod_run_ledger_orm import EODRunLedger
from app.services.alerts.state_service import AlertStateService
from app.services.eod.query_service import EODQueryService
from datetime import date
from tests.alerts.helpers import alert, discrepancy


@pytest.mark.asyncio
async def test_creation_normalizes_defaults_validates_employee_and_caller_owns_commit(
    sales_db,
):
    db = sales_db
    db.add_all(
        [
            Employee(
                employee_id=i,
                restaurant_id=tenant,
                name="Person",
                email=f"{i}@test",
                username=str(i),
                password_hash="test",
            )
            for i, tenant in [(7, 1), (8, 2)]
        ]
    )
    await db.commit()
    service = AlertStateService(db, 1)
    created = await service.create_alert(
        "Custom:Notice", "Message", "critical", employee_id=7
    )
    assert created["severity"] == "urgent"
    assert created["role"] == "system" and created["employee_id"] == 7
    assert created["status"] == "Active" and not created["is_acknowledged"]
    for employee_id in [8, 999]:
        with pytest.raises(HTTPException) as failure:
            await service.create_alert(
                "Custom", "Message", "info", employee_id=employee_id
            )
        assert failure.value.status_code == 400
    with pytest.raises(IntegrityError):
        await service.create_alert("Custom", None, "info")
    assert await service.get_active_alert_count() == 1
    await db.rollback()
    assert await service.get_all_alerts() == []


@pytest.mark.asyncio
async def test_reads_scope_paginate_and_keep_acknowledged_in_feed_but_out_of_badge(
    sales_db,
):
    db = sales_db
    service = AlertStateService(db, 1)
    await alert(db, tenant=2)
    await alert(db, status="Resolved")
    first = await alert(db)
    acknowledged = await alert(db, status="Acknowledged", severity="high")
    assert await service.get_active_alert_count() == 1
    active = await service.get_active_alerts()
    assert {row["alert_id"] for row in active} == {
        first.alert_id,
        acknowledged.alert_id,
    }
    assert {row["severity"] for row in active} == {"warning", "urgent"}
    assert len(await service.get_all_alerts()) == 3
    assert len(await service.get_all_alerts(skip=1, limit=1)) == 1
    assert len(await service.get_active_alerts(skip=1, limit=1)) == 1
    assert await service.acknowledge_alert(999) is None
    foreign = (await db.scalars(select(Alert).where(Alert.restaurant_id == 2))).one()
    assert await service.resolve_alert(foreign.alert_id) is None
    assert foreign.status == "Active"


@pytest.mark.asyncio
async def test_linked_transitions_are_atomic_terminal_and_idempotent(sales_db):
    db = sales_db
    row = await alert(db, "Inventory:DeductionFailed", meta={"ingredient_id": 101})
    linked = await discrepancy(db, row.alert_id)
    duplicate = await discrepancy(db, row.alert_id)
    foreign = await discrepancy(db, row.alert_id, tenant=2)
    await db.commit()
    service = AlertStateService(db, 1)
    result = await service.acknowledge_alert(row.alert_id)
    assert result["status"] == linked.status == duplicate.status == "Acknowledged"
    assert linked.is_acknowledged and foreign.status == "Active"
    await service.acknowledge_alert(row.alert_id)
    assert await db.scalar(select(func.count()).select_from(ActivityLog)) == 1
    result = await service.resolve_alert(row.alert_id)
    resolved_at = result["date_resolved"]
    assert linked.status == duplicate.status == "Resolved"
    assert linked.date_resolved == resolved_at
    assert (await service.acknowledge_alert(row.alert_id))["status"] == "Resolved"
    assert (await service.resolve_alert(row.alert_id))["date_resolved"] == resolved_at
    assert await db.scalar(select(func.count()).select_from(ActivityLog)) == 2
    await db.rollback()
    await db.refresh(row)
    await db.refresh(linked)
    assert row.status == linked.status == "Active"
    assert await db.scalar(select(func.count()).select_from(ActivityLog)) == 0


@pytest.mark.asyncio
async def test_lifecycle_failure_rolls_back_and_activity_failure_is_isolated(
    sales_db, monkeypatch
):
    db = sales_db
    row = await alert(db, "Inventory:DeductionFailed")
    linked = await discrepancy(db, row.alert_id)
    await db.commit()
    service = AlertStateService(db, 1)
    original = service.discrepancy_state.transition_for_alert

    async def fail(*args):
        await original(*args)
        raise RuntimeError("Injected lifecycle failure")

    monkeypatch.setattr(service.discrepancy_state, "transition_for_alert", fail)
    with pytest.raises(RuntimeError):
        await service.resolve_alert(row.alert_id)
    await db.refresh(row)
    await db.refresh(linked)
    assert row.status == linked.status == "Active"
    monkeypatch.setattr(service.discrepancy_state, "transition_for_alert", original)

    async def audit_failure(_):
        db.add(Alert(restaurant_id=1, message="Invalid"))
        await db.flush()

    monkeypatch.setattr(service.activity_repo, "create", audit_failure)
    assert (await service.resolve_alert(row.alert_id))["status"] == "Resolved"
    assert linked.status == "Resolved"
    assert await db.scalar(select(func.count()).select_from(Alert)) == 1
    await db.commit()


@pytest.mark.asyncio
async def test_refresh_and_bulk_low_stock_resolution_do_not_reopen_or_cross_tenants(
    sales_db,
):
    db = sales_db
    service = AlertStateService(db, 1)
    first = await alert(
        db, "LowStock", meta={"ingredient_id": 101}, status="Acknowledged"
    )
    second = await alert(db, "LowStock", meta={"ingredient_id": 101})
    unrelated = await alert(db, "LowStock", meta={"ingredient_id": 102})
    foreign = await alert(db, "LowStock", tenant=2, meta={"ingredient_id": 101})
    updated = await service.refresh_open_alert(
        first.alert_id,
        message="Refreshed",
        meta={"ingredient_id": 101, "current_stock": 2},
        severity="critical",
    )
    assert updated["severity"] == "urgent" and updated["status"] == "Acknowledged"
    assert await service.resolve_low_stock_alerts(101) == 2
    assert first.date_resolved and second.date_resolved
    assert unrelated.status == foreign.status == "Active"
    assert await service.resolve_low_stock_alerts(101) == 0
    assert (
        await service.refresh_open_alert(first.alert_id, message="Again", meta={})
        is None
    )
    assert await service.refresh_open_alert(999, message="Again", meta={}) is None
    legacy = await alert(db, status="Resolved")
    assert (await service.resolve_alert(legacy.alert_id))["date_resolved"] is not None


@pytest.mark.asyncio
async def test_alert_resolution_removes_linked_repair_from_eod_summary(sales_db):
    db = sales_db
    day = date(2026, 3, 3)
    db.add(EODRunLedger(restaurant_id=1, run_date=day))
    row = await alert(db, "Inventory:DeductionFailed", meta={"ingredient_id": 101})
    linked = await discrepancy(db, row.alert_id)
    linked.reference_type = "eod_sales"
    linked.reference_id = 20260303
    foreign = await discrepancy(db, row.alert_id, tenant=2)
    foreign.reference_type = "eod_sales"
    foreign.reference_id = 20260303
    other_day = await discrepancy(db, row.alert_id)
    other_day.reference_type = "eod_sales"
    other_day.reference_id = 20260302
    await db.flush()
    query = EODQueryService(db, 1)
    summary = await query.get_eod_run_summary(day)
    assert summary["counts"]["open_discrepancy_count"] == 1
    assert [target["alert_id"] for target in summary["repair_targets"]] == [
        row.alert_id
    ]
    await AlertStateService(db, 1).resolve_alert(row.alert_id)
    summary = await query.get_eod_run_summary(day)
    assert (
        summary["counts"]["open_discrepancy_count"] == 0
        and summary["repair_targets"] == []
    )
    assert foreign.status == "Active"
