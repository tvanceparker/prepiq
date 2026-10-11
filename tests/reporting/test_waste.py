from datetime import timedelta
import pytest
from fastapi import HTTPException
from app.services.reporting.waste_analytics_service import WasteAnalyticsService
from app.db.models.ingredient_supplier_orm import IngredientSupplier
from tests.reporting.conftest import DAY


@pytest.mark.asyncio
async def test_waste_lot_offer_fallback_prepared_and_bounded_dates(reporting_db):
    service = WasteAnalyticsService(reporting_db, 1)
    response = await service.get_summary(DAY, DAY)
    assert response.total_waste_quantity == 5
    assert response.total_waste_cost == 16 and response.average_daily_cost == 16
    assert response.trend[0].total_quantity == 5
    assert (
        response.top_ingredients[0].label == "Tomato"
        and response.top_ingredients[0].total_cost == 16
    )
    assert {r.key for r in response.top_reasons} == {"over prep", "unknown"}
    assert len(response.insights) == 3
    assert response.top_ingredients[1].key == "batch:40"
    assert response.top_ingredients[1].label == "Sauce"
    assert response.top_ingredients[1].total_cost == 0
    assert (await service.get_summary(DAY - timedelta(days=1), DAY)).trend[
        0
    ].total_cost == 0
    empty = await service.get_summary(DAY - timedelta(days=2), DAY - timedelta(days=1))
    assert (
        empty.total_waste_cost == 0 and not empty.top_ingredients and not empty.insights
    )


@pytest.mark.asyncio
async def test_zero_lot_price_is_preserved_instead_of_preferred_fallback(reporting_db):
    (await reporting_db.get(IngredientSupplier, 201)).cost_per_unit = 0
    await reporting_db.commit()
    result = await WasteAnalyticsService(reporting_db, 1).get_summary(DAY, DAY)
    assert result.total_waste_cost == 8
    with pytest.raises(HTTPException) as error:
        await WasteAnalyticsService(reporting_db, 1).get_summary(
            DAY, DAY - timedelta(days=1)
        )
    assert error.value.status_code == 400
