"""Refresh enrolled demo tenants at startup and hourly, without requiring a login."""

from app.core.logging import logger
from app.db.session import AsyncSessionLocal
from app.demo.registry import read_registry
from app.demo.seed import seed_demo


async def refresh_demo_restaurants():
    try:
        enrolled = read_registry()["tenants"]
    except Exception:
        logger.exception("[DEMO] Cannot read local demo enrollment")
        return
    for item in enrolled:
        async with AsyncSessionLocal() as db:
            try:
                async with db.begin():
                    refreshed = await seed_demo(
                        db, item["restaurant_id"], item["token"]
                    )
                if refreshed:
                    logger.info(
                        "[DEMO] Refreshed synthetic tenant restaurant=%s",
                        item["restaurant_id"],
                    )
            except Exception:
                logger.exception(
                    "[DEMO] Refresh failed restaurant=%s; transaction rolled back",
                    item["restaurant_id"],
                )
