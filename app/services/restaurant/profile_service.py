"""Restaurant contact details and operating hours, without subscription writes."""

from fastapi import HTTPException
from app.repositories.platform.activity_logs_repo import ActivityLogRepository
from app.repositories.restaurant.restaurants_repo import RestaurantRepository
from app.schemas.restaurant.profile_dto import TenantInfoResponse, TenantInfoUpdateRequest
from app.utils.subscription_tiers import normalize_subscription_tier
from app.utils.activity_logging import record_activity
from app.utils.logger_helpers import log_method


class RestaurantProfileService:
    def __init__(self, db, restaurant_id, subscription_tier=None, employee_id=None):
        self.db = db
        self.restaurant_id = restaurant_id
        self.restaurant_repo = RestaurantRepository(db, restaurant_id)
        self.activity_log_repo = ActivityLogRepository(db, restaurant_id, employee_id)

    @log_method("Get Tenant Info")
    async def get_tenant_info(self):
        restaurant = await self.restaurant_repo.get_by_id(self.restaurant_id)
        if restaurant is None:
            return None
        values = {
            name: getattr(restaurant, name) for name in TenantInfoResponse.model_fields
        }
        values["subscription_tier"] = (
            normalize_subscription_tier(restaurant.subscription_tier) or "basic"
        )
        return TenantInfoResponse.model_validate(values)

    @log_method("Update Tenant Info")
    async def update_tenant_info(self, data: TenantInfoUpdateRequest):
        if isinstance(data, dict):
            if set(data) - set(TenantInfoUpdateRequest.model_fields):
                raise HTTPException(400, "Unsupported restaurant profile field")
            data = TenantInfoUpdateRequest.model_validate(data)
        values = data.model_dump()
        async with self.db.begin_nested():
            await self.restaurant_repo.lock_tenant()
            await self.restaurant_repo.update(
                self.restaurant_id, values, for_update=True
            )
            await record_activity(
                self.activity_log_repo,
                "update_tenant_info",
                {"restaurant_id": self.restaurant_id, **values},
            )
