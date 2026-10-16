"""Operator-provided coverage/censoring metadata belongs to actual sales."""

from datetime import date
from fastapi import HTTPException
from app.repositories.restaurant.restaurants_repo import RestaurantRepository
from app.utils.logger_helpers import log_method

OBSERVATION_SETTINGS = frozenset({"sales_history_coverage", "sales_observations"})
OBSERVATION_STATUSES = frozenset(
    {"complete", "closed", "missing", "stockout", "unavailable"}
)


class SalesObservationSettingsService:
    def __init__(self, db, restaurant_id, subscription_tier=None, employee_id=None):
        self.db = db
        self.restaurant_id = restaurant_id
        self.restaurant_repo = RestaurantRepository(db, restaurant_id)

    @log_method("Update Sales Observation Settings")
    async def update_observation_settings(self, fragment):
        payload = dict(fragment)
        if set(payload) - OBSERVATION_SETTINGS:
            raise HTTPException(400, "Unsupported sales observation setting")
        try:
            coverage = payload.get("sales_history_coverage")
            if coverage is not None:
                if not isinstance(coverage, dict) or set(coverage) != {
                    "start_date",
                    "end_date",
                }:
                    raise ValueError("Invalid coverage")
                if date.fromisoformat(coverage["start_date"]) > date.fromisoformat(
                    coverage["end_date"]
                ):
                    raise ValueError("Reversed coverage dates")
            observations = payload.get("sales_observations")
            if observations is not None:
                if not isinstance(observations, dict):
                    raise ValueError("Invalid observations")
                for day, status in observations.items():
                    date.fromisoformat(day)
                    if status not in OBSERVATION_STATUSES:
                        raise ValueError("Invalid observation status")
        except (ValueError, TypeError):
            raise HTTPException(400, "Invalid sales observation metadata") from None
        async with self.db.begin_nested():
            restaurant = await self.restaurant_repo.lock_tenant()
            await self.restaurant_repo.update(
                self.restaurant_id,
                {"settings": {**(restaurant.settings or {}), **payload}},
                for_update=True,
            )
