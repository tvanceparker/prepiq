from datetime import timedelta
import pytest
from fastapi import HTTPException
from app.services.reporting.sales_analytics_service import SalesAnalyticsService
from tests.reporting.conftest import DAY


@pytest.mark.parametrize("revenue", [False, True])
@pytest.mark.asyncio
async def test_patterns_active_tenant_business_day_and_normalization(
    reporting_db, revenue
):
    service = SalesAnalyticsService(reporting_db, 1)
    item = await service.get_sales_over_time_by_item(DAY, DAY, revenue)
    assert item[0] == dict(
        date=DAY, menu_item_id=11, menu_item_name="Burger", value=20 if revenue else 2
    )
    heatmap = await service.get_sales_heatmap_data(DAY, DAY, revenue, normalize=True)
    assert heatmap["overall"] == [dict(date=DAY, value=23 if revenue else 3)]
    assert all(i["normalized_value"] == 0 for i in heatmap["by_menu_item"])
    assert {c["category"] for c in heatmap["by_category"]} == {"Main", "Uncategorized"}
    weekdays = await service.get_weekday_sales_avg(DAY, DAY, revenue)
    assert len(weekdays) == 7
    assert weekdays[DAY.weekday()]["weekday"] == (DAY.weekday() + 1) % 7
    assert weekdays[DAY.weekday()]["average_value"] == (23 if revenue else 3)
    channels = await service.get_sales_channel_breakdown(DAY, DAY, revenue)
    assert channels[0]["sales_channel"] == "Delivery"
    assert channels[0]["percent_of_total"] == (86.96 if revenue else 66.67)
    assert await service.get_sales_heatmap_data(
        DAY - timedelta(days=1), DAY - timedelta(days=1)
    ) == dict(overall=[], by_menu_item=[], by_category=[])
    with pytest.raises(HTTPException) as error:
        await service.get_sales_breakdown(DAY, DAY - timedelta(days=1))
    assert error.value.status_code == 400
