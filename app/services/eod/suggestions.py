"""Persist and restore complete recommendation snapshots, including review constraints."""

from app.core.logging import logger
from app.repositories.eod.eod_purchase_order_suggestion_repo import (
    EODPurchaseOrderSuggestionRepository,
)
from app.services.forecasting.snapshot import decode


class SuggestionStore:
    def __init__(self, db, restaurant_id):
        self.po_suggestion_repo = EODPurchaseOrderSuggestionRepository(
            db, restaurant_id
        )

    async def persist(self, run_date, suggestions):
        await self.po_suggestion_repo.replace_for_run_date(
            run_date, list(suggestions or [])
        )

    async def load(
        self,
        run_date,
    ):
        persisted_rows = await self.po_suggestion_repo.list_by_run_date(run_date)
        suggestions = [
            (
                decode(row.suggestion_snapshot)
                if isinstance(getattr(row, "suggestion_snapshot", None), dict)
                else {
                    "review_required": True,
                    "explanation": {
                        "review_required": True,
                        "warnings": [
                            "Legacy suggestion lacks saved pack and cadence constraints; regenerate before ordering"
                        ],
                    },
                    "ingredient_id": row.ingredient_id,
                    "ingredient_supplier_id": row.ingredient_supplier_id,
                    "supplier_id": row.supplier_id,
                    "lead_demand": float(row.lead_demand),
                    "shelf_demand": float(row.shelf_demand),
                    "forecast_unit": row.forecast_unit,
                    "converted_quantity_needed": float(row.converted_quantity_needed),
                    "suggested_packs_to_order": row.suggested_packs_to_order,
                    "total_quantity_ordered": float(row.total_quantity_ordered),
                    "supplier_unit": row.supplier_unit,
                    "inventory_unit": row.inventory_unit,
                    "lead_time_days": row.lead_time_days,
                    "shelf_life_days": row.shelf_life_days,
                    "pack_size": row.pack_size,
                    "quantity_per_pack_item": float(row.quantity_per_pack_item),
                    "min_order_quantity": float(row.min_order_quantity),
                }
            )
            for row in persisted_rows
        ]
        if suggestions:
            logger.info(
                "[EOD] Loaded persisted purchase order suggestions run_date=%s count=%s",
                run_date,
                len(suggestions),
            )
        return suggestions
