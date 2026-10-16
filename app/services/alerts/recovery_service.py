"""Dispatch explicit repairs through the affected domain's canonical mutation."""

from decimal import Decimal, InvalidOperation
from fastapi import HTTPException
from app.repositories.alerts.alerts_repo import AlertRepository
from app.repositories.inventory.inventory_repo import InventoryRepository
from app.repositories.catalog.ingredients_repo import IngredientRepository
from app.repositories.restaurant.restaurants_repo import RestaurantRepository
from app.schemas.sales.sales_dto import SaleUpdateDTO
from app.services.sales.mutation_service import SalesMutationService
from app.services.sales.validation import sales_quantity, sales_channel
from app.services.inventory.adjustment_service import InventoryAdjustmentService
from app.services.alerts.state_service import AlertStateService
from app.utils.unit_conversion import convert_unit
from app.utils.logger_helpers import log_method


class _InvalidRepair(Exception):
    """Abort the repair savepoint without closing the alert."""


def _positive_id(value):
    if isinstance(value, bool):
        raise ValueError("Invalid record identity")
    parsed = Decimal(str(value))
    if not parsed.is_finite() or parsed <= 0 or parsed != parsed.to_integral_value():
        raise ValueError("Invalid record identity")
    return int(parsed)


class AlertRecoveryService:
    def __init__(self, db, restaurant_id, subscription_tier=None, employee_id=None):
        self.db = db
        self.alert_repo = AlertRepository(db, restaurant_id)
        self.restaurant_repo = RestaurantRepository(db, restaurant_id)
        self.inventory_repo = InventoryRepository(db, restaurant_id)
        self.ingredient_repo = IngredientRepository(db, restaurant_id)
        self.state = AlertStateService(
            db, restaurant_id, subscription_tier, employee_id
        )
        self.sales = SalesMutationService(
            db, restaurant_id, subscription_tier, employee_id
        )
        self.adjustments = InventoryAdjustmentService(
            db, restaurant_id, subscription_tier, employee_id
        )

    async def _inventory_target(self, meta):
        ingredient_id = _positive_id(meta.get("ingredient_id"))
        # Batch-only shortfalls still require the production/prep workflow.
        if meta.get("batch_recipe_id") is not None:
            raise _InvalidRepair()
        if not await self.ingredient_repo.get_by_id(ingredient_id):
            raise _InvalidRepair()
        inventory = await self.inventory_repo.get_inventory_by_ingredient(
            ingredient_id, for_update=True
        )
        if not inventory:
            raise _InvalidRepair()
        return inventory.inventory_id, inventory.unit

    @log_method("Recover Alert")
    async def fix_alert(self, alert_id, fix_data):
        try:
            alert_id = _positive_id(alert_id)
            async with self.db.begin_nested():
                await self.restaurant_repo.lock_tenant()
                alert = await self.alert_repo.get_by_id(alert_id)
                if not alert or not isinstance(fix_data, dict):
                    raise _InvalidRepair()
                kind = alert.alert_type
                supported = {
                    "DataQuality:NullOrZeroQuantity",
                    "DataQuality:QuantityOutlier",
                    "DataQuality:MissingChannel",
                    "Inventory:DeductionFailed",
                }
                if kind not in supported:
                    raise _InvalidRepair()
                meta = alert.meta if isinstance(alert.meta, dict) else {}
                prepared_meta = meta
                target = None
                if kind == "Inventory:DeductionFailed" and alert.status != "Resolved":
                    # Stock -> discrepancy -> alert matches manual stock-count locking.
                    target = await self._inventory_target(meta)
                alert = await self.state.get_alert_for_update(alert_id)
                if not alert:
                    raise _InvalidRepair()
                if alert.status == "Resolved":
                    await self.state.resolve_alert(alert_id)
                    return True
                meta = alert.meta if isinstance(alert.meta, dict) else {}
                if kind == "Inventory:DeductionFailed":
                    if target is None or any(
                        meta.get(field) != prepared_meta.get(field)
                        for field in ("ingredient_id", "batch_recipe_id", "unit")
                    ):
                        # A refreshed notification cannot redirect a prepared count.
                        raise _InvalidRepair()
                    quantity = Decimal(str(fix_data.get("target_quantity_on_hand")))
                    if not quantity.is_finite() or quantity < 0:
                        raise _InvalidRepair()
                    quantity = convert_unit(
                        quantity, meta.get("unit") or target[1], target[1]
                    )
                    result = await self.adjustments.set_inventory_current_stock(
                        inventory_id=target[0],
                        counted_quantity=quantity,
                        reason="deduction_alert_recovery",
                        notes=f"Recovery for alert #{alert_id}",
                    )
                    if not result.get("success"):
                        raise _InvalidRepair()
                else:
                    sale_id = _positive_id(meta.get("sale_id"))
                    if kind == "DataQuality:MissingChannel":
                        channel = sales_channel(fix_data.get("sales_channel"))
                        if not channel:
                            raise _InvalidRepair()
                        dto = SaleUpdateDTO(sales_channel=channel)
                    else:
                        dto = SaleUpdateDTO(
                            quantity_sold=sales_quantity(fix_data.get("quantity_sold"))
                        )
                    if not await self.sales.update_sale(sale_id, dto):
                        raise _InvalidRepair()
                if not await self.state.resolve_alert(alert_id):
                    raise _InvalidRepair()
                return True
        except (ValueError, TypeError, InvalidOperation, _InvalidRepair):
            return False
        except HTTPException as exc:
            if exc.status_code == 400:
                return False
            raise
