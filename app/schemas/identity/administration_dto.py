"""Identity request/response contracts; existing JSON shapes are preserved."""

from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, EmailStr
from typing import Dict, List, Optional


class PermissionDTO(BaseModel):
    permission_id: int
    name: str
    description: str
    model_config = ConfigDict(from_attributes=True)


class PermissionOut(BaseModel):
    permission_id: int
    name: str
    description: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)


class RoleWithPermissionsDTO(BaseModel):
    role_id: int
    name: str
    description: str
    permissions: List[PermissionDTO]
    model_config = ConfigDict(from_attributes=True)


class RoleSyncDTO(BaseModel):
    role_id: int | None = None
    name: str
    description: str | None = None
    permission_names: List[str]
    model_config = ConfigDict(from_attributes=True)


class RolesSyncRequestDTO(BaseModel):
    roles: List[RoleSyncDTO]
    deleted_roles: List[str]
    model_config = ConfigDict(from_attributes=True)


class CreateEmployeeDTO(BaseModel):
    name: str
    email: EmailStr
    username: str
    phone: Optional[str]
    password: str
    role_id: int
    pay_rate: Optional[float]
    employment_type: Optional[str] = "hourly"
    preferences: Optional[Dict] = {}
    login_code: Optional[int] = None
    model_config = ConfigDict(from_attributes=True)

    def to_create_dict(self, restaurant_id: int, password_hash: str) -> dict:
        return {
            "restaurant_id": restaurant_id,
            "name": self.name,
            "email": self.email,
            "username": self.username,
            "phone": self.phone,
            "password_hash": password_hash,
            "hire_date": datetime.utcnow(),
            "is_active": True,
            "login_code": self.login_code,
            "pay_rate": self.pay_rate,
            "employment_type": self.employment_type,
            "preferences": self.preferences,
            "role_id": self.role_id,
        }


class UpdateEmployeeDTO(BaseModel):
    name: Optional[str] = None
    email: Optional[EmailStr] = None
    username: Optional[str] = None
    phone: Optional[str] = None
    password: Optional[str] = None
    role_id: Optional[int] = None
    pay_rate: Optional[float] = None
    employment_type: Optional[str] = None
    preferences: Optional[Dict] = None
    is_active: Optional[bool] = None
    model_config = ConfigDict(from_attributes=True)


class EmployeeOutDTO(BaseModel):
    employee_id: int
    restaurant_id: int
    name: str
    email: str
    username: str
    phone: Optional[str] = None
    hire_date: Optional[datetime] = None
    is_active: Optional[bool] = True
    login_code: Optional[int] = None
    pay_rate: Optional[Decimal] = None
    employment_type: Optional[str] = None
    preferences: Optional[dict] = None
    role_id: Optional[int] = None
    model_config = ConfigDict(from_attributes=True)


class RoleOutDTO(BaseModel):
    role_id: int
    name: str
    description: str | None = None
    model_config = ConfigDict(from_attributes=True)


class DeleteRoleResponseDTO(BaseModel):
    detail: str
    model_config = ConfigDict(from_attributes=True)
