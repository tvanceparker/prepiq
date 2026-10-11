import pytest_asyncio
from tests.domain_fixtures import db
from app.db.models.restaurants_orm import Restaurant
from app.db.models.employees_orm import Employee
from app.db.models.roles_orm import Role
from app.db.models.permissions_orm import Permission
from app.db.models.role_permissions_orm import RolePermission
from app.utils.security import get_password_hash

__all__ = ["db"]


@pytest_asyncio.fixture
async def configuration_db(db):
    db.add_all(
        [
            Restaurant(
                restaurant_id=1,
                name="Kitchen",
                email="restaurant@example.com",
                subscription_tier="pro",
                timezone="UTC",
                forecast_length=14,
                settings={"integration_state": {"cursor": "keep"}},
                subscription_status="active",
                pos_mode="external",
                pos_provider="square",
                pos_access_token="keep-secret",
                hours_of_operation=[
                    {
                        "day": "Monday",
                        "open_time": "09:00",
                        "close_time": "17:00",
                        "is_closed": False,
                    }
                ],
            ),
            Restaurant(
                restaurant_id=2,
                name="Other",
                subscription_tier="basic",
                timezone="UTC",
                forecast_length=14,
            ),
            Role(role_id=1, restaurant_id=1, name="Admin"),
            Role(role_id=2, restaurant_id=1, name="Cashier"),
            Role(role_id=3, restaurant_id=2, name="Other Admin"),
            Permission(permission_id=1, restaurant_id=1, name="employees"),
            Permission(permission_id=2, restaurant_id=1, name="roles"),
            Permission(permission_id=3, restaurant_id=2, name="foreign"),
            RolePermission(role_id=1, permission_id=1, restaurant_id=1),
            RolePermission(role_id=3, permission_id=3, restaurant_id=2),
            Employee(
                employee_id=1,
                restaurant_id=1,
                role_id=1,
                name="Chef",
                email="chef@example.com",
                username="chef",
                password_hash=get_password_hash("old-password"),
                preferences={
                    "theme": "light",
                    "auto_logout_minutes": 30,
                    "retained": "keep",
                },
            ),
            Employee(
                employee_id=2,
                restaurant_id=2,
                role_id=3,
                name="Other Chef",
                email="other@example.com",
                username="other",
                password_hash=get_password_hash("other-password"),
            ),
        ]
    )
    await db.commit()
    return db
