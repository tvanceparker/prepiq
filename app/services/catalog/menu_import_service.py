"""File ingestion delegates each valid row to the canonical menu writer."""
import csv
from io import BytesIO, StringIO
import openpyxl
from fastapi import UploadFile
from app.core.logging import logger
from app.services.catalog.menu_service import MenuService
from app.utils.logger_helpers import log_method


class MenuImportService:
    def __init__(self, db, restaurant_id, subscription_tier, employee_id):
        self.menu = MenuService(db, restaurant_id, subscription_tier, employee_id)

    @log_method("Upload Bulk Menu Items")
    async def upload_menu_items_csv(self, file: UploadFile):
        contents = await file.read()
        filename = (file.filename or "").lower()
        if filename.endswith(".csv"):
            reader = csv.DictReader(StringIO(contents.decode("utf-8-sig")))
            reader.fieldnames = [str(header).strip().lower() for header in (reader.fieldnames or [])]
            rows = reader
        elif filename.endswith(".xlsx"):
            workbook = openpyxl.load_workbook(BytesIO(contents), read_only=True)
            try:
                sheet = workbook.active
                values = sheet.iter_rows(values_only=True)
                headers = [str(value).strip().lower() if value is not None else "" for value in next(values, ())]
                rows = [dict(zip(headers, row)) for row in values]
            finally:
                workbook.close()
        else:
            raise ValueError("Unsupported file format. Please upload CSV or XLSX.")
        created = []
        for row in rows:
            try:
                item = await self.menu.create_menu_item({
                    "name": row["name"], "category": row.get("category"), "price": float(row["price"]),
                    "is_active": str(row.get("is_active", "1")).lower() in {"1", "true", "yes"}},
                    activity_action="upload_menu_item")
                created.append(item)
            except Exception:
                logger.exception("Failed to process menu item row")
        return created
