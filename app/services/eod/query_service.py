"""Tenant-scoped EOD inspection; constructing a query does not build job engines."""

from datetime import date
from typing import Any, Dict, Optional
from app.repositories.eod.eod_run_ledger_repo import EODRunLedgerRepository
from app.repositories.forecasting.forecast_run_ledger_repo import ForecastRunLedgerRepository
from app.repositories.eod.eod_purchase_order_suggestion_repo import (
    EODPurchaseOrderSuggestionRepository,
)
from app.repositories.inventory.inventory_deduction_discrepancies_repo import (
    InventoryDeductionDiscrepancyRepository,
)
from app.repositories.inventory.inventory_usage_log_repo import InventoryUsageLogRepository
from app.repositories.purchasing.purchase_orders_repo import PurchaseOrderRepository
from app.services.eod.summary import (
    build_run_status,
    build_forecast_summary,
    build_downstream_actions,
    build_operator_guidance,
)


class EODQueryService:
    def __init__(self, db, restaurant_id, subscription_tier=None, employee_id=None):
        self.ledger_repo = EODRunLedgerRepository(db, restaurant_id)
        self.forecast_run_ledger_repo = ForecastRunLedgerRepository(db, restaurant_id)
        self.po_suggestion_repo = EODPurchaseOrderSuggestionRepository(
            db, restaurant_id
        )
        self.discrepancy_repo = InventoryDeductionDiscrepancyRepository(
            db, restaurant_id
        )
        self.inventory_usage_log_repo = InventoryUsageLogRepository(db, restaurant_id)
        self.purchase_order_repo = PurchaseOrderRepository(db, restaurant_id)

    async def get_eod_run_summary(
        self, run_date: Optional[date] = None
    ) -> Optional[Dict[str, Any]]:
        latest_ledger = await self.ledger_repo.get_latest()
        ledger = (
            await self.ledger_repo.get_by_date(run_date) if run_date else latest_ledger
        )
        if not ledger:
            return None

        effective_run_date = ledger.run_date
        latest_run_date = getattr(latest_ledger, "run_date", None)
        is_historical = bool(latest_run_date and effective_run_date < latest_run_date)
        reference_id = int(effective_run_date.strftime("%Y%m%d"))
        forecast_ledger = await self.forecast_run_ledger_repo.get_one_by(
            {"run_date": effective_run_date}
        )
        po_suggestions = await self.po_suggestion_repo.list_by_run_date(
            effective_run_date
        )
        discrepancies = await self.discrepancy_repo.get_open_by_reference(
            reference_type="eod_sales",
            reference_id=reference_id,
        )
        run_status, status_message = build_run_status(
            ledger, is_historical=is_historical
        )

        durations = getattr(ledger, "durations", None) or {}
        errors = getattr(ledger, "errors", None) or []

        stages = [
            {
                "stage": "sales_deducted",
                "completed": bool(getattr(ledger, "sales_deducted", False)),
                "duration_ms": durations.get("sales_deducted"),
            },
            {
                "stage": "forecast_completed",
                "completed": bool(getattr(ledger, "forecast_completed", False)),
                "duration_ms": durations.get("forecast_completed"),
            },
            {
                "stage": "reorder_completed",
                "completed": bool(getattr(ledger, "reorder_completed", False)),
                "duration_ms": durations.get("reorder_completed"),
            },
            {
                "stage": "po_written",
                "completed": bool(getattr(ledger, "po_written", False)),
                "duration_ms": durations.get("po_written"),
            },
            {
                "stage": "finalized",
                "completed": bool(getattr(ledger, "finalized", False)),
                "duration_ms": None,
            },
        ]

        forecast_summary = build_forecast_summary(
            effective_run_date,
            forecast_ledger,
            is_historical=is_historical,
        )
        purchase_orders_created = (
            await self.purchase_order_repo.count_eod_auto_orders_for_run_date(
                effective_run_date
            )
        )

        return {
            "run_date": effective_run_date,
            "is_historical": is_historical,
            "status": run_status,
            "status_message": status_message,
            "finalized": bool(getattr(ledger, "finalized", False)),
            "running": bool(getattr(ledger, "running", False)),
            "started_at": getattr(ledger, "started_at", None),
            "finished_at": getattr(ledger, "finished_at", None),
            "stages": stages,
            "errors": [
                {
                    "stage": str(error.get("stage") or "unknown"),
                    "message": str(error.get("message") or "Unknown error"),
                    "ts": error.get("ts") or error.get("timestamp"),
                }
                for error in errors
            ],
            "forecast": forecast_summary,
            "downstream": build_downstream_actions(
                ledger=ledger,
                run_status=run_status,
                forecast_summary=forecast_summary,
                discrepancy_count=len(discrepancies),
                is_historical=is_historical,
            ),
            "counts": {
                "sales_usage_log_count": await self.inventory_usage_log_repo.count_for_reference(
                    "eod_sales",
                    reference_id,
                ),
                "forecast_menu_items_processed": int(
                    getattr(forecast_ledger, "menu_items_processed", 0) or 0
                ),
                "purchase_order_suggestion_count": len(po_suggestions),
                "purchase_orders_created": purchase_orders_created,
                "open_discrepancy_count": len(discrepancies),
            },
            "repair_targets": [
                {
                    "alert_id": discrepancy.alert_id,
                    "ingredient_id": discrepancy.ingredient_id,
                    "batch_recipe_id": discrepancy.batch_recipe_id,
                    "item_name": discrepancy.item_name,
                    "message": discrepancy.message,
                    "shortfall_quantity": float(discrepancy.shortfall_quantity or 0),
                    "unit": discrepancy.unit,
                }
                for discrepancy in discrepancies
            ],
            "guidance": build_operator_guidance(
                run_status=run_status,
                forecast_summary=forecast_summary,
                errors=errors,
                discrepancy_count=len(discrepancies),
                purchase_order_suggestion_count=len(po_suggestions),
                purchase_orders_created=purchase_orders_created,
                is_historical=is_historical,
            ),
        }
