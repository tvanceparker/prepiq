"""Reconcile actual sales through inventory's canonical usage and movement rules."""

from datetime import date, datetime
from decimal import Decimal
from typing import List
from app.core.logging import logger
from app.repositories.sales.sales_repo import SalesRepository
from app.repositories.sales.orders_repo import OrdersRepository
from app.services.inventory.deduction_service import InventoryDeductionHelper


class SalesDeductionStage:
    def __init__(
        self, db, restaurant_id, subscription_tier, employee_id=None, *, ledger_repo
    ):
        self.sales_repo = SalesRepository(db, restaurant_id)
        self.order_repo = OrdersRepository(db, restaurant_id)
        self.inventory_helper = InventoryDeductionHelper(
            db, restaurant_id, subscription_tier, employee_id
        )
        self.ledger_repo = ledger_repo

    async def aggregate_daily_sales(self, date: date) -> List[dict]:
        """
        Aggregate actual sales for a given date, and convert to a usage summary:
        - Deduct batch recipe quantities (as produced inventory items)
        - Deduct ingredients used directly in menu item recipes
        This summary is used for inventory deduction.
        """

        # Step 1: Get actual sales from POS
        sales_data = await self.sales_repo.get_by_date(date)
        if not sales_data:
            return []

        menu_items = [
            {
                "menu_item_id": sale.menu_item_id,
                "quantity": Decimal(str(sale.quantity_sold or 0)),
            }
            for sale in sales_data
        ]

        usage_summary = await self.inventory_helper.build_usage_summary(menu_items)

        for entry in usage_summary:
            entry["forecast_date"] = date

        return usage_summary

    async def deduct_ingredients_from_inventory(
        self, usage_summary: List[dict], run_date: date
    ) -> dict:
        if not usage_summary:
            return {
                "message": "No inventory deductions required.",
                "deducted_items": [],
                "updated_inventories_count": 0,
                "failures": [],
            }

        reference_id = int(run_date.strftime("%Y%m%d"))

        helper_result = await self.inventory_helper.deduct_usage_summary(
            usage_summary,
            reference_type="eod_sales",
            reference_id=reference_id,
        )

        failures = (
            helper_result.get("failures") if isinstance(helper_result, dict) else None
        )
        if failures:
            logger.warning(
                "[EOD] Inventory deduction completed with %s failures", len(failures)
            )

        deducted_items = (
            helper_result.get("deducted_items", [])
            if isinstance(helper_result, dict)
            else []
        )
        return {
            "message": "Inventory successfully deducted for sales.",
            "deducted_items": deducted_items,
            "updated_inventories_count": len(deducted_items),
            "failures": failures or [],
        }

    async def run(self, run_date, ledger) -> int:
        if ledger.sales_deducted:
            logger.debug(
                "[EOD] Skip sales_deduction already complete date=%s", run_date
            )
            return 0
        t0 = datetime.utcnow()
        usage_summary = await self.aggregate_daily_sales(run_date)
        helper_result = None
        if usage_summary:
            helper_result = await self.deduct_ingredients_from_inventory(
                usage_summary, run_date
            )
        has_failures = (
            bool(helper_result.get("failures"))
            if isinstance(helper_result, dict)
            else False
        )
        if not has_failures:
            await self.order_repo.mark_completed_orders_deducted_for_date(run_date)
        if not has_failures:
            await self.ledger_repo.mark_stage_complete(
                ledger,
                "sales_deducted",
                int((datetime.utcnow() - t0).total_seconds() * 1000),
            )
        return len(usage_summary or [])
