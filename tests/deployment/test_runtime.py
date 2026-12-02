from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.runtime import enabled


def test_runtime_switch_rejects_ambiguous_values(monkeypatch):
    monkeypatch.setenv('ENABLE_BACKGROUND_JOBS', 'maybe')
    with pytest.raises(ValueError):
        enabled('ENABLE_BACKGROUND_JOBS')


@pytest.mark.asyncio
async def test_private_staging_does_not_refresh_or_schedule_jobs(monkeypatch):
    import main
    monkeypatch.setenv('ENABLE_BACKGROUND_JOBS', 'false')
    refresh = AsyncMock()
    scheduler = MagicMock()
    monkeypatch.setattr(main, 'refresh_demo_restaurants', refresh)
    monkeypatch.setattr(main, 'scheduler', scheduler)
    async with main.lifespan(main.app):
        pass
    refresh.assert_not_awaited()
    scheduler.start.assert_not_called()
    scheduler.add_job.assert_not_called()
    scheduler.shutdown.assert_not_called()


@pytest.mark.asyncio
async def test_disabled_models_do_not_load_or_train(monkeypatch):
    from app.services.forecasting import model_store
    from app.services.forecasting.pipeline import ForecastingEngine
    monkeypatch.setenv('ENABLE_ML_MODELS', 'false')
    loader = MagicMock(side_effect=AssertionError('Model files must not be opened'))
    monkeypatch.setattr(model_store, 'get_model_path', loader)
    assert model_store.load_model(1, 1) is None
    engine = object.__new__(ForecastingEngine)
    assert await engine.should_retrain_model(1, 10, 0.8) is False
    model, metrics = await engine.train_menu_item_model(1)
    assert model is None and metrics == {'mape': None, 'r2': None}
    loader.assert_not_called()


@pytest.mark.parametrize('module,extra', [
    ('app.utils.security', {'SECRET_KEY': 'short'}),
    ('app.integrations.pos.encryption_utils', {}),
])
def test_production_rejects_missing_or_weak_secrets(module, extra):
    import os
    import subprocess
    import sys
    environment = {**os.environ, 'APP_ENV': 'production', **extra}
    environment.pop('ENCRYPTION_KEY', None)
    result = subprocess.run(
        [sys.executable, '-c', f'import {module}'],
        env=environment, capture_output=True, text=True,
    )
    assert result.returncode != 0
    assert 'RuntimeError' in result.stderr


@pytest.mark.parametrize('environment,secure', [('development', False), ('production', True)])
def test_refresh_cookie_matches_https_environment(monkeypatch, environment, secure):
    from types import SimpleNamespace
    from http.cookies import SimpleCookie
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.api.dependencies import get_auth_service
    from app.api.v1.auth_routes import router
    monkeypatch.setenv('APP_ENV', environment)
    user = SimpleNamespace(username='owner', restaurant_id=1, employee_id=1,
                           name='Owner', preferences={}, role_id=None)
    service = MagicMock()
    service.authenticate_and_create_token = AsyncMock(return_value=(user, 'access', 'full', 3600))
    app = FastAPI()
    app.include_router(router, prefix='/api/v1')
    app.dependency_overrides[get_auth_service] = lambda: service
    with TestClient(app) as client:
        response = client.post('/api/v1/auth/login', data={'username': 'owner', 'password': 'fixture'})
    assert response.status_code == 200
    cookie = SimpleCookie(response.headers['set-cookie'])['refresh_token']
    assert bool(cookie['secure']) is secure
    assert cookie['httponly'] and cookie['samesite'] == 'lax'


@pytest.mark.asyncio
async def test_readiness_failure_hides_connection_details(monkeypatch):
    import main
    from fastapi import HTTPException
    from app.db import session
    engine = MagicMock()
    engine.connect.side_effect = RuntimeError('private connection details')
    monkeypatch.setattr(session, 'async_engine', engine)
    with pytest.raises(HTTPException) as error:
        await main.health()
    assert error.value.status_code == 503
    assert error.value.detail == 'Database unavailable'
