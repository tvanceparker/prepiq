"""InventoryAdjustmentService: tenant-scoped domain operations; callers own final commit."""

from decimal import Decimal
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from app.repositories.inventory.inventory_repo import InventoryRepository
from app.repositories.inventory.inventory_lot_repo import InventoryLotRepository
from app.repositories.inventory.inventory_usage_log_repo import InventoryUsageLogRepository
from app.utils.unit_conversion import convert_unit
from app.services.inventory.consumption_service import remaining_quantity
from app.services.inventory.discrepancy_service import InventoryDiscrepancyService
from app.services.inventory.quantities import normalize_inventory_usage_entry


class InventoryAdjustmentService:
    def __init__(self, db: AsyncSession, restaurant_id: int, subscription_tier: str, employee_id: int):
        self.db = db
        self.restaurant_id = restaurant_id
        self.subscription_tier = subscription_tier
        self.employee_id = employee_id
        self.inventory_repo = InventoryRepository(db, restaurant_id)
        self.inventory_lot_repo = InventoryLotRepository(db, restaurant_id)
        self.inventory_usage_log_repo = InventoryUsageLogRepository(db, restaurant_id)
        self.discrepancy_service = InventoryDiscrepancyService(db, restaurant_id, subscription_tier, employee_id)

    async def handle_inventory_adjustment(
        self,
        inventory_id: int,
        lot_id: int,
        adjustment_quantity: float,
        usage_type: str,
        reference_id: int = None,
        notes: str = "",
    ) -> dict:
        """
        Logs an inventory adjustment and updates inventory quantity_on_hand.
        Immutable receipt quantities remain untouched; signed movements reconcile the stock.
        """
        try:
            async with self.db.begin_nested():
                # Step 1: Fetch inventory item
                inventory_item = await self.inventory_repo.get_by_id(inventory_id, for_update=True)
                if not inventory_item:
                    raise Exception(
                        f"Inventory item not found for inventory_id={inventory_id}"
                    )

                # Step 2: Validate lot existence
                lot = await self.inventory_lot_repo.get_by_id(lot_id)
                if not lot or lot.inventory_id != inventory_id:
                    raise Exception(f"Lot {lot_id} does not belong to inventory {inventory_id}")

                # Step 3: Compute current remaining across lots (convert to inventory unit)
                available_lots, lot_remaining_map, total_remaining = await self._get_inventory_remaining_snapshot(
                    inventory_id=inventory_id,
                    inventory_unit=inventory_item.unit,
                )

                if lot_id not in lot_remaining_map:
                    raise ValueError("The selected lot is not available for adjustment")
                selected_lot_remaining = lot_remaining_map.get(lot_id, Decimal("0"))

                # Step 4: Determine if this is an addition or subtraction
                subtract_types = [
                    "waste",
                    "spoilage",
                    "sale",
                    "batch_production",
                    "batch_output",
                    "manual_adjustment",
                ]
                add_types = ["manual_addition"]

                requested_qty = Decimal(str(adjustment_quantity))
                if not requested_qty.is_finite() or requested_qty <= 0:
                    raise ValueError("Adjustment quantity must be finite and positive")

                if usage_type in subtract_types:
                    if selected_lot_remaining < requested_qty:
                        raise Exception("Not enough quantity in the selected lot to subtract.")
                    if total_remaining < requested_qty:
                        raise Exception(
                            "Not enough inventory to subtract the adjustment quantity."
                        )
                    new_quantity = total_remaining - requested_qty

                elif usage_type in add_types:
                    new_quantity = total_remaining + requested_qty

                else:
                    raise Exception(f"Unsupported usage_type: {usage_type}")

                # Step 5: Update inventory quantity_on_hand with reconciled total
                # BaseRepository.update expects (obj_id, update_data)
                await self.inventory_repo.update(
                    inventory_id, {"quantity_on_hand": float(new_quantity)}
                )

                # Step 6: Log the adjustment
                log_usage_type, log_quantity = normalize_inventory_usage_entry(
                    usage_type=usage_type,
                    quantity=requested_qty,
                )
                usage_log_entry = {
                    "restaurant_id": self.restaurant_id,
                    "inventory_id": inventory_id,
                    "lot_id": lot_id,
                    "ingredient_id": inventory_item.ingredient_id,
                    "used_quantity": log_quantity,
                    "unit": inventory_item.unit,
                    "usage_type": log_usage_type,
                    "reference_type": "lot",
                    "reference_id": reference_id,
                    "notes": notes,
                }

                await self.inventory_usage_log_repo.create(usage_log_entry)

                resolved_deduction_alerts = await self.discrepancy_service.resolve_manual_inventory_review_flags(
                    ingredient_id=inventory_item.ingredient_id,
                    batch_recipe_id=getattr(lot, "batch_recipe_id", None),
                    current_quantity_on_hand=new_quantity,
                )

            return {
                "success": True,
                "message": f"Inventory {'added to' if usage_type in add_types else 'adjusted by'} {adjustment_quantity} {inventory_item.unit}.",
                "adjusted_quantity": float(requested_qty),
                "previous_quantity_on_hand": float(total_remaining),
                "current_quantity_on_hand": float(new_quantity),
                "resolved_deduction_alerts": resolved_deduction_alerts,
            }

        except Exception as e:
            return {
                "success": False,
                "message": f"Failed to log inventory adjustment: {str(e)}",
            }

    async def set_inventory_current_stock(
        self,
        inventory_id: int,
        counted_quantity: Decimal,
        lot_id: Optional[int] = None,
        reason: Optional[str] = None,
        notes: str = "",
    ) -> dict:
        """
        Reconcile inventory to the operator's counted on-hand quantity.

        Positive deltas are added to a chosen lot. Negative deltas are removed
        FIFO across available lots.
        """
        try:
            counted_qty = Decimal(str(counted_quantity))
            if not counted_qty.is_finite() or counted_qty < 0:
                raise Exception("Counted quantity cannot be negative.")

            async with self.db.begin_nested():
                inventory_item = await self.inventory_repo.get_by_id(inventory_id, for_update=True)
                if not inventory_item:
                    raise Exception(f"Inventory item not found for inventory_id={inventory_id}")

                available_lots, lot_remaining_map, total_remaining = await self._get_inventory_remaining_snapshot(
                    inventory_id=inventory_id,
                    inventory_unit=inventory_item.unit,
                )

                if not available_lots:
                    raise Exception("No available lots found for this inventory item.")

                delta = counted_qty - total_remaining
                log_ingredient_id = getattr(inventory_item, "ingredient_id", None) or getattr(available_lots[0], "ingredient_id", None)


                reconciliation_notes = self._build_count_reconciliation_note(
                    previous_quantity=total_remaining,
                    counted_quantity=counted_qty,
                    unit=inventory_item.unit,
                    reason=reason,
                    notes=notes,
                )

                if delta > 0:
                    destination_lot = self._select_reconciliation_lot(
                        available_lots=available_lots,
                        lot_id=lot_id,
                    )
                    log_usage_type, log_quantity = normalize_inventory_usage_entry(
                        usage_type="manual_addition",
                        quantity=delta,
                    )
                    await self.inventory_usage_log_repo.create({
                        "restaurant_id": self.restaurant_id,
                        "inventory_id": inventory_id,
                        "lot_id": destination_lot.lot_id,
                        "ingredient_id": log_ingredient_id,
                        "used_quantity": log_quantity,
                        "unit": inventory_item.unit,
                        "usage_type": log_usage_type,
                        "reference_type": "other",
                        "reference_id": None,
                        "notes": reconciliation_notes,
                    })
                elif delta < 0:
                    remaining_to_remove = abs(delta)
                    for lot in available_lots:
                        lot_remaining = lot_remaining_map.get(lot.lot_id, Decimal("0"))
                        if lot_remaining <= 0:
                            continue

                        quantity_to_remove = min(lot_remaining, remaining_to_remove)
                        if quantity_to_remove <= 0:
                            continue

                        await self.inventory_usage_log_repo.create({
                            "restaurant_id": self.restaurant_id,
                            "inventory_id": inventory_id,
                            "lot_id": lot.lot_id,
                            "ingredient_id": log_ingredient_id,
                            "used_quantity": quantity_to_remove,
                            "unit": inventory_item.unit,
                            "usage_type": "manual_adjustment",
                            "reference_type": "other",
                            "reference_id": None,
                            "notes": reconciliation_notes,
                        })
                        remaining_to_remove -= quantity_to_remove
                        if remaining_to_remove <= 0:
                            break

                    if remaining_to_remove > 0:
                        raise Exception("Counted stock exceeds the inventory available to reconcile.")

                await self.inventory_repo.update(
                    inventory_id,
                    {"quantity_on_hand": float(counted_qty)},
                )

                resolved_deduction_alerts = await self.discrepancy_service.resolve_manual_inventory_review_flags(
                    ingredient_id=getattr(inventory_item, "ingredient_id", None),
                    batch_recipe_id=getattr(inventory_item, "batch_recipe_id", None),
                    current_quantity_on_hand=counted_qty,
                )

            if delta == 0:
                message = f"Inventory already matched the counted stock of {float(counted_qty)} {inventory_item.unit}."
            else:
                direction = "added" if delta > 0 else "removed"
                message = f"Inventory reconciled to {float(counted_qty)} {inventory_item.unit}; system {direction} {float(abs(delta))} {inventory_item.unit}."

            return {
                "success": True,
                "message": message,
                "adjusted_quantity": float(abs(delta)),
                "previous_quantity_on_hand": float(total_remaining),
                "current_quantity_on_hand": float(counted_qty),
                "resolved_deduction_alerts": resolved_deduction_alerts,
            }
        except Exception as e:
            return {
                "success": False,
                "message": f"Failed to reconcile inventory count: {str(e)}",
            }

    async def _get_inventory_remaining_snapshot(self, inventory_id: int, inventory_unit: str):
        lots = await self.inventory_lot_repo.get_inventory_lots_by_inventory_and_restaurant(
            inventory_id, for_update=True
        )
        available_lots = self._sort_lots_fifo(
            [lot for lot in lots if self._lot_is_available(lot)]
        )

        lot_remaining_map = {}
        total_remaining = Decimal("0")

        for lot in available_lots:
            logs = await self.inventory_usage_log_repo.get_all_by_lot_id(lot.lot_id, for_update=True)
            remaining = remaining_quantity(lot, logs).quantize(Decimal("0.000001"))
            remaining_in_inventory_unit = convert_unit(remaining, lot.unit, inventory_unit)

            lot_remaining_map[lot.lot_id] = remaining_in_inventory_unit
            total_remaining += remaining_in_inventory_unit

        return available_lots, lot_remaining_map, total_remaining

    def _lot_is_available(self, lot) -> bool:
        return getattr(getattr(lot, "status", None), "value", getattr(lot, "status", None)) == "available"

    def _sort_lots_fifo(self, lots):
        return sorted(lots, key=lambda lot: (lot.delivery_date, lot.lot_id))

    def _select_reconciliation_lot(self, available_lots, lot_id: Optional[int] = None):
        if lot_id is None:
            return available_lots[0]

        for lot in available_lots:
            if lot.lot_id == lot_id:
                return lot

        raise Exception(f"Lot not found for lot_id={lot_id}")

    def _build_count_reconciliation_note(
        self,
        previous_quantity: Decimal,
        counted_quantity: Decimal,
        unit: str,
        reason: Optional[str],
        notes: str,
    ) -> str:
        note_parts = [
            f"Count reconciliation: recorded {float(previous_quantity)} {unit}, counted {float(counted_quantity)} {unit}."
        ]
        if reason:
            note_parts.append(f"Reason: {reason}.")
        if notes:
            note_parts.append(notes.strip())
        return " ".join(part for part in note_parts if part)
