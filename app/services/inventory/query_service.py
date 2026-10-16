"""InventoryQueryService: tenant-scoped domain operations; callers own final commit."""

from datetime import date
from decimal import Decimal
from typing import List
from sqlalchemy.ext.asyncio import AsyncSession
from app.repositories.inventory.inventory_repo import InventoryRepository
from app.repositories.inventory.inventory_movement_repo import InventoryMovementRepository
from app.repositories.inventory.inventory_lot_repo import InventoryLotRepository
from app.repositories.purchasing.supplier_repo import SupplierRepository
from app.repositories.purchasing.ingredient_supplier_repo import IngredientSupplierRepository
from app.repositories.catalog.ingredients_repo import IngredientRepository
from app.repositories.inventory.inventory_usage_log_repo import InventoryUsageLogRepository
from app.repositories.catalog.batch_recipes_repo import BatchRecipeRepository
from app.utils.unit_conversion import convert_unit, round_decimal
from app.utils.subscription_tiers import is_full_service_tier
from app.core.logging import logger
from app.services.inventory.quantities import split_manual_adjustment_quantity


class InventoryQueryService:
    def __init__(self, db: AsyncSession, restaurant_id: int, subscription_tier: str, employee_id: int):
        self.db = db
        self.restaurant_id = restaurant_id
        self.subscription_tier = subscription_tier
        self.employee_id = employee_id
        self.inventory_repo = InventoryRepository(db, restaurant_id)
        self.movement_repo = InventoryMovementRepository(db, restaurant_id)
        self.inventory_lot_repo = InventoryLotRepository(db, restaurant_id)
        self.supplier_repo = SupplierRepository(db, restaurant_id)
        self.ingredient_supplier_repo = IngredientSupplierRepository(db, restaurant_id)
        self.ingredient_repo = IngredientRepository(db, restaurant_id)
        self.inventory_usage_log_repo = InventoryUsageLogRepository(db, restaurant_id)
        self.batch_recipe_repo = BatchRecipeRepository(db, restaurant_id)

    async def get_ingredient_names(self) -> list:
        """
        Returns a list of all ingredient names and IDs for autocomplete/search.
        """
        ingredients = await self.ingredient_repo.get_all()
        return [
            {"ingredient_id": ing.ingredient_id, "ingredient_name": getattr(ing, "ingredient_name", getattr(ing, "name", "Unknown"))}
            for ing in ingredients
        ]

    async def get_stock_movements(self, start_date: date, end_date: date, ingredient_id: int = None) -> list:
        """
        Returns a chronological list of all stock movements (inbound and outbound) for the given date range and ingredient.
        Includes:
        - Receipts (lots/deliveries) - inventory IN
        - Usage (sales, waste, spoilage, adjustments) - inventory OUT
        - Batch Production - ingredients OUT, batch recipe product IN
        Only available for Full tier restaurants.
        """
        if not is_full_service_tier(self.subscription_tier):
            raise Exception("Stock Movements are only available for Full tier restaurants.")

        # Get all ingredients and batch recipes for name lookup
        ingredients = await self.ingredient_repo.get_all()
        ingredient_map = {ing.ingredient_id: ing.name for ing in ingredients}

        batch_recipes = await self.batch_recipe_repo.get_all()
        batch_recipe_map = {br.batch_recipe_id: br.name for br in batch_recipes}
        supplier_name_cache = {}
        ingredient_supplier_cache = {}

        all_movements = []

        # 1. INVENTORY IN: Lots (deliveries/purchases)
        lots = await self.movement_repo.list_receipts(start_date, end_date, ingredient_id)

        for lot in lots:
            # Determine if this is a batch recipe lot or regular ingredient lot
            is_batch = lot.batch_recipe_id is not None
            item_name = batch_recipe_map.get(lot.batch_recipe_id, "Unknown Batch") if is_batch else ingredient_map.get(lot.ingredient_id, "Unknown")
            receipt_source = getattr(lot, "receipt_source", None)
            purchase_order_id = getattr(lot, "purchase_order_id", None)
            purchase_order_item_id = getattr(lot, "purchase_order_item_id", None)

            # Get supplier name if available
            supplier_name = None
            if lot.ingredient_supplier_id:
                supplier = ingredient_supplier_cache.get(lot.ingredient_supplier_id)
                if supplier is None:
                    supplier = await self.ingredient_supplier_repo.get_by_id(lot.ingredient_supplier_id)
                    ingredient_supplier_cache[lot.ingredient_supplier_id] = supplier
                if supplier:
                    supplier_obj = supplier_name_cache.get(supplier.supplier_id)
                    if supplier_obj is None:
                        supplier_obj = await self.supplier_repo.get_by_id(supplier.supplier_id)
                        supplier_name_cache[supplier.supplier_id] = supplier_obj
                    supplier_name = supplier_obj.name if supplier_obj else None

            if is_batch:
                movement_type = "Batch Production"
                movement_notes = f"Batch: {item_name}"
                source_or_destination = "Production"
            elif purchase_order_id:
                movement_type = "Purchase Receipt"
                movement_notes = f"Received via PO #{purchase_order_id}"
                if purchase_order_item_id:
                    movement_notes += f" item #{purchase_order_item_id}"
                source_or_destination = supplier_name if supplier_name else f"PO #{purchase_order_id}"
            else:
                movement_type = "Manual Receipt"
                movement_notes = "Manual lot receipt"
                source_or_destination = supplier_name if supplier_name else "Manual Entry"

            all_movements.append({
                "date": lot.delivery_date.isoformat(),
                "type": movement_type,
                "ingredient_id": lot.ingredient_id if lot.ingredient_id else lot.batch_recipe_id,
                "ingredient_name": item_name,
                "quantity": float(lot.quantity),
                "unit": lot.unit,
                "source_or_destination": source_or_destination,
                "lot_id": lot.lot_id,
                "receipt_source": receipt_source,
                "purchase_order_id": purchase_order_id,
                "purchase_order_item_id": purchase_order_item_id,
                "notes": movement_notes,
            })

        # 2. INVENTORY OUT: Usage Logs (sales, waste, batch production input, etc.)
        usage_logs = await self.movement_repo.list_usage(start_date, end_date, ingredient_id)

        for log in usage_logs:
            # Determine movement type and quantity sign
            usage_type = log.usage_type.value if hasattr(log.usage_type, 'value') else str(log.usage_type)

            # batch_output creates inventory (positive), everything else reduces inventory (negative)
            if usage_type == "batch_output":
                quantity = float(log.used_quantity)
                movement_type = "Batch Production"
                source_dest = "Production"
            elif usage_type == "batch_production":
                # This is an ingredient being consumed to make a batch
                quantity = float(log.used_quantity) * -1
                movement_type = "Batch Production (Ingredient Used)"
                source_dest = f"Batch #{log.reference_id}" if log.reference_id else "Production"
            elif usage_type == "sale":
                quantity = float(log.used_quantity) * -1
                movement_type = "Sale"
                source_dest = f"Order #{log.reference_id}" if log.reference_id else "POS"
            elif usage_type == "waste":
                quantity = float(log.used_quantity) * -1
                movement_type = "Waste"
                source_dest = "Waste Log"
            elif usage_type == "spoilage":
                quantity = float(log.used_quantity) * -1
                movement_type = "Spoilage"
                source_dest = "Expired"
            elif usage_type == "manual_adjustment":
                quantity = float(log.used_quantity) * -1
                if quantity > 0:
                    movement_type = "Manual Stock Added"
                elif quantity < 0:
                    movement_type = "Manual Stock Removed"
                else:
                    movement_type = "Manual Adjustment"
                source_dest = "Manual Entry"
            else:
                # Default for unknown types
                quantity = float(log.used_quantity) * -1
                movement_type = usage_type.replace("_", " ").title()
                source_dest = None

            all_movements.append({
                "date": log.used_date.isoformat(),
                "type": movement_type,
                "ingredient_id": log.ingredient_id,
                "ingredient_name": ingredient_map.get(log.ingredient_id, "Unknown"),
                "quantity": quantity,
                "unit": log.unit,
                "source_or_destination": source_dest,
                "lot_id": log.lot_id,
                "notes": log.notes,
            })

        # Sort by ingredient_id (for grouping) and then by date
        all_movements.sort(key=lambda x: (
            x["ingredient_id"] if x["ingredient_id"] is not None else -1,
            x["date"]
        ))

        # Calculate running balance per ingredient
        # First, get starting balance for each ingredient before start_date
        starting_balances = {}

        if ingredient_id:
            # If filtering by specific ingredient, get its current inventory
            inventory = await self.inventory_repo.get_by_field("ingredient_id", ingredient_id)
            if inventory:
                inv_item = inventory[0] if isinstance(inventory, list) else inventory
                # Calculate what the balance was at start_date by working backwards from current
                current_balance = float(inv_item.quantity_on_hand) if inv_item.quantity_on_hand else 0.0

                # Get movements after end_date to work backwards
                future_logs = await self.movement_repo.list_usage_after(end_date, ingredient_id)

                # Add back future usage to get balance at end_date
                for log in future_logs:
                    usage_type = log.usage_type.value if hasattr(log.usage_type, 'value') else str(log.usage_type)
                    if usage_type == "batch_output":
                        current_balance -= float(log.used_quantity)
                    else:
                        current_balance += float(log.used_quantity)

                starting_balances[ingredient_id] = current_balance - sum(m["quantity"] for m in all_movements if m["ingredient_id"] == ingredient_id)

        # Apply running balance to movements
        running_balances = starting_balances.copy()

        for move in all_movements:
            ing_id = move["ingredient_id"]
            if ing_id not in running_balances:
                running_balances[ing_id] = 0.0

            running_balances[ing_id] += move["quantity"]
            move["running_balance"] = round(running_balances[ing_id], 2)

        # Filter out any movement with invalid ingredient_id
        all_movements = [m for m in all_movements if m["ingredient_id"] is not None]

        return all_movements

    async def get_lot_info(self, lot_id: int) -> dict:
        # Get lot details
        lot = await self.inventory_lot_repo.get_by_id(lot_id)
        if not lot:
            return {}

        # Get supplier info
        supplier = None
        if lot.ingredient_supplier_id:
            supplier = await self.ingredient_supplier_repo.get_by_id(lot.ingredient_supplier_id)

        sup_name = await self.supplier_repo.get_by_id(supplier.supplier_id) if supplier else None
        supplier_name = sup_name.name if sup_name else "Unknown supplier"

        # Combine data
        return {
            "lot_id": lot.lot_id,
            "delivery_date": lot.delivery_date,
            "spoilage_expected_date": lot.spoilage_expected_date,
            "received_quantity": lot.quantity,
            "status": lot.status,
            "supplier": {
                "supplier_name": supplier_name,
                "ingredient_supplier_id": supplier.ingredient_supplier_id if supplier else None,
                "cost_per_unit": supplier.cost_per_unit if supplier else None,
                "total_packs": int(supplier.pack_size * float(lot.quantity)) if supplier else None,
                "pack_description": f"{supplier.pack_size} packs of {supplier.quantity_per_pack_item} {supplier.unit}" if supplier else None,
            } if supplier else None,
                }

    async def get_used_usage_logs(self, lot_id: int) -> list[dict]:
        used_types = ['sale', 'manual_adjustment', 'batch_production', 'batch_fallback']
        logs = await self.inventory_usage_log_repo.get_by_lot_id_and_usage_types(lot_id, used_types)

        return [
            {
                "usage_id": log.usage_id,
                "used_quantity": float(log.used_quantity),
                "unit": log.unit,
                "used_date": log.used_date.isoformat(),
                "usage_type": log.usage_type,
                "reference_type": log.reference_type,
                "reference_id": log.reference_id,
                "notes": log.notes,
            }
            for log in logs
            if getattr(getattr(log, "usage_type", None), "value", getattr(log, "usage_type", None)) != "manual_adjustment"
            or Decimal(str(log.used_quantity or 0)) > 0
        ]

    async def get_wasted_usage_logs(self, lot_id: int) -> list[dict]:
        wasted_types = ['waste', 'spoilage']
        logs = await self.inventory_usage_log_repo.get_by_lot_id_and_usage_types(lot_id, wasted_types)

        return [
            {
                "usage_id": log.usage_id,
                "used_quantity": float(log.used_quantity),
                "unit": log.unit,
                "used_date": log.used_date.isoformat(),
                "usage_type": log.usage_type,
                "reference_type": log.reference_type,
                "reference_id": log.reference_id,
                "notes": log.notes,
            }
            for log in logs
        ]

    async def get_inventory_adjustment_log(self) -> List[dict]:
        """
        Returns a log of all inventory adjustments, including ingredient names,
        ordered by most recent first.
        """
        try:
            usage_logs = await self.inventory_usage_log_repo.get_all()
            log_data = []

            for log in sorted(usage_logs, key=lambda x: x.used_date, reverse=True):
                ingredient = await self.ingredient_repo.get_by_id(log.ingredient_id)

                log_data.append(
                    {
                        "usage_id": log.usage_id,
                        "inventory_id": log.inventory_id,
                        "lot_id": log.lot_id,
                        "ingredient_id": log.ingredient_id,
                        "ingredient_name": ingredient.name if ingredient else "Unknown",
                        "used_quantity": float(log.used_quantity),
                        "unit": log.unit,
                        "used_date": log.used_date.isoformat(),
                        "usage_type": log.usage_type,
                        "reference_type": log.reference_type,
                        "reference_id": log.reference_id,
                        "notes": log.notes,
                    }
                )

            return log_data

        except Exception as e:
            raise

    async def view_inventory(self) -> List[dict]:
        inventory_items = await self.inventory_repo.get_all()
        inventory_view = []

        for item in inventory_items:
            try:
                # For each inventory item, we'll check lots and usage logs
                ingredient = None
                batch_recipe = None
                lots = await self.inventory_lot_repo.get_recent_by_inventory_id(
                    inventory_id=item.inventory_id, max_days_old=30
                )

                # Ingredient or Batch Recipe handling
                if item.ingredient_id:
                    ingredient = await self.ingredient_repo.get_by_id(item.ingredient_id)
                    if not ingredient:
                        continue
                else:
                    batch_recipe_id = next((lot.batch_recipe_id for lot in lots if lot.batch_recipe_id), None)
                    if batch_recipe_id:
                        batch_recipe = await self.batch_recipe_repo.get_by_id(batch_recipe_id)
                        if not batch_recipe:
                            continue
                    else:
                        continue

                # Initialize total quantity (on hand)
                total_quantity = item.quantity_on_hand or Decimal("0.00")
                lot_breakdown = await self.get_lot_breakdown(lots)

                if ingredient:
                    inventory_view.append({
                        "inventory_id": item.inventory_id,
                        "ingredient_id": item.ingredient_id,
                        "category": ingredient.category or "Uncategorized",
                        "ingredient_name": ingredient.name,
                        "unit": item.unit,
                        "quantity_on_hand": round_decimal(total_quantity),
                        "packaging_breakdown": lot_breakdown,
                    })
                elif batch_recipe:
                    inventory_view.append({
                        "inventory_id": item.inventory_id,
                        "batch_recipe_id": batch_recipe.batch_recipe_id,
                        "ingredient_name": batch_recipe.name,
                        "category": "Batch",
                        "unit": item.unit,
                        "quantity_on_hand": round_decimal(total_quantity),
                        "packaging_breakdown": lot_breakdown,
                    })

            except Exception as e:
                logger.warning("Inventory view skipped inventory_id=%s: %s", item.inventory_id, e)
                continue

        return inventory_view

    async def get_lot_breakdown(self, lots) -> List[dict]:
        lot_breakdown = []
        # Filter lots with 'available' status
        available_lots = [lot for lot in lots if getattr(lot.status, "value", lot.status) == "available"]

        for lot in sorted(available_lots, key=lambda x: x.delivery_date, reverse=True):
            # lot.quantity is stored in the inventory unit (already converted on intake)
            lot_qty = Decimal(lot.quantity or 0)
            used_quantity = wasted_quantity = added_quantity = Decimal("0.00")

            # Fetch usage logs for each lot
            usage_logs = await self.inventory_usage_log_repo.get_all_by_lot_id(lot.lot_id)
            for log in usage_logs:
                qty = convert_unit(Decimal(str(log.used_quantity or 0)), log.unit, lot.unit)
                if log.usage_type in {"sale", "batch_production", "batch_output"}:
                    used_quantity += qty
                elif log.usage_type in {"waste", "spoilage"}:
                    wasted_quantity += qty
                elif log.usage_type == "manual_adjustment":
                    added_adjustment, removed_adjustment = split_manual_adjustment_quantity(qty)
                    added_quantity += added_adjustment
                    wasted_quantity += removed_adjustment

            # Calculate remaining quantity for the lot
            remaining_quantity = lot_qty - used_quantity - wasted_quantity + added_quantity
            ingredient = None
            if lot.ingredient_id:
                ingredient = await self.ingredient_repo.get_by_id(lot.ingredient_id)
            packaging_info = await self._get_packaging_info(lot, ingredient, remaining_quantity)

            # Add lot data to the breakdown list
            lot_breakdown.append({
                "delivery_date": lot.delivery_date.isoformat(),
                "quantity": round_decimal(lot_qty),
                "used_quantity": round_decimal(used_quantity),
                "wasted_quantity": round_decimal(wasted_quantity),
                "added_quantity": round_decimal(added_quantity),
                "remaining_quantity": round_decimal(remaining_quantity),
                "lot_id": lot.lot_id,
                "unit": lot.unit,
                **packaging_info,
            })
        return lot_breakdown

    async def view_inventory_details(self, inventory_id: int) -> dict:
        """Returns detailed lot and usage breakdown for a specific inventory item."""
        inventory_item = await self.inventory_repo.get_by_id(inventory_id)
        if not inventory_item:
            return {"error": "Inventory item not found"}

        lots = await self.inventory_lot_repo.get_recent_by_inventory_id(inventory_id=inventory_id, max_days_old=30)
        lot_breakdown = await self.get_lot_breakdown(lots)

        return {
            "inventory_id": inventory_item.inventory_id,
            "ingredient_id": inventory_item.ingredient_id,
            "unit": inventory_item.unit,
            "quantity_on_hand": round_decimal(inventory_item.quantity_on_hand),
            "packaging_breakdown": lot_breakdown,
        }

    async def _get_packaging_info(self, lot, ingredient, remaining_quantity):
        supplier_packaging = None
        if lot.ingredient_supplier_id:
            supplier_packaging = await self.ingredient_supplier_repo.get_by_id(lot.ingredient_supplier_id)

        if supplier_packaging:
            pack_size = supplier_packaging.pack_size or 1
            quantity_per_pack = supplier_packaging.quantity_per_pack_item or Decimal("1.00")
            total_units_per_pack = Decimal(pack_size) * quantity_per_pack

            if ingredient and ingredient.unit == "count" and supplier_packaging.unit != "count":
                avg_weight_per_unit = ingredient.average_weight_per_unit or 1
                grams_per_unit = avg_weight_per_unit * remaining_quantity
                converted_remaining = grams_per_unit / 1000 if supplier_packaging.unit == "kg" else grams_per_unit
            else:
                try:
                    converted_remaining = convert_unit(
                        quantity=remaining_quantity,
                        from_unit=lot.unit,
                        to_unit=supplier_packaging.unit,
                    )
                except ValueError:
                    converted_remaining = remaining_quantity

            approx_packages_remaining = (
                converted_remaining / total_units_per_pack if total_units_per_pack > 0 else None
            )
            packages_received_total = (lot.total_received or 1) * pack_size

            return {
                "ingredient_supplier_id": supplier_packaging.ingredient_supplier_id,
                "supplier_unit": supplier_packaging.unit,
                "pack_size": pack_size,
                "quantity_per_pack_item": float(quantity_per_pack),
                "packages_received_total": int(packages_received_total),
                "approx_packages_remaining": round_decimal(approx_packages_remaining) if approx_packages_remaining is not None else None,
            }

        return {
            "ingredient_supplier_id": lot.ingredient_supplier_id,
            "supplier_unit": lot.unit,
            "pack_size": None,
            "quantity_per_pack_item": None,
            "packages_received_total": None,
            "approx_packages_remaining": None,
        }
