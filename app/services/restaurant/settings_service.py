"""Restaurant operating policy, with explicit owners for shared JSON fields."""

from fastapi import HTTPException
from app.repositories.platform.activity_logs_repo import ActivityLogRepository
from app.repositories.restaurant.restaurants_repo import RestaurantRepository
from app.schemas.restaurant.settings_dto import UpdateRestaurantSettingsDTO
from app.services.sales.observation_settings_service import (
    OBSERVATION_SETTINGS,
    SalesObservationSettingsService,
)
from app.utils.activity_logging import record_activity
from app.utils.logger_helpers import log_method

# Legacy kitchen/layout preferences are JSON values; POS mode belongs to integrations.
DISPLAY_SETTINGS = {
    "kitchen_mode": "display_only",
    "ui_layout_size": "auto",
}
RESTAURANT_JSON_SETTINGS = frozenset({"inventory_deduction_mode", *DISPLAY_SETTINGS})


class RestaurantSettingsService:
    def __init__(self, db, restaurant_id, subscription_tier=None, employee_id=None):
        self.db = db
        self.restaurant_id = restaurant_id
        self.restaurant_repo = RestaurantRepository(db, restaurant_id)
        self.activity_log_repo = ActivityLogRepository(db, restaurant_id, employee_id)
        self.sales_observations = SalesObservationSettingsService(
            db, restaurant_id, subscription_tier, employee_id
        )

    @log_method("Get Restaurant Settings")
    async def get_restaurant_settings(self):
        row = await self.restaurant_repo.get_settings()
        if row is None:
            return {}
        result = dict(row)
        settings = dict(result["settings"] or {})
        # Local demo enrollment proof is not a client-editable restaurant preference.
        demo = settings.get("prepiq_rolling_demo")
        if isinstance(demo, dict):
            settings["prepiq_rolling_demo"] = {
                key: demo[key]
                for key in ("version", "enabled", "anchor_date")
                if key in demo
            }
        result["settings"] = settings
        result["inventory_deduction_mode"] = settings.get(
            "inventory_deduction_mode", "eod"
        )
        result["pos_mode"] = (
            "register"  # Retained legacy response field; use /settings/pos/mode.
        )
        result.update(
            {
                key: settings.get(key, default)
                for key, default in DISPLAY_SETTINGS.items()
            }
        )
        return result

    @log_method("Update Restaurant Settings")
    async def update_restaurant_settings(self, update_data):
        payload = (
            update_data.model_dump(exclude_unset=True, mode="json")
            if isinstance(update_data, UpdateRestaurantSettingsDTO)
            else dict(update_data)
        )
        if set(payload) - set(UpdateRestaurantSettingsDTO.model_fields):
            raise HTTPException(400, "Unsupported restaurant setting")
        payload = UpdateRestaurantSettingsDTO.model_validate(payload).model_dump(
            exclude_unset=True, mode="json"
        )
        if payload.pop("pos_mode", None) is not None:
            raise HTTPException(400, "Update POS mode through /settings/pos/mode")
        fragment = dict(payload.pop("settings", None) or {})
        if set(fragment) - RESTAURANT_JSON_SETTINGS - OBSERVATION_SETTINGS:
            raise HTTPException(
                400, "Setting belongs to another domain or is unsupported"
            )
        for key in RESTAURANT_JSON_SETTINGS:
            if key in payload:
                value = payload.pop(key)
                if value is not None:
                    fragment[key] = value
        for key in DISPLAY_SETTINGS:
            if key in fragment and not isinstance(fragment[key], str):
                raise HTTPException(400, "Invalid display preference")
        mode = fragment.get("inventory_deduction_mode", "eod")
        if not isinstance(mode, str) or mode not in {"eod", "real_time"}:
            raise HTTPException(400, "Invalid inventory deduction mode")
        observations = {
            key: fragment.pop(key)
            for key in list(fragment)
            if key in OBSERVATION_SETTINGS
        }
        async with self.db.begin_nested():
            restaurant = await self.restaurant_repo.lock_tenant()
            if fragment:
                payload["settings"] = {**(restaurant.settings or {}), **fragment}
            await self.restaurant_repo.update(
                self.restaurant_id, payload, for_update=True
            )
            if observations:
                await self.sales_observations.update_observation_settings(observations)
            await record_activity(
                self.activity_log_repo,
                "update_restaurant_settings",
                {"restaurant_id": self.restaurant_id, "updated_fields": update_data},
            )
