from datetime import datetime, date, time
from decimal import Decimal
from typing import Any, Dict, List, Optional
from io import BytesIO
from uuid import uuid4
import csv
import openpyxl
from openpyxl.styles import Protection
from openpyxl.utils import get_column_letter
from fastapi import UploadFile, HTTPException
from app.repositories.sales.sales_repo import SalesRepository
from app.repositories.catalog.menu_items_repo import MenuItemRepository
from app.repositories.restaurant.restaurants_repo import RestaurantRepository
from app.repositories.platform.activity_logs_repo import ActivityLogRepository
from app.utils.activity_logging import record_activity
from app.utils.logger_helpers import log_method
from app.schemas.sales.sales_dto import EodSalesEntriesIn, SaleOut, SalesUploadResponse


class SalesImportService:
    """CSV/XLSX and manual imports share date/channel replacement rules.

    Importing some sale rows never asserts complete or uncensored daily demand.
    """

    def __init__(self, db, restaurant_id, subscription_tier, employee_id):
        self.db = db
        self.restaurant_id = restaurant_id
        self.subscription_tier = subscription_tier
        self.employee_id = employee_id
        self.sales_repo = SalesRepository(db, restaurant_id)
        self.menu_repo = MenuItemRepository(db, restaurant_id)
        self.restaurant_repo = RestaurantRepository(db, restaurant_id)
        self.activity_log_repo = ActivityLogRepository(db, restaurant_id, employee_id)

    async def log_activity(self, action, details=None):
        await record_activity(self.activity_log_repo, action, details)

    def _normalize_headers(self, headers):
        return [
            header.strip().lower() if isinstance(header, str) else header
            for header in (headers or [])
        ]

    def _validate_sales_upload_headers(self, headers):
        header_set = {header for header in headers if header}
        missing_columns = []

        if not ({"menu_item_id", "menu_item_name"} & header_set):
            missing_columns.append("menu_item_id or menu_item_name")
        if "quantity_sold" not in header_set:
            missing_columns.append("quantity_sold")
        if "sale_timestamp" not in header_set:
            missing_columns.append("sale_timestamp")

        if missing_columns:
            raise ValueError(f"Missing required columns: {', '.join(missing_columns)}")

    def _serialize_sales_row(self, row: Dict[str, Any]) -> Dict[str, Any]:
        serialized = {}
        for key, value in row.items():
            if isinstance(value, (datetime, date)):
                serialized[key] = value.isoformat()
            elif isinstance(value, Decimal):
                serialized[key] = str(value)
            elif value is None or isinstance(value, (str, int, float, bool)):
                serialized[key] = value
            else:
                serialized[key] = str(value)
        return serialized

    def _clean_sales_channel(self, value: Any) -> Optional[str]:
        if value is None:
            return None
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned or None
        return str(value)

    def _to_sale_out(self, sale: Any) -> SaleOut:
        sale_timestamp = getattr(sale, "sale_timestamp", None)
        timestamp_iso = sale_timestamp.isoformat() if sale_timestamp else None
        return SaleOut(
            sale_id=getattr(sale, "sale_id", getattr(sale, "id", None)),
            menu_item_id=getattr(sale, "menu_item_id", None),
            quantity_sold=getattr(sale, "quantity_sold", 0),
            sales_channel=getattr(sale, "sales_channel", None),
            sale_timestamp=timestamp_iso,
        )

    def _build_sales_upload_response(
        self,
        *,
        source: str,
        overwrite: bool,
        attempted_rows: int,
        inserted_sales: List[Any],
        duplicate_rows: int,
        overwritten_rows: int,
        row_errors: List[Dict[str, Any]],
        date_channels: Dict[date, set],
    ) -> SalesUploadResponse:
        sale_dates = sorted(day.isoformat() for day in date_channels.keys())
        channels = sorted(
            {channel for values in date_channels.values() for channel in values},
            key=lambda value: "" if value is None else str(value).lower(),
        )
        data = [self._to_sale_out(sale) for sale in inserted_sales]
        skipped_rows = max(attempted_rows - len(inserted_sales), 0)

        if attempted_rows == 0:
            message = "No sales rows were found to import."
        else:
            message = f"Imported {len(inserted_sales)} of {attempted_rows} sales rows."
            if skipped_rows:
                message += (
                    f" Skipped {skipped_rows} row{'s' if skipped_rows != 1 else ''}."
                )
            if overwritten_rows:
                message += f" Replaced {overwritten_rows} existing row{'s' if overwritten_rows != 1 else ''}."

        return SalesUploadResponse(
            import_id=str(uuid4()),
            source=source,
            overwrite=overwrite,
            attempted_rows=attempted_rows,
            inserted_rows=len(inserted_sales),
            skipped_rows=skipped_rows,
            duplicate_rows=duplicate_rows,
            overwritten_rows=overwritten_rows,
            sale_dates=sale_dates,
            channels=channels,
            row_errors=row_errors,
            message=message,
            data=data,
        )

    @log_method("Upload Sales Data")
    async def upload_sales_data(
        self, file: UploadFile, overwrite: bool = False
    ) -> SalesUploadResponse:
        contents = await file.read()
        parsed_rows = []
        filename = (file.filename or "").lower()

        if filename.endswith(".csv"):
            decoded = contents.decode("utf-8-sig")
            raw_lines = decoded.splitlines()
            reader = csv.DictReader(raw_lines)
            if not reader.fieldnames:
                raise ValueError("Sales upload file is empty.")
            reader.fieldnames = self._normalize_headers(reader.fieldnames)
            self._validate_sales_upload_headers(reader.fieldnames)

            for row_number, row in enumerate(reader, start=2):
                normalized_row = {}
                for key, value in (row or {}).items():
                    if key is None:
                        continue
                    normalized_key = (
                        key.strip().lower() if isinstance(key, str) else key
                    )
                    normalized_row[normalized_key] = (
                        value.strip() if isinstance(value, str) else value
                    )
                parsed_rows.append({"row_number": row_number, "row": normalized_row})

        elif filename.endswith(".xlsx"):
            workbook = openpyxl.load_workbook(
                filename=BytesIO(contents), read_only=True
            )
            sheet = workbook.active
            try:
                headers = self._normalize_headers(
                    next(sheet.iter_rows(min_row=1, max_row=1, values_only=True))
                )
            except StopIteration as exc:
                raise ValueError("Sales upload file is empty.") from exc
            self._validate_sales_upload_headers(headers)

            for row_number, row in enumerate(
                sheet.iter_rows(min_row=2, values_only=True), start=2
            ):
                parsed_rows.append(
                    {"row_number": row_number, "row": dict(zip(headers, row))}
                )

        else:
            raise ValueError("Unsupported file format. Please upload CSV or XLSX.")

        attempted_rows = len(parsed_rows)
        row_errors = []
        duplicate_rows = 0
        date_channels = {}
        valid_sales_rows = []
        seen_rows = set()
        menu_item_cache_by_id = {}
        menu_item_cache_by_name = {}

        restaurant = None
        for parsed in parsed_rows:
            row_number = parsed["row_number"]
            row = parsed["row"]

            quantity_raw = row.get("quantity_sold")
            if quantity_raw in (None, ""):
                continue

            try:
                quantity_decimal = Decimal(str(quantity_raw))
            except Exception:
                row_errors.append(
                    {
                        "row_number": row_number,
                        "code": "invalid_quantity",
                        "message": "quantity_sold must be a whole number.",
                        "row_data": self._serialize_sales_row(row),
                    }
                )
                continue

            if not quantity_decimal.is_finite():
                row_errors.append(
                    {
                        "row_number": row_number,
                        "code": "invalid_quantity",
                        "message": "quantity_sold must be a finite whole number.",
                        "row_data": self._serialize_sales_row(row),
                    }
                )
                continue

            if quantity_decimal <= 0:
                continue

            if quantity_decimal != quantity_decimal.to_integral_value():
                row_errors.append(
                    {
                        "row_number": row_number,
                        "code": "invalid_quantity",
                        "message": "quantity_sold must be a whole number.",
                        "row_data": self._serialize_sales_row(row),
                    }
                )
                continue

            quantity = int(quantity_decimal)
            timestamp_raw = row.get("sale_timestamp")
            if timestamp_raw in (None, ""):
                row_errors.append(
                    {
                        "row_number": row_number,
                        "code": "missing_sale_timestamp",
                        "message": "sale_timestamp is required for every uploaded sales row.",
                        "row_data": self._serialize_sales_row(row),
                    }
                )
                continue

            try:
                if isinstance(timestamp_raw, datetime):
                    sale_time = timestamp_raw
                elif isinstance(timestamp_raw, date):
                    sale_time = datetime.combine(timestamp_raw, time.min)
                else:
                    sale_time = datetime.fromisoformat(str(timestamp_raw).strip())
            except Exception:
                row_errors.append(
                    {
                        "row_number": row_number,
                        "code": "invalid_sale_timestamp",
                        "message": "sale_timestamp must be a valid ISO datetime.",
                        "row_data": self._serialize_sales_row(row),
                    }
                )
                continue

            sales_channel = self._clean_sales_channel(row.get("sales_channel"))
            if sales_channel is not None and len(sales_channel) > 50:
                row_errors.append(
                    {
                        "row_number": row_number,
                        "code": "invalid_channel",
                        "message": "sales_channel must be at most 50 characters.",
                        "row_data": self._serialize_sales_row(row),
                    }
                )
                continue
            menu_item_name = str(row.get("menu_item_name") or "").strip()
            menu_item = None

            if row.get("menu_item_id") not in (None, ""):
                try:
                    menu_item_id_decimal = Decimal(str(row.get("menu_item_id")))
                    if menu_item_id_decimal != menu_item_id_decimal.to_integral_value():
                        raise ValueError()
                    resolved_menu_item_id = int(menu_item_id_decimal)
                except Exception:
                    row_errors.append(
                        {
                            "row_number": row_number,
                            "code": "invalid_menu_item_id",
                            "message": "menu_item_id must be a whole number when provided.",
                            "row_data": self._serialize_sales_row(row),
                        }
                    )
                    continue

                if resolved_menu_item_id not in menu_item_cache_by_id:
                    menu_item_cache_by_id[resolved_menu_item_id] = (
                        await self.menu_repo.get_by_id(resolved_menu_item_id)
                    )
                menu_item = menu_item_cache_by_id[resolved_menu_item_id]
            elif menu_item_name:
                normalized_name = menu_item_name.lower()
                if normalized_name not in menu_item_cache_by_name:
                    menu_item_cache_by_name[normalized_name] = (
                        await self.menu_repo.get_by_name(menu_item_name)
                    )
                menu_item = menu_item_cache_by_name[normalized_name]
            else:
                row_errors.append(
                    {
                        "row_number": row_number,
                        "code": "missing_menu_item",
                        "message": "Each row must include either menu_item_id or menu_item_name.",
                        "row_data": self._serialize_sales_row(row),
                    }
                )
                continue

            if (
                not menu_item
                or getattr(menu_item, "restaurant_id", None) != self.restaurant_id
            ):
                row_errors.append(
                    {
                        "row_number": row_number,
                        "code": "menu_item_not_found",
                        "message": "The referenced menu item could not be found for this restaurant.",
                        "row_data": self._serialize_sales_row(row),
                    }
                )
                continue

            menu_item_id = getattr(
                menu_item, "menu_item_id", getattr(menu_item, "id", None)
            )
            from datetime import timezone

            normalized_time = (
                sale_time.astimezone(timezone.utc).replace(tzinfo=None)
                if sale_time.tzinfo
                else sale_time
            )
            duplicate_key = (menu_item_id, sales_channel, normalized_time.isoformat())
            if duplicate_key in seen_rows:
                duplicate_rows += 1
                continue

            seen_rows.add(duplicate_key)
            if sale_time.tzinfo is not None:
                from app.utils.business_date import trading_date
                from datetime import timezone

                if restaurant is None:
                    restaurant = await self.restaurant_repo.get_by_id(
                        self.restaurant_id
                    )
                sale_date = trading_date(sale_time, restaurant)
                sale_time = sale_time.astimezone(timezone.utc).replace(tzinfo=None)
            else:
                sale_date = sale_time.date()
            date_channels.setdefault(sale_date, set()).add(sales_channel)
            valid_sales_rows.append(
                {
                    "menu_item_id": menu_item_id,
                    "quantity_sold": quantity,
                    "sales_channel": sales_channel,
                    "sale_timestamp": sale_time,
                    "business_date": sale_date,
                }
            )

        inserted_sales, overwritten_rows = await self._persist_import(
            valid_sales_rows, date_channels, overwrite
        )
        response = self._build_sales_upload_response(
            source="file",
            overwrite=overwrite,
            attempted_rows=attempted_rows,
            inserted_sales=inserted_sales,
            duplicate_rows=duplicate_rows,
            overwritten_rows=overwritten_rows,
            row_errors=row_errors,
            date_channels=date_channels,
        )
        await self.log_activity(
            "upload_sales_data",
            {
                "import_id": response.import_id,
                "source": response.source,
                "overwrite": overwrite,
                "attempted_rows": response.attempted_rows,
                "inserted_rows": response.inserted_rows,
                "skipped_rows": response.skipped_rows,
                "duplicate_rows": response.duplicate_rows,
                "overwritten_rows": response.overwritten_rows,
                "row_error_count": len(response.row_errors),
            },
        )
        return response

    @log_method("Upload Sales Entries (Manual JSON)")
    async def upload_sales_entries(
        self, payload: EodSalesEntriesIn
    ) -> SalesUploadResponse:
        """Insert manual EOD sales entries for a single date."""
        try:
            sale_date = datetime.fromisoformat(payload.sale_date).date()
        except Exception:
            raise ValueError("Invalid sale_date; expected YYYY-MM-DD")

        attempted_rows = len(payload.entries)
        row_errors = []
        duplicate_rows = 0
        date_channels = {}
        valid_sales_rows = []
        seen_rows = set()
        sale_time = datetime.combine(sale_date, time.min)

        for row_number, entry in enumerate(payload.entries, start=1):
            entry_data = (
                entry.model_dump() if hasattr(entry, "model_dump") else entry.dict()
            )
            quantity = int(entry.quantity_sold or 0)
            if quantity <= 0:
                continue

            sales_channel = self._clean_sales_channel(entry.sales_channel)
            duplicate_key = (entry.menu_item_id, sales_channel)
            if duplicate_key in seen_rows:
                duplicate_rows += 1
                continue

            seen_rows.add(duplicate_key)
            item = await self.menu_repo.get_by_id(entry.menu_item_id)
            if not item or getattr(item, "restaurant_id", None) != self.restaurant_id:
                row_errors.append(
                    {
                        "row_number": row_number,
                        "code": "menu_item_not_found",
                        "message": "The referenced menu item could not be found for this restaurant.",
                        "row_data": self._serialize_sales_row(entry_data),
                    }
                )
                continue

            date_channels.setdefault(sale_date, set()).add(sales_channel)
            valid_sales_rows.append(
                {
                    "menu_item_id": entry.menu_item_id,
                    "quantity_sold": quantity,
                    "sales_channel": sales_channel,
                    "sale_timestamp": sale_time,
                    "business_date": sale_date,
                }
            )

        inserted, overwritten_rows = await self._persist_import(
            valid_sales_rows, date_channels, bool(payload.overwrite)
        )
        response = self._build_sales_upload_response(
            source="manual",
            overwrite=bool(payload.overwrite),
            attempted_rows=attempted_rows,
            inserted_sales=inserted,
            duplicate_rows=duplicate_rows,
            overwritten_rows=overwritten_rows,
            row_errors=row_errors,
            date_channels=date_channels,
        )
        await self.log_activity(
            "upload_sales_manual",
            {
                "import_id": response.import_id,
                "sale_date": payload.sale_date,
                "overwrite": bool(payload.overwrite),
                "attempted_rows": response.attempted_rows,
                "inserted_rows": response.inserted_rows,
                "skipped_rows": response.skipped_rows,
                "duplicate_rows": response.duplicate_rows,
                "overwritten_rows": response.overwritten_rows,
                "row_error_count": len(response.row_errors),
            },
        )
        return response

    @log_method("Generating Sales Upload Template")
    async def generate_sales_upload_template_xlsx(
        self, default_date: Optional[str] = None
    ) -> BytesIO:
        menu_items = await self.menu_repo.get_all()
        active_menu_items = [item for item in menu_items if item.is_active]
        restaurant_settings = await self.restaurant_repo.get_settings()
        sales_channels = restaurant_settings["sales_channels"]

        workbook = openpyxl.Workbook()
        sheet = workbook.active
        sheet.title = "Sales Upload Template"

        headers = [
            "menu_item_id",
            "menu_item_name",
            "quantity_sold",
            "sales_channel",
            "sale_timestamp",
        ]
        sheet.append(headers)

        if default_date is None:
            default_date = datetime.utcnow().strftime("%Y-%m-%dT00:00:00")

        # Append all rows first
        for item in active_menu_items:
            for channel in sales_channels:
                sheet.append([item.menu_item_id, item.name, "", channel, default_date])

        total_rows = sheet.max_row
        total_cols = len(headers)

        # Lock all cells by default
        for row in range(1, total_rows + 1):
            for col in range(1, total_cols + 1):
                sheet.cell(row=row, column=col).protection = Protection(locked=True)

        # Unlock quantity_sold column cells (column 3), skipping header
        for row in range(2, total_rows + 1):
            sheet.cell(row=row, column=3).protection = Protection(locked=False)

        # Set column widths based on max content length per column
        for col_idx, header in enumerate(headers, start=1):
            max_length = len(header)
            col_letter = get_column_letter(col_idx)
            for row in range(1, total_rows + 1):
                cell_value = sheet.cell(row=row, column=col_idx).value
                if cell_value:
                    max_length = max(max_length, len(str(cell_value)))
            sheet.column_dimensions[col_letter].width = max_length + 2

        # Protect the sheet
        sheet.protection.sheet = True
        sheet.protection.password = "restaurant"
        sheet.protection.enable()

        stream = BytesIO()
        workbook.save(stream)
        stream.seek(0)
        return stream

    async def _persist_import(self, rows, date_channels, overwrite):
        if not rows:
            return [], 0
        async with self.db.begin_nested():
            await self.restaurant_repo.lock_tenant()
            for item_id in sorted({row["menu_item_id"] for row in rows}):
                if not await self.menu_repo.get_by_id(item_id, for_update=True):
                    raise HTTPException(
                        status_code=400,
                        detail="Imported menu item no longer exists for this restaurant",
                    )
            overwritten = 0
            for day, channels in sorted(date_channels.items()):
                existing = (
                    await self.sales_repo.get_sales_for_date_and_channels_for_update(
                        day, list(channels)
                    )
                )
                if existing and not overwrite:
                    raise HTTPException(
                        status_code=409,
                        detail="Sales already exist for one or more date/channel combinations. Confirm overwrite to replace those channels.",
                    )
            if overwrite:
                for day, channels in sorted(date_channels.items()):
                    overwritten += (
                        await self.sales_repo.delete_sales_for_date_and_channels(
                            day, list(channels)
                        )
                    )
            inserted = await self.sales_repo.create_many(rows)
            return inserted, overwritten
