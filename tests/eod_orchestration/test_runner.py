"""Business-date scheduling and background session lifetime."""

from datetime import datetime, date, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import BackgroundTasks
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models.restaurants_orm import Restaurant
from app.db.models.supplier_orm import Supplier
from app.services.eod import runner
from app.api.v1.eod_routes import finalize_eod

UTC = timezone.utc


def schedule(**changes):
    values = dict(
        timezone="America/Boise",
        last_eod_run_date=date(2026, 10, 9),
        eod_run_after_close_mins=0,
        hours_of_operation=[{"day": "Saturday", "open": "17:00", "close": "02:00"}],
    )
    values.update(changes)
    return SimpleNamespace(**values)


@pytest.mark.parametrize(
    "now,expected",
    [
        (datetime(2026, 10, 11, 7, 59, tzinfo=UTC), []),
        (datetime(2026, 10, 11, 8, 0, tzinfo=UTC), [date(2026, 10, 10)]),
    ],
)
def test_overnight_close_belongs_to_opening_date_with_zero_grace(now, expected):
    assert runner.due_business_dates(schedule(), now) == expected


@pytest.mark.parametrize(
    "day,close,before,after",
    [
        (
            date(2026, 3, 7),
            "02:30",
            datetime(2026, 3, 8, 9, 29, tzinfo=UTC),
            datetime(2026, 3, 8, 9, 30, tzinfo=UTC),
        ),
        (
            date(2026, 10, 31),
            "01:30",
            datetime(2026, 11, 1, 8, 29, tzinfo=UTC),
            datetime(2026, 11, 1, 8, 30, tzinfo=UTC),
        ),
    ],
)
def test_dst_gap_and_fold_choose_later_close(day, close, before, after):
    from datetime import timedelta

    restaurant = schedule(
        last_eod_run_date=day - timedelta(days=1),
        hours_of_operation=[{"day": "Saturday", "open": "17:00", "close": close}],
    )
    assert runner.due_business_dates(restaurant, before) == []
    assert runner.due_business_dates(restaurant, after) == [day]


def test_closed_days_and_backfill_limit():
    import json

    hours = [
        {"day": day, "close": "00:00", "is_closed": day == "Sunday"}
        for day in [
            "Monday",
            "Tuesday",
            "Wednesday",
            "Thursday",
            "Friday",
            "Saturday",
            "Sunday",
        ]
    ]
    restaurant = schedule(
        timezone="UTC",
        last_eod_run_date=date(2026, 1, 1),
        hours_of_operation=json.dumps(hours),
    )
    due = runner.due_business_dates(restaurant, datetime(2026, 10, 11, 12, tzinfo=UTC))
    assert due[0] == date(2026, 9, 11) and len(due) == 26
    assert all(day.strftime("%A") != "Sunday" for day in due)


@pytest.mark.parametrize("hours", ["{}", [None], "{broken"])
def test_invalid_hours_raise_clear_error(hours):
    with pytest.raises(ValueError):
        runner.due_business_dates(
            schedule(hours_of_operation=hours), datetime(2026, 10, 11, tzinfo=UTC)
        )


@pytest.mark.asyncio
async def test_manual_launch_passes_identity_values_to_background_job():
    tasks = BackgroundTasks()
    user = SimpleNamespace(restaurant_id=1, subscription_tier="full", employee_id=7)
    result = await finalize_eod(tasks, date(2026, 10, 11), True, user)
    assert result["run_mode"] == "force_rerun"
    task = tasks.tasks[0]
    assert task.func is runner.run_manual_eod
    assert task.kwargs == dict(
        restaurant_id=1,
        subscription_tier="full",
        employee_id=7,
        run_date=date(2026, 10, 11),
        force=True,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("fails", [False, True])
async def test_manual_background_owns_and_closes_session(db, monkeypatch, fails):
    sessions = async_sessionmaker(db.bind, expire_on_commit=False)
    created = []

    def factory():
        session = sessions()
        session.close = AsyncMock(wraps=session.close)
        created.append(session)
        return session

    monkeypatch.setattr(runner, "AsyncSessionLocal", factory)
    received = []

    class Job:
        def __init__(self, session, tenant, tier, employee):
            received.append((session, tenant, tier, employee))

        async def finalize_end_of_day_summary(self, day, **kwargs):
            assert kwargs == {"force": True, "trigger_source": "manual"}
            if fails:
                raise RuntimeError("Background failure")

    monkeypatch.setattr(runner, "EODService", Job)
    await runner.run_manual_eod(
        restaurant_id=1,
        subscription_tier="full",
        employee_id=7,
        run_date=date(2026, 10, 11),
        force=True,
    )
    assert received == [(created[0], 1, "full", 7)]
    assert created[0] is not db
    created[0].close.assert_awaited_once()


@pytest.mark.asyncio
async def test_scheduler_failure_isolated_and_advances_only_successful_dates(
    db, monkeypatch
):
    hours = [
        {"day": day, "open": "17:00", "close": "23:00"}
        for day in ["Saturday", "Sunday"]
    ]
    db.add_all(
        [
            Restaurant(
                restaurant_id=i,
                name=f"Kitchen {i}",
                timezone="UTC" if i < 3 else "Invalid/Zone",
                subscription_tier="full",
                hours_of_operation=hours,
                eod_run_when_closed=True,
                eod_run_after_close_mins=0,
                last_eod_run_date=date(2026, 10, 9),
            )
            for i in [1, 2, 3]
        ]
    )
    await db.commit()
    monkeypatch.setattr(
        runner, "AsyncSessionLocal", async_sessionmaker(db.bind, expire_on_commit=False)
    )

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 10, 12, 4, tzinfo=UTC)

    monkeypatch.setattr(runner, "datetime", Clock)
    calls = []

    class Job:
        def __init__(self, session, tenant, tier):
            self.session, self.tenant = session, tenant

        async def finalize_end_of_day_summary(self, day, **kwargs):
            calls.append((self.tenant, day))
            self.session.add(Supplier(restaurant_id=self.tenant, name=f"Job {day}"))
            await self.session.flush()
            if self.tenant == 1:
                raise RuntimeError("Tenant one failed")
            await self.session.commit()

    monkeypatch.setattr(runner, "EODService", Job)
    await runner.run_eod_jobs()
    assert calls == [
        (1, date(2026, 10, 10)),
        (2, date(2026, 10, 10)),
        (2, date(2026, 10, 11)),
    ]
    rows = (
        (await db.execute(select(Restaurant).execution_options(populate_existing=True)))
        .scalars()
        .all()
    )
    assert [row.last_eod_run_date for row in rows] == [
        date(2026, 10, 9),
        date(2026, 10, 11),
        date(2026, 10, 9),
    ]
    assert (
        await db.execute(select(Supplier).where(Supplier.name.like("Job %")))
    ).scalars().all()[0].restaurant_id == 2
