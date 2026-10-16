"""Self-service credentials, preferences and account information."""

from fastapi import HTTPException
from app.repositories.platform.activity_logs_repo import ActivityLogRepository
from app.repositories.identity.employees_repo import EmployeeRepository
from app.repositories.restaurant.restaurants_repo import RestaurantRepository
from app.repositories.identity.roles_repo import RoleRepository
from app.utils.activity_logging import record_activity
from app.utils.logger_helpers import log_method
from app.utils.security import get_password_hash, verify_password


class AccountService:
    def __init__(self, db, restaurant_id, subscription_tier=None, employee_id=None):
        self.db = db
        self.restaurant_id = restaurant_id
        self.employee_id = employee_id
        self.employee_repo = EmployeeRepository(db, restaurant_id)
        self.restaurant_repo = RestaurantRepository(db, restaurant_id)
        self.role_repo = RoleRepository(db, restaurant_id)
        self.activity_log_repo = ActivityLogRepository(db, restaurant_id, employee_id)

    async def _employee(self, *, for_update=False):
        employee = await self.employee_repo.get_by_id(
            self.employee_id, for_update=for_update
        )
        if employee is None:
            raise HTTPException(404, "Employee not found")
        if not employee.is_active:
            raise HTTPException(403, "Account is disabled")
        return employee

    async def _change_verified_field(self, password, field, value, action, detail):
        async with self.db.begin_nested():
            await self.restaurant_repo.lock_tenant()
            employee = await self._employee(for_update=True)
            if not verify_password(password, employee.password_hash):
                raise HTTPException(403, detail)
            stored = get_password_hash(value) if field == "password_hash" else value
            await self.employee_repo.update(
                self.employee_id, {field: stored}, for_update=True
            )
            audit = None if field == "password_hash" else {f"new_{field}": value}
            await record_activity(self.activity_log_repo, action, audit)

    @log_method("Change Password")
    async def change_password(self, current_password, new_password):
        await self._change_verified_field(
            current_password,
            "password_hash",
            new_password,
            "password_changed",
            "Incorrect current password",
        )
        return {"detail": "Password updated successfully"}

    @log_method("Change Email")
    async def change_email(self, current_password, new_email):
        await self._change_verified_field(
            current_password, "email", new_email, "email_changed", "Incorrect password"
        )
        return {"email": new_email}

    @log_method("Change Phone")
    async def change_phone(self, current_password, new_phone):
        await self._change_verified_field(
            current_password, "phone", new_phone, "phone_changed", "Incorrect password"
        )
        return {"phone": new_phone}

    @log_method("Update User Preferences")
    async def update_preferences(self, preferences_update):
        payload = dict(preferences_update)
        if set(payload) - {"auto_logout_minutes", "theme"}:
            raise HTTPException(400, "Unsupported account preference")
        if "theme" in payload and (
            not isinstance(payload["theme"], str)
            or payload["theme"] not in {"light", "dark", "system"}
        ):
            raise HTTPException(400, "Invalid theme")
        if "auto_logout_minutes" in payload:
            minutes = payload["auto_logout_minutes"]
            if (
                isinstance(minutes, bool)
                or not isinstance(minutes, int)
                or not 0 <= minutes <= 120
            ):
                raise HTTPException(400, "Invalid auto logout minutes")
        async with self.db.begin_nested():
            await self.restaurant_repo.lock_tenant()
            employee = await self._employee(for_update=True)
            preferences = {**(employee.preferences or {}), **payload}
            await self.employee_repo.update(
                self.employee_id, {"preferences": preferences}, for_update=True
            )
            await record_activity(
                self.activity_log_repo, "preferences_updated", preferences
            )
            return preferences

    @log_method("Get Employee Account Info")
    async def get_employee_account_info(self):
        employee = await self._employee()
        role = (
            await self.role_repo.get_by_id(employee.role_id)
            if employee.role_id is not None
            else None
        )
        restaurant = await self.restaurant_repo.get_by_id(self.restaurant_id)
        return {
            "name": employee.name,
            "role": role.name if role else None,
            "email": employee.email,
            "phone": employee.phone,
            "preferences": employee.preferences or {},
            "restaurant_name": restaurant.name if restaurant else None,
            "restaurant_latitude": (
                float(restaurant.latitude)
                if restaurant and restaurant.latitude is not None
                else None
            ),
            "restaurant_longitude": (
                float(restaurant.longitude)
                if restaurant and restaurant.longitude is not None
                else None
            ),
        }
