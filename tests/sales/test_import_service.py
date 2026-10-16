from datetime import date, datetime
from io import BytesIO
from unittest.mock import AsyncMock
import openpyxl
import pytest
from fastapi import HTTPException, UploadFile
from sqlalchemy import select
from app.db.models.sales_orm import Sales
from app.db.models.restaurants_orm import Restaurant
from app.schemas.sales.sales_dto import EodSalesEntriesIn, SalesEntryIn
from app.services.sales.import_service import SalesImportService
from app.services.sales.query_service import SalesQueryService


def service(db):
    return SalesImportService(db, 1, "basic", None)


def csv_file(rows, header="menu_item_name,quantity_sold,sales_channel,sale_timestamp"):
    return UploadFile(
        filename="sales.csv", file=BytesIO((header + "\n" + rows).encode())
    )


@pytest.mark.asyncio
async def test_import_summary_persists_only_valid_unique_rows(sales_db):
    result = await service(sales_db).upload_sales_data(
        csv_file(
            "Burger,3,Delivery,2026-04-20T12:00:00\n"
            "Burger,3,Delivery,2026-04-20T12:00:00\n"
            "Missing,2,Delivery,2026-04-20T12:30:00\n"
            "Burger,,Delivery,2026-04-20T12:45:00\n"
        )
    )
    assert (
        result.inserted_rows,
        result.attempted_rows,
        result.skipped_rows,
        result.duplicate_rows,
    ) == (1, 4, 3, 1)
    assert result.row_errors[0].code == "menu_item_not_found"
    assert result.data[0].menu_item_id == 11
    assert result.message == "Imported 1 of 4 sales rows. Skipped 3 rows."
    rows = (await sales_db.scalars(select(Sales))).all()
    assert len(rows) == 1 and rows[0].quantity_sold == 3
    # Receiving a partial file does not assert complete daily observations.
    restaurant = await sales_db.get(Restaurant, 1)
    assert "sales_history_coverage" not in restaurant.settings


@pytest.mark.asyncio
@pytest.mark.parametrize("quantity", ["NaN", "Infinity", "2.5", "oops"])
async def test_invalid_quantities_are_row_errors(sales_db, quantity):
    result = await service(sales_db).upload_sales_data(
        csv_file(f"Burger,{quantity},Delivery,2026-04-20T12:00:00\n")
    )
    assert result.inserted_rows == 0
    assert result.row_errors[0].code == "invalid_quantity"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "row,code",
    [
        ("Burger,2,Delivery,", "missing_sale_timestamp"),
        ("Burger,2,Delivery,not-a-date", "invalid_sale_timestamp"),
        (",2,Delivery,2026-04-20", "missing_menu_item"),
        ("Burger,2," + "x" * 51 + ",2026-04-20", "invalid_channel"),
    ],
)
async def test_invalid_rows_are_reported(sales_db, row, code):
    result = await service(sales_db).upload_sales_data(csv_file(row + "\n"))
    assert result.inserted_rows == 0 and result.row_errors[0].code == code


@pytest.mark.asyncio
async def test_tenant_menu_ids_cannot_be_imported(sales_db):
    result = await service(sales_db).upload_sales_data(
        csv_file(
            "21,3,,2026-04-20\n",
            "menu_item_id,quantity_sold,sales_channel,sale_timestamp",
        )
    )
    assert result.row_errors[0].code == "menu_item_not_found"
    invalid = await service(sales_db).upload_sales_data(
        csv_file(
            "1.5,3,,2026-04-20\n",
            "menu_item_id,quantity_sold,sales_channel,sale_timestamp",
        )
    )
    assert invalid.row_errors[0].code == "invalid_menu_item_id"


@pytest.mark.asyncio
async def test_offsets_share_duplicate_identity_and_store_business_date(sales_db):
    result = await service(sales_db).upload_sales_data(
        csv_file(
            "Burger,2,,2026-04-20T01:00:00Z\nBurger,2,,2026-04-19T19:00:00-06:00\n"
        )
    )
    assert result.inserted_rows == 1 and result.duplicate_rows == 1
    sale = (await sales_db.scalars(select(Sales))).one()
    assert sale.sale_timestamp == datetime(2026, 4, 20, 1)
    assert sale.business_date == date(2026, 4, 19)


@pytest.mark.asyncio
async def test_manual_conflicts_channel_overwrite_and_invalid_rows(sales_db):
    imports = service(sales_db)

    def payload(channel, qty=2, overwrite=False, item=11):
        return EodSalesEntriesIn(
            sale_date="2026-04-20",
            overwrite=overwrite,
            entries=[
                SalesEntryIn(
                    menu_item_id=item, quantity_sold=qty, sales_channel=channel
                )
            ],
        )

    await imports.upload_sales_entries(payload("Delivery"))
    await imports.upload_sales_entries(payload(None, 4))
    await SalesImportService(sales_db, 2, "full", None).upload_sales_entries(
        payload("Delivery", item=21)
    )
    with pytest.raises(HTTPException) as error:
        await imports.upload_sales_entries(payload("Delivery", 9))
    assert error.value.status_code == 409
    result = await imports.upload_sales_entries(payload("Delivery", 7, True))
    assert result.overwritten_rows == 1
    invalid = await imports.upload_sales_entries(payload("Delivery", 10, True, 999))
    assert invalid.inserted_rows == 0 and invalid.overwritten_rows == 0
    rows = (await sales_db.scalars(select(Sales))).all()
    assert sorted(s.quantity_sold for s in rows) == [2, 4, 7]
    query = SalesQueryService(sales_db, 1, "basic", None)
    assert (await query.check_sales_conflicts("2026-04-20"))["conflicts"] == {
        None: 1,
        "Delivery": 1,
    }
    assert (await query.check_sales_conflicts("2026-04-20", ["null"]))["conflicts"] == {
        None: 1
    }
    assert (await query.check_sales_conflicts("2026-04-20", ["Absent"]))[
        "conflicts"
    ] == {}
    with pytest.raises(HTTPException):
        await query.check_sales_conflicts("invalid")


@pytest.mark.asyncio
async def test_overwrite_failure_restores_deleted_sales_and_session(
    sales_db, monkeypatch
):
    imports = service(sales_db)
    file = csv_file("Burger,2,Delivery,2026-04-20\n")
    await imports.upload_sales_data(file)
    await sales_db.commit()
    create_many = imports.sales_repo.create_many

    async def fail_after_insert(rows):
        await create_many(rows)
        raise RuntimeError("downstream insert failure")

    monkeypatch.setattr(imports.sales_repo, "create_many", fail_after_insert)
    with pytest.raises(RuntimeError):
        await imports.upload_sales_data(
            csv_file("Burger,9,Delivery,2026-04-20\n"), overwrite=True
        )
    assert (await sales_db.scalars(select(Sales.quantity_sold))).all() == [2]
    monkeypatch.setattr(imports.sales_repo, "create_many", create_many)
    await imports.upload_sales_data(csv_file("Burger,3,Walk-in,2026-04-20\n"))
    assert len((await sales_db.scalars(select(Sales))).all()) == 2


@pytest.mark.asyncio
async def test_xlsx_template_roundtrip_and_outer_rollback(sales_db):
    imports = service(sales_db)
    template = await imports.generate_sales_upload_template_xlsx("2026-04-20T00:00:00")
    workbook = openpyxl.load_workbook(template)
    sheet = workbook.active
    assert sheet.max_row == 5
    assert sheet.cell(2, 1).protection.locked and not sheet.cell(2, 3).protection.locked
    sheet.cell(2, 3).value = 5
    stream = BytesIO()
    workbook.save(stream)
    stream.seek(0)
    response = await imports.upload_sales_data(
        UploadFile(filename="sales.xlsx", file=stream)
    )
    assert response.inserted_rows == 1 and response.attempted_rows == 4
    await sales_db.rollback()
    assert (await sales_db.scalars(select(Sales))).all() == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "filename,contents",
    [("sales.pdf", b"x"), ("sales.csv", b""), ("sales.csv", b"name,quantity\nx,2")],
)
async def test_invalid_files_rejected(sales_db, filename, contents):
    with pytest.raises(ValueError):
        await service(sales_db).upload_sales_data(
            UploadFile(filename=filename, file=BytesIO(contents))
        )
