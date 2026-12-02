from sqlalchemy.ext.asyncio import AsyncSession
from app.repositories.identity.employees_repo import EmployeeRepository
from app.repositories.restaurant.restaurants_repo import RestaurantRepository
from app.repositories.platform.activity_logs_repo import ActivityLogRepository
from app.repositories.identity.devices_repo import DevicesRepository
from app.utils.security import verify_password, create_access_token, create_device_token
from app.utils.logger_helpers import log_method
from app.utils.activity_logging import record_activity
from app.core.logging import logger
import hashlib
from sqlalchemy import select
from app.db.models.role_permissions_orm import RolePermission
from app.db.models.permissions_orm import Permission
from app.db.models.roles_orm import Role


class AuthService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.employees_repo = EmployeeRepository(db)

    async def _log_activity(
        self, action, details=None, restaurant_id=None, employee_id=None
    ):
        if restaurant_id is None or employee_id is None:
            return
        await record_activity(
            ActivityLogRepository(self.db, restaurant_id, employee_id),
            action,
            details,
            plain_text=True,
        )

    @log_method("Authenticate and create token")
    async def authenticate_and_create_token(self, username: str, password: str):
        raw_username = username
        username = username.strip()
        if not username:
            logger.warning("Login attempt with empty username (after trim)")
            return None, None, None, None
        user = await self.employees_repo.get_by_username(username)
        if not user or not user.is_active:
            logger.warning(
                f"Failed login attempt (no user) for username: {username} (raw input: '{raw_username}')"
            )
            return None, None, None, None
        try:
            valid = verify_password(password, user.password_hash)
        except Exception as e:
            logger.error(f"Password verification error for {username}: {e}")
            return None, None, None, None
        if not valid:
            logger.warning(f"Failed login password mismatch for {username}")
            return None, None, None, None

        await self._log_activity(
            "User Login",
            f"User {username} logged in",
            restaurant_id=user.restaurant_id,
            employee_id=user.employee_id,
        )
        # Now that we have restaurant_id from user, instantiate restaurant repo
        restaurant_repo = RestaurantRepository(self.db, user.restaurant_id)
        subscription_tier = await restaurant_repo.get_subscription_tier()

        token, expires_in = create_access_token(
            data={
                "sub": user.username,
                "restaurant_id": user.restaurant_id,
                "subscription_tier": subscription_tier,
                "employee_id": user.employee_id,
                "name": user.name,
                "role_id": user.role_id if user.role_id else None,
            }
        )

        return user, token, subscription_tier, expires_in

    async def get_public_demo_user(self):
        """Resolve only the privately enrolled Full demo; callers cannot choose a tenant."""
        from fastapi import HTTPException
        from app.core.runtime import enabled
        from app.demo.registry import read_registry
        from app.demo.blueprint import validate_marker
        if not enabled("ENABLE_PUBLIC_DEMO", default=False):
            raise HTTPException(404, "Public demo is unavailable")
        try:
            matches = [item for item in read_registry()["tenants"] if item.get("tier") == "full"]
            if len(matches) != 1:
                raise ValueError("Expected one Full demo")
            entry = matches[0]
            restaurant = await RestaurantRepository(self.db, entry["restaurant_id"]).get_by_id(entry["restaurant_id"])
            if restaurant is None or not validate_marker(restaurant.settings, entry["token"]):
                raise ValueError("Demo enrollment mismatch")
            user = await EmployeeRepository(self.db, entry["restaurant_id"]).get_by_username(entry["username"])
            if user is None or not user.is_active or user.restaurant_id != entry["restaurant_id"]:
                raise ValueError("Demo account unavailable")
        except (ValueError, KeyError, OSError):
            raise HTTPException(503, "Public demo is temporarily unavailable") from None
        tier = await RestaurantRepository(self.db, user.restaurant_id).get_subscription_tier()
        if tier != "full":
            raise HTTPException(503, "Public demo is temporarily unavailable")
        await self._log_activity("Demo Login", "Public demo visitor entered", user.restaurant_id, user.employee_id)
        return user, tier

    @log_method("Register Device")
    async def register_device(
        self,
        device_name: str,
        device_type: str,
        device_fingerprint: str,
        restaurant_id: int,
    ):
        """Register a new device and return device token"""
        devices_repo = DevicesRepository(self.db, restaurant_id)
        fingerprint_hash = hashlib.sha256(
            device_fingerprint.encode("utf-8")
        ).hexdigest()

        device_data = {
            "restaurant_id": restaurant_id,
            "name": device_name,
            "device_type": device_type,
            "fingerprint_hash": fingerprint_hash,
        }

        device = await devices_repo.create(device_data)

        # Create device token
        device_token = create_device_token(
            {
                "sub": f"device_{device.device_id}",
                "device_id": device.device_id,
                "device_type": device.device_type,
                "restaurant_id": restaurant_id,
                "fingerprint_hash": fingerprint_hash,
            }
        )

        return {
            "device_id": device.device_id,
            "device_token": device_token,
            "device_type": device.device_type,
        }

    @log_method("Get current user info")
    async def get_current_user_info(self, employee_id: int, restaurant_id: int):
        """Fetch current user info + permissions for /auth/me endpoint"""
        user = await EmployeeRepository(self.db, restaurant_id).get_by_id(employee_id)

        if not user or not user.is_active:
            logger.warning(f"User {employee_id} not found for /auth/me")
            return None, []

        role_id = user.role_id
        if role_id is None:
            logger.info(
                f"[AuthService] No role_id present for employee {employee_id}; "
                "returning shared-access user info without permissions"
            )
            return user, []

        # Fetch user's permissions
        stmt = (
            select(Permission.name)
            .join(RolePermission)
            .join(Role, Role.role_id == RolePermission.role_id)
            .filter(
                RolePermission.role_id == role_id,
                RolePermission.restaurant_id == restaurant_id,
                Role.restaurant_id == restaurant_id,
                Permission.restaurant_id == restaurant_id,
                Role.restaurant_id == restaurant_id,
            )
        )
        result = await self.db.execute(stmt)
        permissions = result.scalars().all()

        logger.info(
            f"[AuthService] Fetched user info + {len(permissions)} permissions for employee {employee_id}"
        )

        return user, list(permissions)

    @log_method("User logout")
    async def logout(self, employee_id: int, restaurant_id: int, username: str):
        """Log user logout activity"""
        await self._log_activity(
            "User Logout",
            f"User {username} logged out",
            restaurant_id=restaurant_id,
            employee_id=employee_id,
        )
        logger.info(f"[AuthService] User {username} (id={employee_id}) logged out")
