"""Manual waste events and attributed waste history owned by physical inventory."""
from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional
from uuid import uuid4
from sqlalchemy.ext.asyncio import AsyncSession
from app.schemas.inventory.waste_dto import WasteLogResponse
from app.repositories.inventory.inventory_waste_repo import InventoryWasteRepository
from app.repositories.inventory.inventory_lot_repo import InventoryLotRepository
from app.repositories.inventory.inventory_usage_log_repo import InventoryUsageLogRepository
from app.repositories.catalog.ingredients_repo import IngredientRepository
from app.repositories.catalog.batch_recipes_repo import BatchRecipeRepository
from app.services.inventory.consumption_service import InventoryConsumption
from app.utils.unit_conversion import convert_unit, normalize_unit


class InventoryWasteService:
    def __init__(self, db: AsyncSession, restaurant_id: int, subscription_tier: str, employee_id: int):
        self.db = db
        self.restaurant_id = restaurant_id
        self.subscription_tier = subscription_tier
        self.employee_id = employee_id
        self.waste_repo = InventoryWasteRepository(db, restaurant_id)
        self.inventory_lot_repo = InventoryLotRepository(db, restaurant_id)
        self.inventory_usage_log_repo = InventoryUsageLogRepository(db, restaurant_id)
        self.ingredient_repo = IngredientRepository(db, restaurant_id)
        self.batch_recipe_repo = BatchRecipeRepository(db, restaurant_id)

    async def get_waste_logs(
        self,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        waste_type: Optional[str] = None,
    ) -> List[WasteLogResponse]:
        """
        Retrieve waste and spoilage logs from inventory_usage_log.
        Includes both ingredient waste and batch recipe waste.
        """
        # Get all waste/spoilage usage logs
        all_logs = await self.inventory_usage_log_repo.get_all()

        # Filter for waste and spoilage only
        waste_logs = [
            log for log in all_logs
            if log.usage_type in ["waste", "spoilage"]
        ]

        # Apply date filters
        if start_date:
            waste_logs = [log for log in waste_logs if (log.business_date or log.used_date.date()) >= start_date]

        if end_date:
            waste_logs = [log for log in waste_logs if (log.business_date or log.used_date.date()) <= end_date]

        if waste_type:
            waste_logs = [log for log in waste_logs if log.usage_type == waste_type]

        # Build response with ingredient/batch names and cost impact
        results = []
        for log in waste_logs:
            # Get ingredient name
            ingredient = await self.ingredient_repo.get_by_id(log.ingredient_id)
            ingredient_name = ingredient.name if ingredient else "Unknown"

            # Check if this is batch recipe waste (lot has batch_recipe_id)
            batch_recipe_id = None
            batch_recipe_name = None
            if log.lot_id:
                lot = await self.inventory_lot_repo.get_by_id(log.lot_id)
                if lot and lot.batch_recipe_id:
                    batch_recipe_id = lot.batch_recipe_id
                    batch_recipe = await self.batch_recipe_repo.get_by_id(lot.batch_recipe_id)
                    if batch_recipe:
                        batch_recipe_name = batch_recipe.name

            # Frozen PO pricing is attributable; unknown/prepared costs remain
            # unavailable instead of displaying a fabricated flat unit price.
            cost_impact = None
            if log.lot_id:
                lot = await self.inventory_lot_repo.get_by_id(log.lot_id)
                if lot and lot.purchase_order_item_id:
                    from app.repositories.purchasing.purchase_order_items_repo import PurchaseOrderItemRepository
                    line = await PurchaseOrderItemRepository(self.db, self.restaurant_id).get_by_id(lot.purchase_order_item_id)
                    if line and line.unit_price is not None:
                        cost_impact = convert_unit(log.used_quantity, log.unit, line.unit) * Decimal(str(line.unit_price))

            # Determine reason from notes or reference type
            reason = "unknown"
            if log.notes:
                reason = log.notes
            elif log.reference_type == "lot" and log.lot_id:
                reason = "expired"
            elif log.reference_type == "waste_report":
                reason = "manual_entry"

            results.append(WasteLogResponse(
                usage_id=log.usage_id,
                waste_date=(log.business_date or log.used_date.date()),
                ingredient_id=log.ingredient_id,
                ingredient_name=ingredient_name,
                batch_recipe_id=batch_recipe_id,
                batch_recipe_name=batch_recipe_name,
                quantity_wasted=log.used_quantity,
                unit=log.unit,
                waste_type=log.usage_type,
                reason=reason,
                cost_impact=cost_impact,
                lot_id=log.lot_id,
                notes=log.notes,
            ))

        # Sort by date descending
        results.sort(key=lambda x: x.waste_date, reverse=True)

        return results

    async def create_waste_log(self, ingredient_id=None, batch_recipe_id=None,
                               quantity_wasted=None, unit=None, waste_type="waste",
                               reason="manual_entry", notes=None, request_key=None):
        if bool(ingredient_id) == bool(batch_recipe_id):
            raise ValueError("Provide exactly one raw ingredient or prepared batch")
        quantity = Decimal(str(quantity_wasted))
        if not quantity.is_finite() or quantity <= 0:
            raise ValueError("Waste quantity must be finite and positive")
        if waste_type not in {"waste", "spoilage"}:
            raise ValueError("Waste type must be waste or spoilage")
        key = request_key or str(uuid4())
        if not isinstance(key, str) or not 1 <= len(key) <= 64:
            raise ValueError("request_key must contain 1 to 64 characters")
        payload = {"ingredient_id": ingredient_id, "batch_recipe_id": batch_recipe_id,
                   "quantity": str(quantity.normalize()), "unit": normalize_unit(unit),
                   "waste_type": waste_type, "reason": reason, "notes": notes}
        async with self.db.begin_nested():
            await self.waste_repo.lock_stock(ingredient_id, batch_recipe_id)
            report = await self.waste_repo.get_by_request_key(key)
            if report:
                if report.payload != payload:
                    raise ValueError("Waste retry key was already used with different values")
                return report.result
            report = await self.waste_repo.create({"request_key": key, "payload": payload})
            from app.repositories.restaurant.restaurants_repo import RestaurantRepository
            from app.utils.business_date import trading_date
            restaurant = await RestaurantRepository(self.db, self.restaurant_id).get_by_id(self.restaurant_id)
            movements = await InventoryConsumption(self.db, self.restaurant_id).consume(
                item_kind='ingredient' if ingredient_id else 'batch', item_id=ingredient_id or batch_recipe_id,
                quantity=quantity, unit=unit, reference_type='waste_report', reference_id=report.report_id,
                usage_type=waste_type, include_expired=True, business_date=trading_date(datetime.utcnow(), restaurant),
                notes=f"{reason}: {notes}" if notes else reason)
            result = {"report_id": report.report_id, "request_key": key,
                "movements": movements, "message": f"Waste recorded: {quantity} {unit}"}
            await self.waste_repo.update(report.report_id, {"result": result})
            return result
