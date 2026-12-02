from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient
from jose import jwt

from app.api.dependencies import get_auth_service, get_current_user
from app.api.v1.auth_routes import router
from app.services.identity.auth_service import AuthService
from app.utils.security import SECRET_KEY, ALGORITHM


def guest_app():
    app = FastAPI()
    app.include_router(router, prefix='/api/v1')
    user = SimpleNamespace(username='private-demo-user', restaurant_id=9, employee_id=508,
                           name='Demo', role_id=509, preferences={})
    service = AsyncMock()
    service.get_public_demo_user.return_value = (user, 'full')
    app.dependency_overrides[get_auth_service] = lambda: service
    @app.post('/api/v1/admin/probe')
    async def protected_write(user=Depends(get_current_user)):
        return {'ok': True}
    @app.get('/api/v1/settings/probe')
    async def protected_read(user=Depends(get_current_user)):
        return {'restaurant_id': user.restaurant_id}
    return app


def test_demo_session_is_fixed_private_and_survives_another_visitors_logout():
    app = guest_app()
    with TestClient(app) as a, TestClient(app) as b:
        first = a.post('/api/v1/auth/demo?restaurant_id=1')
        second = b.post('/api/v1/auth/demo')
        assert first.status_code == second.status_code == 200
        body = first.json()
        assert body['restaurant_id'] == 9 and body['demo_visitor'] is True
        assert first.headers['cache-control'] == 'no-store'
        assert 'password' not in body and 'token' not in body.keys() - {'access_token', 'token_type'}
        one = jwt.decode(body['access_token'], SECRET_KEY, algorithms=[ALGORITHM])
        two = jwt.decode(second.json()['access_token'], SECRET_KEY, algorithms=[ALGORITHM])
        assert one['demo_visitor'] is True and one['jti'] != two['jti']
        a.headers['Authorization'] = 'Bearer ' + body['access_token']
        b.headers['Authorization'] = 'Bearer ' + second.json()['access_token']
        assert a.post('/api/v1/admin/probe').status_code == 403
        assert a.get('/api/v1/settings/probe').status_code == 200
        refreshed = a.post('/api/v1/auth/refresh')
        claims = jwt.decode(refreshed.json()['access_token'], SECRET_KEY, algorithms=[ALGORITHM])
        assert claims['demo_visitor'] is True
        a.headers['Authorization'] = 'Bearer ' + refreshed.json()['access_token']
        assert a.post('/api/v1/admin/probe').status_code == 403
        assert a.post('/api/v1/auth/logout').status_code == 200
        assert b.get('/api/v1/settings/probe').status_code == 200
        assert b.post('/api/v1/auth/refresh').status_code == 200


@pytest.mark.asyncio
async def test_public_demo_is_disabled_by_default(monkeypatch):
    monkeypatch.delenv('ENABLE_PUBLIC_DEMO', raising=False)
    with pytest.raises(HTTPException) as error:
        await AuthService(MagicMock()).get_public_demo_user()
    assert error.value.status_code == 404


@pytest.mark.asyncio
@pytest.mark.parametrize('valid,employee_restaurant,active,allowed', [
    (True, 9, True, True), (False, 9, True, False),
    (True, 1, True, False), (True, 9, False, False),
])
async def test_demo_requires_private_enrollment_and_same_active_account(monkeypatch, valid, employee_restaurant, active, allowed):
    from app.demo import registry
    import app.services.identity.auth_service as module
    monkeypatch.setenv('ENABLE_PUBLIC_DEMO', 'true')
    monkeypatch.setattr(registry, 'read_registry', lambda: {'tenants': [
        {'tier': 'full', 'restaurant_id': 9, 'username': 'demo', 'token': 'proof'}
    ]})
    settings = {'prepiq_rolling_demo': {'version': 1, 'enabled': True, 'token': 'proof' if valid else 'wrong'}}
    restaurant = SimpleNamespace(settings=settings)
    repo = MagicMock()
    repo.get_by_id = AsyncMock(return_value=restaurant)
    repo.get_subscription_tier = AsyncMock(return_value='full')
    monkeypatch.setattr(module, 'RestaurantRepository', lambda *args: repo)
    employee = SimpleNamespace(restaurant_id=employee_restaurant, is_active=active)
    employee_repo = MagicMock(); employee_repo.get_by_username = AsyncMock(return_value=employee)
    monkeypatch.setattr(module, 'EmployeeRepository', lambda *args: employee_repo)
    service = AuthService(MagicMock()); service._log_activity = AsyncMock()
    if allowed:
        employee.employee_id = 508
        assert await service.get_public_demo_user() == (employee, 'full')
    else:
        with pytest.raises(HTTPException) as error:
            await service.get_public_demo_user()
        assert error.value.status_code == 503


def test_cross_site_demo_entry_cannot_replace_a_refresh_cookie():
    with TestClient(guest_app()) as client:
        response = client.post('/api/v1/auth/demo', headers={'Origin': 'https://another.example'})
        assert response.status_code == 403
        assert 'set-cookie' not in response.headers
        assert client.post('/api/v1/auth/demo', headers={'Origin': 'http://testserver'}).status_code == 200
