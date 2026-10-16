"""Identity request/response contracts; existing JSON shapes are preserved."""

from enum import Enum
from pydantic import BaseModel, EmailStr, Field
from typing import Annotated, Any, Dict, Optional


class ChangePasswordDTO(BaseModel):
    current_password: Annotated[str, Field(min_length=8)]
    new_password: Annotated[str, Field(min_length=8)]


class ChangeEmailDTO(BaseModel):
    current_password: Annotated[str, Field(min_length=8)]
    new_email: EmailStr


class ChangePhoneDTO(BaseModel):
    current_password: Annotated[str, Field(min_length=8)]
    new_phone: Annotated[str, Field(min_length=7, max_length=15)]


class ThemeMode(str, Enum):
    light = "light"
    dark = "dark"
    system = "system"


class PreferencesDTO(BaseModel):
    auto_logout_minutes: int = Field(..., example=15)
    theme: ThemeMode = Field(..., example="light")


class UpdatePreferencesDTO(BaseModel):
    auto_logout_minutes: int = Field(..., example=15, le=120)
    theme: ThemeMode = Field(..., example="dark")


class AccountInfoDTO(BaseModel):
    name: str
    role: Optional[str]
    email: str
    phone: Optional[str]
    preferences: Optional[Dict[str, Any]] = {}
    restaurant_name: Optional[str]
    restaurant_latitude: Optional[Annotated[float, Field(ge=-90, le=90)]] = None
    restaurant_longitude: Optional[Annotated[float, Field(ge=-180, le=180)]] = None
