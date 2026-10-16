from datetime import date
from unittest.mock import AsyncMock
import pytest
from fastapi import HTTPException
from sqlalchemy import select, func
from app.db.models.restaurants_orm import Restaurant
from app.db.models.activity_logs_orm import ActivityLog
from app.schemas.restaurant.profile_dto import TenantInfoUpdateRequest
from app.services.restaurant.profile_service import RestaurantProfileService
from app.services.restaurant.settings_service import RestaurantSettingsService
from app.services.sales.observation_settings_service import (
    SalesObservationSettingsService,
)
from app.services.platform.activity_query_service import ActivityQueryService
from app.services.eod.diagnostics_service import EODDiagnosticsService

pytestmark = pytest.mark.asyncio


async def test_restaurant_settings_preserve_other_domains_and_input(configuration_db):
    db = configuration_db
    service = RestaurantSettingsService(db, 1, "full", 1)
    payload = {
        "forecast_length": 7,
        "inventory_deduction_mode": "real_time",
        "kitchen_mode": "display_only",
        "ui_layout_size": "compact",
    }
    await service.update_restaurant_settings(payload)
    assert payload["inventory_deduction_mode"] == "real_time"
    result = await service.get_restaurant_settings()
    assert (
        result["forecast_length"] == 7
        and result["inventory_deduction_mode"] == "real_time"
    )
    assert result["ui_layout_size"] == "compact" and result["settings"][
        "integration_state"
    ] == {"cursor": "keep"}
    restaurant = await db.get(Restaurant, 1)
    assert (
        restaurant.pos_mode == "external"
        and restaurant.pos_access_token == "keep-secret"
    )
    await db.rollback()
    assert (
        await db.scalar(
            select(Restaurant.forecast_length).where(Restaurant.restaurant_id == 1)
        )
        == 14
    )


@pytest.mark.parametrize(
    "payload",
    [
        {"restaurant_id": 2},
        {"subscription_tier": "basic"},
        {"pos_access_token": "stolen"},
        {"pos_mode": "none"},
        {"settings": {"pos_mode": "external"}},
        {"settings": {"integration_state": "changed"}},
        {"settings": {"inventory_deduction_mode": "invalid"}},
        {"settings": {"ui_layout_size": 123}},
    ],
)
async def test_restaurant_settings_field_whitelist(configuration_db, payload):
    with pytest.raises(HTTPException) as denied:
        await RestaurantSettingsService(
            configuration_db, 1, "full", 1
        ).update_restaurant_settings(payload)
    assert denied.value.status_code == 400
    assert (
        await configuration_db.scalar(
            select(Restaurant.pos_access_token).where(Restaurant.restaurant_id == 1)
        )
        == "keep-secret"
    )


async def test_settings_delegates_sales_metadata_and_rejects_invalid_fragment_atomically(
    configuration_db,
):
    db = configuration_db
    service = RestaurantSettingsService(db, 1, "full", 1)
    fragment = {
        "sales_history_coverage": {
            "start_date": "2026-01-01",
            "end_date": "2026-10-10",
        },
        "sales_observations": {"2026-10-09": "stockout"},
    }
    await service.update_restaurant_settings({"settings": fragment})
    settings = (await service.get_restaurant_settings())["settings"]
    assert settings["sales_observations"] == fragment["sales_observations"]
    with pytest.raises(HTTPException):
        await service.update_restaurant_settings(
            {
                "forecast_length": 5,
                "settings": {"sales_observations": {"bad-date": "complete"}},
            }
        )
    assert (
        await db.scalar(
            select(Restaurant.forecast_length).where(Restaurant.restaurant_id == 1)
        )
        == 14
    )
    assert (
        await db.scalar(
            select(Restaurant.settings).where(Restaurant.restaurant_id == 1)
        )
    )["sales_observations"] == fragment["sales_observations"]


@pytest.mark.parametrize(
    "payload",
    [
        {"other": True},
        {"sales_observations": []},
        {"sales_observations": {"2026-01-01": "invalid"}},
        {
            "sales_history_coverage": {
                "start_date": "2026-02-01",
                "end_date": "2026-01-01",
            }
        },
        {"sales_history_coverage": "invalid"},
    ],
)
async def test_sales_observation_owner_validates_metadata(configuration_db, payload):
    with pytest.raises(HTTPException):
        await SalesObservationSettingsService(
            configuration_db, 1
        ).update_observation_settings(payload)


async def test_profile_legacy_tier_hours_and_whitelist(configuration_db):
    db = configuration_db
    service = RestaurantProfileService(db, 1, "full", 1)
    info = await service.get_tenant_info()
    assert (
        info.subscription_tier == "full" and info.hours_of_operation[0].day == "Monday"
    )
    assert (
        await db.scalar(
            select(Restaurant.subscription_tier).where(Restaurant.restaurant_id == 1)
        )
        == "pro"
    )
    payload = {
        "name": "Updated",
        "email": "updated@example.com",
        "phone": None,
        "address": None,
        "city": None,
        "state": None,
        "zip_code": None,
        "hours_of_operation": [
            {
                "day": "Tuesday",
                "open_time": "21:00",
                "close_time": "01:00",
                "is_closed": False,
            }
        ],
    }
    await service.update_tenant_info(TenantInfoUpdateRequest(**payload))
    assert (await service.get_tenant_info()).hours_of_operation[0].close_time == "01:00"
    assert isinstance(
        await db.scalar(
            select(Restaurant.hours_of_operation).where(Restaurant.restaurant_id == 1)
        ),
        list,
    )
    with pytest.raises(HTTPException):
        await service.update_tenant_info({**payload, "pos_mode": "none"})
    assert (
        await db.scalar(select(Restaurant.name).where(Restaurant.restaurant_id == 2))
        == "Other"
    )


async def test_missing_restaurant_read_contracts(configuration_db):
    assert (
        await RestaurantProfileService(configuration_db, 999).get_tenant_info() is None
    )
    assert (
        await RestaurantSettingsService(configuration_db, 999).get_restaurant_settings()
        == {}
    )


async def test_activity_names_are_tenant_scoped_and_system_entries_work(
    configuration_db,
):
    db = configuration_db
    db.add_all(
        [
            ActivityLog(restaurant_id=1, employee_id=1, action="person"),
            ActivityLog(restaurant_id=1, employee_id=None, action="system"),
            ActivityLog(
                restaurant_id=1, employee_id=2, action="corrupt foreign employee"
            ),
            ActivityLog(restaurant_id=2, employee_id=2, action="other tenant"),
        ]
    )
    await db.flush()
    service = ActivityQueryService(db, 1)
    result = await service.get_activity_logs()
    assert [row.employee_name for row in result] == ["Chef", "Unknown", "Unknown"]
    assert [row.action for row in await service.get_activity_logs(skip=1, limit=1)] == [
        "system"
    ]


async def test_audit_database_failure_does_not_poison_successful_business_write(
    configuration_db,
):
    db = configuration_db
    service = RestaurantSettingsService(db, 1, "full", 1)
    original = service.activity_log_repo.create

    async def broken_audit(values):
        await original({**values, "action": None})

    service.activity_log_repo.create = broken_audit
    await service.update_restaurant_settings({"forecast_length": 9})
    await db.commit()
    assert (
        await db.scalar(
            select(Restaurant.forecast_length).where(Restaurant.restaurant_id == 1)
        )
        == 9
    )
    assert await db.scalar(select(func.count()).select_from(ActivityLog)) == 0


async def test_eod_diagnostics_preserves_status_counts_and_business_date(
    configuration_db,
):
    service = EODDiagnosticsService(configuration_db, 1)
    day = date(2026, 10, 10)
    result = await service.check_end_of_day_writes(day)
    assert result["overall_status"] == "MISSING_DATA"
    assert all(
        value == {"count": 0, "exists": False}
        for key, value in result.items()
        if key != "overall_status"
    )
    for repository, name in [
        (service.forecast_repo, "get_forecasts_covering_date"),
        (service.forecast_accuracy_repo, "get_overlapping_date_range"),
        (service.daily_forecast_accuracy_repo, "get_by_date"),
        (service.forecast_breakdown_repo, "get_forecasts_for_date"),
    ]:
        setattr(repository, name, AsyncMock(return_value=[object()]))
    service.sales_repo.sales_exist_for_dates = AsyncMock(return_value=True)
    result = await service.check_end_of_day_writes(day)
    assert result["overall_status"] == "OK" and result["sales_data"] == {
        "count": 1,
        "exists": True,
    }
    service.forecast_accuracy_repo.get_overlapping_date_range.assert_awaited_once_with(
        day, day
    )
