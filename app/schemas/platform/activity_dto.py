"""Platform request/response contracts; existing JSON shapes are preserved."""

from datetime import datetime
from pydantic import BaseModel, ConfigDict
from typing import Optional


class ActivityLogResponse(BaseModel):
    activity_id: int
    employee_id: Optional[int]
    employee_name: Optional[str]
    action: str
    details: Optional[str]
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)
