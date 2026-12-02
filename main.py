# prepiq3/main.py
from dotenv import load_dotenv

load_dotenv()
from fastapi import FastAPI
from contextlib import asynccontextmanager
from app.core.logging import logger
from app.core.runtime import enabled
import logging
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi.middleware.cors import CORSMiddleware
from app.core.middleware import AuthExtractionMiddleware
from app.api.v1 import (
    menu_routes,
    inventory_routes,
    purchasing_routes,
    dashboard_routes,
    sales_forecast_routes,
    profit_analytic_routes,
    waste_analytics_routes,
    prep_routes,
    eod_routes,
    auth_routes,
    admin_routes,
    settings_routes,
    alert_routes,
    pos_webhooks,
)
from app.api.v1 import pos_mappings_routes
from app.services.eod.runner import run_eod_jobs
from app.demo.runner import refresh_demo_restaurants
import app.db.models  # Register ORM models via package auto-import side effects.

# import logging
# logging.basicConfig()
# logging.getLogger("sqlalchemy.engine").setLevel(logging.INFO)


uvicorn_logger = logging.getLogger("uvicorn")
for name in ["uvicorn", "uvicorn.access", "uvicorn.error", "sqlalchemy.engine"]:
    log = logging.getLogger(name)
    log.handlers.clear()
    log.handlers = logger.handlers
    log.setLevel(logger.level)

scheduler = AsyncIOScheduler()


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not enabled("ENABLE_BACKGROUND_JOBS"):
        yield
        return
    # Bring enrolled demos current before accepting requests after downtime.
    await refresh_demo_restaurants()
    scheduler.add_job(run_eod_jobs, "interval", minutes=60)
    scheduler.add_job(
        refresh_demo_restaurants, "interval", minutes=60, max_instances=1, coalesce=True
    )
    scheduler.add_job(
        refresh_demo_restaurants,
        "cron",
        hour=0,
        minute=1,
        timezone="America/Boise",
        max_instances=1,
        coalesce=True,
    )
    scheduler.start()
    yield
    # SHUTDOWN
    scheduler.shutdown()


app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1|10\..+|192\.168\..+|172\.(1[6-9]|2[0-9]|3[0-1])\..+):3000",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)

app.add_middleware(AuthExtractionMiddleware)

# Include routers after app creation
app.include_router(pos_webhooks.router, prefix="/api/v1")  # POS webhook routes
app.include_router(pos_mappings_routes.router, prefix="/api/v1")  # POS mappings routes
# External POS ingestion calls the canonical sales OrderIngestionService.
app.include_router(dashboard_routes.router, prefix="/api/v1")
app.include_router(profit_analytic_routes.router, prefix="/api/v1")
app.include_router(waste_analytics_routes.router, prefix="/api/v1")
app.include_router(prep_routes.router, prefix="/api/v1")
app.include_router(eod_routes.router, prefix="/api/v1")
app.include_router(admin_routes.router, prefix="/api/v1")
app.include_router(menu_routes.router, prefix="/api/v1")
app.include_router(sales_forecast_routes.router, prefix="/api/v1")
app.include_router(inventory_routes.router, prefix="/api/v1")
app.include_router(purchasing_routes.router, prefix="/api/v1")
app.include_router(settings_routes.router, prefix="/api/v1")
app.include_router(alert_routes.router, prefix="/api/v1")
app.include_router(auth_routes.router, prefix="/api/v1")


@app.get("/api/v1/health", include_in_schema=False)
async def health():
    """Readiness probe: verify the private database is reachable, without row reads."""
    from sqlalchemy import text
    from fastapi import HTTPException
    from app.db.session import async_engine
    try:
        async with async_engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    except Exception:
        raise HTTPException(status_code=503, detail="Database unavailable") from None
    return {"status": "ok"}
