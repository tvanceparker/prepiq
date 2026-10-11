"""Own background sessions and schedule EOD by the restaurant's opening date."""

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import json

from sqlalchemy import select

from app.core.logging import logger
from app.db.session import AsyncSessionLocal
from app.db.models.restaurants_orm import Restaurant
from app.services.eod.service import EODService


def due_business_dates(restaurant, now_utc):
    """Opening date owns overnight trading; grace starts after the actual close."""
    tz = ZoneInfo(restaurant.timezone)
    now_local = now_utc.astimezone(tz)
    hours = restaurant.hours_of_operation
    hours = json.loads(hours) if isinstance(hours, str) else hours
    if not isinstance(hours, list) or any(not isinstance(row, dict) for row in hours):
        raise ValueError("Hours of operation must be a list of daily schedules")
    last = restaurant.last_eod_run_date
    start = last + timedelta(days=1) if last else now_local.date() - timedelta(days=1)
    # Larger backfills remain an explicit operator workflow.
    start = max(start, now_local.date() - timedelta(days=30))
    delay = restaurant.eod_run_after_close_mins
    delay = 60 if delay is None else delay
    due = []
    while start <= now_local.date():
        config = next(
            (row for row in hours if row.get("day") == start.strftime("%A")), None
        )
        if config and not config.get("is_closed"):
            close_text = config.get("close_time") or config.get("close")
            open_text = config.get("open_time") or config.get("open")
            if close_text:
                close_time = datetime.strptime(close_text, "%H:%M").time()
                close_day = start
                if (
                    open_text
                    and close_time <= datetime.strptime(open_text, "%H:%M").time()
                ):
                    close_day += timedelta(days=1)
                close = datetime.combine(close_day, close_time, tzinfo=tz)
                # Choose the later instant for an autumn fold, or the instant
                # after the gap for a nonexistent spring-forward close.
                close_utc = max(
                    close.replace(fold=fold).astimezone(timezone.utc) for fold in (0, 1)
                )
                if now_utc >= close_utc + timedelta(minutes=delay):
                    due.append(start)
        start += timedelta(days=1)
    return due


async def run_manual_eod(
    *, restaurant_id, subscription_tier, employee_id, run_date, force=False
):
    """A background task receives immutable identity values, never a request session."""
    async with AsyncSessionLocal() as session:
        try:
            await EODService(
                session, restaurant_id, subscription_tier, employee_id
            ).finalize_end_of_day_summary(
                run_date, force=force, trigger_source="manual"
            )
        except Exception:
            logger.exception(
                "[EOD] Manual run failed restaurant=%s date=%s", restaurant_id, run_date
            )


async def run_eod_jobs():
    now = datetime.now(timezone.utc)
    scheduled = []
    # Cross-tenant discovery is isolated here; all work uses tenant-scoped services.
    async with AsyncSessionLocal() as session:
        restaurants = (await session.execute(select(Restaurant))).scalars().all()
        for restaurant in restaurants:
            if (
                not restaurant.eod_run_when_closed
                or not restaurant.timezone
                or not restaurant.hours_of_operation
            ):
                continue
            try:
                scheduled.append(
                    (
                        restaurant.restaurant_id,
                        restaurant.subscription_tier,
                        due_business_dates(restaurant, now),
                    )
                )
            except (ValueError, KeyError, TypeError) as exc:
                logger.error(
                    "[EOD] Invalid schedule restaurant=%s: %s",
                    restaurant.restaurant_id,
                    exc,
                )

    for restaurant_id, tier, dates in scheduled:
        async with AsyncSessionLocal() as session:
            for business_date in dates:
                try:
                    await EODService(
                        session, restaurant_id, tier
                    ).finalize_end_of_day_summary(
                        business_date, trigger_source="scheduler"
                    )
                    restaurant = (
                        await session.execute(
                            select(Restaurant)
                            .where(Restaurant.restaurant_id == restaurant_id)
                            .with_for_update()
                            .execution_options(populate_existing=True)
                        )
                    ).scalar_one()
                    # A concurrent job may already have recorded a later successful date.
                    if (
                        restaurant.last_eod_run_date is None
                        or restaurant.last_eod_run_date < business_date
                    ):
                        restaurant.last_eod_run_date = business_date
                    await session.commit()
                except Exception:
                    await session.rollback()
                    logger.exception(
                        "[EOD] Failed restaurant=%s date=%s",
                        restaurant_id,
                        business_date,
                    )
                    break
