"""Supported user-account administration; workforce scheduling is separate."""

from fastapi import HTTPException
from app.repositories.identity.employees_repo import EmployeeRepository
from app.repositories.restaurant.restaurants_repo import RestaurantRepository
from app.repositories.identity.roles_repo import RoleRepository
from app.schemas.identity.administration_dto import CreateEmployeeDTO, EmployeeOutDTO, UpdateEmployeeDTO
from app.utils.logger_helpers import log_method
from app.utils.security import get_password_hash


class UserAdministrationService:
    def __init__(self, db, restaurant_id, subscription_tier=None, employee_id=None):
        self.db = db
        self.restaurant_id = restaurant_id
        self.employee_repo = EmployeeRepository(db, restaurant_id)
        self.restaurant_repo = RestaurantRepository(db, restaurant_id)
        self.role_repo = RoleRepository(db, restaurant_id)

    async def _validate_role(self, role_id):
        if await self.role_repo.get_by_id(role_id, for_update=True) is None:
            raise HTTPException(400, "Invalid role ID")

    @log_method("Create Employee")
    async def create_employee(self, data: CreateEmployeeDTO):
        if isinstance(data, dict):
            if set(data) - set(CreateEmployeeDTO.model_fields):
                raise HTTPException(400, "Unsupported employee field")
            data = CreateEmployeeDTO.model_validate(data)
        async with self.db.begin_nested():
            await self.restaurant_repo.lock_tenant()
            await self._validate_role(data.role_id)
            values = data.to_create_dict(
                self.restaurant_id, get_password_hash(data.password)
            )
            return EmployeeOutDTO.model_validate(
                await self.employee_repo.create(values)
            ).model_dump()

    @log_method("Update Employee")
    async def update_employee(self, employee_id, updates: UpdateEmployeeDTO):
        if isinstance(updates, dict):
            if set(updates) - set(UpdateEmployeeDTO.model_fields):
                raise HTTPException(400, "Unsupported employee field")
            updates = UpdateEmployeeDTO.model_validate(updates)
        values = updates.model_dump(exclude_unset=True)
        async with self.db.begin_nested():
            await self.restaurant_repo.lock_tenant()
            if "role_id" in values and values["role_id"] is not None:
                await self._validate_role(values["role_id"])
            if await self.employee_repo.get_by_id(employee_id, for_update=True) is None:
                raise HTTPException(404, "Employee not found")
            if "password" in values:
                password = values.pop("password")
                if not password:
                    raise HTTPException(400, "Password must not be empty")
                values["password_hash"] = get_password_hash(password)
            employee = await self.employee_repo.update(
                employee_id, values, for_update=True
            )
            return EmployeeOutDTO.model_validate(employee).model_dump()

    @log_method("Disable Employee")
    async def disable_employee(self, employee_id):
        return await self.update_employee(
            employee_id, UpdateEmployeeDTO(is_active=False)
        )

    @log_method("Get All Employees")
    async def get_all_employees(self):
        return [
            EmployeeOutDTO.model_validate(employee)
            for employee in await self.employee_repo.get_all()
        ]
