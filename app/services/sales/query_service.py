"""Actual-sales exploration and import conflict reads."""

from datetime import date, datetime
from typing import Optional, List, Sequence
from fastapi import HTTPException
from app.repositories.sales.sales_repo import SalesRepository
from app.repositories.catalog.menu_items_repo import MenuItemRepository
from app.utils.logger_helpers import log_method


class SalesQueryService:
    def __init__(self, db, restaurant_id, subscription_tier, employee_id):
        self.restaurant_id = restaurant_id
        self.subscription_tier = subscription_tier
        self.sale_repo = SalesRepository(db, restaurant_id)
        self.sales_repo = self.sale_repo
        self.menu_repo = MenuItemRepository(db, restaurant_id)

    @log_method("Get sales data")
    async def get_sales_data(
        self,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        menu_item_ids: Optional[List[int]] = None,
        sales_channels: Optional[List[str]] = None,
    ) -> List[dict]:
        sales = await self.sale_repo.get_sales_between_dates(start_date, end_date)

        # Filter sales by menu_item_ids if given
        if menu_item_ids is not None:
            sales = [s for s in sales if s.menu_item_id in menu_item_ids]

        # Filter sales by sales_channels if given
        if sales_channels is not None:
            sales = [s for s in sales if s.sales_channel in sales_channels]

        menu_item_ids_in_sales = {s.menu_item_id for s in sales}
        menu_items = await self.menu_repo.get_by_ids(list(menu_item_ids_in_sales))
        menu_lookup = {
            m.menu_item_id: m for m in menu_items if getattr(m, "is_active", True)
        }

        results = []
        for sale in sales:
            item = menu_lookup.get(sale.menu_item_id)
            if not item:
                continue
            revenue = float(sale.quantity_sold) * float(item.price)
            results.append(
                {
                    "sale_id": sale.sale_id,
                    "sale_timestamp": sale.sale_timestamp.isoformat(),
                    "menu_item_id": item.menu_item_id,
                    "menu_item_name": item.name,
                    "quantity_sold": sale.quantity_sold,
                    "sales_channel": sale.sales_channel,
                    "revenue": revenue,
                }
            )

        return results

    @log_method("Get Sales Excel")
    async def export_sales_excel(
        self,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        menu_item_ids: Optional[List[int]] = None,
        sales_channels: Optional[List[str]] = None,
    ):
        import io
        from openpyxl import Workbook
        from fastapi.responses import StreamingResponse

        sales_data = await self.get_sales_data(
            start_date=start_date,
            end_date=end_date,
            menu_item_ids=menu_item_ids,
            sales_channels=sales_channels,
        )

        wb = Workbook()
        ws = wb.active
        ws.title = "Sales Explorer Data"
        ws.append(["Date", "Menu Item", "Quantity Sold", "Channel", "Revenue"])

        for row in sales_data:
            ws.append(
                [
                    row["sale_timestamp"],
                    row["menu_item_name"],
                    row["quantity_sold"],
                    row["sales_channel"],
                    row["revenue"],
                ]
            )

        stream = io.BytesIO()
        wb.save(stream)
        stream.seek(0)

        headers = {
            "Content-Disposition": 'attachment; filename="sales_explorer_data.xlsx"'
        }

        return StreamingResponse(
            stream,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers=headers,
        )

    @log_method("Get Sales Date Range")
    async def get_sales_date_bounds(self):
        return await self.sale_repo.get_sales_date_bounds()

    @log_method("Check sales conflicts by date/channels")
    async def check_sales_conflicts(
        self, sale_date: str, channels: Optional[Sequence[str]] = None
    ):
        """Return per-channel counts for a date, to support client confirmation UX.
        channels: if provided, filter to those channels; use the string 'null' to represent None.
        """
        try:
            d = datetime.fromisoformat(sale_date).date()
        except Exception:
            raise HTTPException(
                status_code=400, detail="Invalid sale_date; expected YYYY-MM-DD"
            )

        # If channels not provided, return counts for all channels present
        if not channels:
            rows = await self.sales_repo.get_sales_channels_counts_for_date(d)
            return {
                "sale_date": sale_date,
                "conflicts": {
                    (ch if ch is not None else None): cnt for ch, cnt in rows
                },
            }
        # Normalize 'null' -> None
        norm_channels = [None if ch.lower() == "null" else ch for ch in channels]
        exists = await self.sales_repo.sales_exist_for_date_and_channels(
            d, norm_channels
        )
        if not exists:
            return {"sale_date": sale_date, "conflicts": {}}
        # Return counts but filtered to requested channels
        rows = await self.sales_repo.get_sales_channels_counts_for_date(d)
        filtered = {
            (ch if ch is not None else None): cnt
            for ch, cnt in rows
            if (ch in norm_channels) or (ch is None and None in norm_channels)
        }
        return {"sale_date": sale_date, "conflicts": filtered}
