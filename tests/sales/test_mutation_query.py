from datetime import date, datetime, timezone
from io import BytesIO
import openpyxl
import pytest
from fastapi import HTTPException
from sqlalchemy import select
from app.db.models.sales_orm import Sales
from app.schemas.sales.sales_dto import SaleCreateDTO, SaleUpdateDTO
from app.services.sales.mutation_service import SalesMutationService
from app.services.sales.query_service import SalesQueryService
from app.services.sales.quality_service import SalesQualityService
from app.services.sales.observations import DemandObservations


def mutation(db):
    return SalesMutationService(db, 1, "basic", None)


@pytest.mark.asyncio
async def test_sale_create_patch_normalization_and_scope(sales_db):
    dto = SaleCreateDTO(
        restaurant_id=2,
        menu_item_id=11,
        quantity_sold=2,
        sale_timestamp=datetime(2026, 4, 20, 1, tzinfo=timezone.utc),
        sales_channel=" Delivery ",
    )
    saved = await mutation(sales_db).create_sale(dto)
    assert dto.restaurant_id == 2  # Caller DTO isn't mutated.
    assert saved.restaurant_id == 1 and saved.business_date == date(2026, 4, 19)
    assert saved.sales_channel == "Delivery" and saved.sale_timestamp.tzinfo is None
    updated = await mutation(sales_db).update_sale(
        saved.sale_id, SaleUpdateDTO(quantity_sold=5)
    )
    assert updated.quantity_sold == 5 and updated.business_date == date(2026, 4, 19)
    assert updated.sales_channel == "Delivery"
    updated = await mutation(sales_db).update_sale(
        saved.sale_id,
        SaleUpdateDTO(sale_timestamp=datetime(2026, 4, 21, 12), sales_channel=None),
    )
    assert updated.business_date == date(2026, 4, 21) and updated.sales_channel is None
    other = SalesMutationService(sales_db, 2, "full", None)
    assert (
        await other.update_sale(saved.sale_id, SaleUpdateDTO(quantity_sold=99)) is None
    )
    with pytest.raises(HTTPException):
        await mutation(sales_db).update_sale(
            saved.sale_id, SaleUpdateDTO(menu_item_id=21)
        )
    assert (await sales_db.scalars(select(Sales))).one().quantity_sold == 5


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "data",
    [
        {"quantity_sold": -1},
        {"menu_item_id": 21},
        {"menu_item_id": None},
        {"quantity_sold": None},
        {"sale_timestamp": None},
        {"sales_channel": "x" * 51},
    ],
)
async def test_invalid_patches_do_not_mutate_sales(sales_db, data):
    service = mutation(sales_db)
    saved = await service.create_sale(
        SaleCreateDTO(menu_item_id=11, quantity_sold=2, sales_channel=None)
    )
    with pytest.raises(HTTPException):
        await service.update_sale(saved.sale_id, SaleUpdateDTO(**data))
    result = (await sales_db.scalars(select(Sales))).one()
    assert result.menu_item_id == 11 and result.quantity_sold == 2


@pytest.mark.asyncio
async def test_explorer_optional_filters_bounds_and_export(sales_db):
    service = mutation(sales_db)
    await service.create_sale(
        SaleCreateDTO(
            menu_item_id=11,
            quantity_sold=2,
            sales_channel="Delivery",
            sale_timestamp=datetime(2026, 4, 20, 1, tzinfo=timezone.utc),
        )
    )
    await service.create_sale(
        SaleCreateDTO(
            menu_item_id=12,
            quantity_sold=3,
            sales_channel=None,
            sale_timestamp=datetime(2026, 4, 21, 12),
        )
    )
    query = SalesQueryService(sales_db, 1, "basic", None)
    assert await query.get_sales_date_bounds() == (date(2026, 4, 19), date(2026, 4, 21))
    assert len(await query.get_sales_data()) == 2
    assert await query.get_sales_data(menu_item_ids=[]) == []
    rows = await query.get_sales_data(
        start_date=date(2026, 4, 19),
        end_date=date(2026, 4, 19),
        sales_channels=["Delivery"],
    )
    assert len(rows) == 1 and rows[0]["revenue"] == 20
    assert await SalesQueryService(sales_db, 2, "full", None).get_sales_data() == []
    response = await query.export_sales_excel(menu_item_ids=[12])
    contents = b"".join([chunk async for chunk in response.body_iterator])
    workbook = openpyxl.load_workbook(BytesIO(contents))
    assert list(workbook.active.values)[1] == (
        "2026-04-21T12:00:00",
        "Fries",
        3,
        None,
        9,
    )


@pytest.mark.asyncio
async def test_sale_writes_follow_outer_transaction(sales_db):
    await mutation(sales_db).create_sale(
        SaleCreateDTO(menu_item_id=11, quantity_sold=2, sales_channel=None)
    )
    await sales_db.rollback()
    assert (await sales_db.scalars(select(Sales))).all() == []


@pytest.mark.asyncio
async def test_quality_alerts_use_real_rows_and_deduplicate(sales_db):
    service = SalesQualityService(sales_db, 1, "basic", None)
    assert await service.check_sales_data_quality() == []
    now = datetime.utcnow()
    sales_db.add_all(
        [
            Sales(
                restaurant_id=1,
                menu_item_id=11,
                quantity_sold=q,
                sale_timestamp=now,
                sales_channel=None if q == 0 else "Delivery",
            )
            for q in [0, 1, 1, 1, 1, 1, 1, 1, 100]
        ]
    )
    await sales_db.flush()
    alerts = await service.check_sales_data_quality()
    assert {a.alert_type for a in alerts} == {
        "DataQuality:NullOrZeroQuantity",
        "DataQuality:MissingChannel",
        "DataQuality:QuantityOutlier",
    }
    assert await service.check_sales_data_quality() == []


@pytest.mark.asyncio
async def test_observations_load_and_censoring(sales_db):
    observations = await DemandObservations.load(sales_db, 1)
    assert observations.status(date(2026, 4, 20)) == "unknown"
    observations = DemandObservations(
        {
            "sales_history_coverage": {
                "start_date": "2026-04-19",
                "end_date": "2026-04-21",
            },
            "sales_observations": {"2026-04-20": "stockout", "2026-04-22": "closed"},
        }
    )
    assert observations.status(date(2026, 4, 19)) == "complete"
    assert observations.quality(date(2026, 4, 19), date(2026, 4, 22))["review_required"]
    assert not observations.quality(date(2026, 4, 22), date(2026, 4, 22))[
        "review_required"
    ]
