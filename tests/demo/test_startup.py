from unittest.mock import AsyncMock, MagicMock
import pytest


@pytest.mark.asyncio
async def test_startup_waits_for_demo_refresh_before_serving(monkeypatch):
    import main

    refresh = AsyncMock()
    scheduler = MagicMock()
    monkeypatch.setattr(main, "refresh_demo_restaurants", refresh)
    monkeypatch.setattr(main, "scheduler", scheduler)
    async with main.lifespan(main.app):
        refresh.assert_awaited_once()
        scheduler.start.assert_called_once()
    scheduler.shutdown.assert_called_once()
