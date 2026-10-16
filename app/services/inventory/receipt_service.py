"""Physical lot creation and stock rollup from normalized receipt quantities."""
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.catalog.ingredients_repo import IngredientRepository
from app.repositories.inventory.inventory_repo import InventoryRepository
from app.repositories.inventory.inventory_lot_repo import InventoryLotRepository
from app.utils.unit_conversion import convert_unit


class InventoryReceiptService:
    def __init__(self, db: AsyncSession, restaurant_id: int, subscription_tier: str, employee_id: int):
        self.db = db
        self.restaurant_id = restaurant_id
        self.subscription_tier = subscription_tier
        self.employee_id = employee_id
        self.ingredient_repo = IngredientRepository(db, restaurant_id)
        self.inventory_repo = InventoryRepository(db, restaurant_id)
        self.inventory_lot_repo = InventoryLotRepository(db, restaurant_id)

    async def receive_inventory(
        self, *, ingredient_id: int, quantity: Decimal, unit: str, delivery_date: date,
        spoilage_expected_date: date, total_received: Decimal,
        ingredient_supplier_id: Optional[int] = None, receipt_source: str = "manual_receipt",
        purchase_order_id: Optional[int] = None, purchase_order_item_id: Optional[int] = None,
    ) -> dict:
        quantity = Decimal(str(quantity))
        if not quantity.is_finite() or quantity <= 0:
            raise ValueError("Received quantity must be positive and finite")
        async with self.db.begin_nested():
            # Stable identity serializes receipts for previously unstocked ingredients.
            ingredient = await self.ingredient_repo.get_by_id(ingredient_id, for_update=True)
            if ingredient is None:
                raise ValueError(f"Ingredient ID {ingredient_id} not found.")
            inventory = await self.inventory_repo.get_inventory_by_ingredient(ingredient_id, for_update=True)
            inventory_unit = inventory.unit if inventory else ingredient.unit
            if inventory_unit == "count" and unit != "count":
                if not ingredient.average_weight_per_unit:
                    raise ValueError("average_weight_per_unit is required to convert to count.")
                converted = convert_unit(quantity, unit, "g") / ingredient.average_weight_per_unit
            else:
                converted = convert_unit(quantity, unit, inventory_unit) if unit != inventory_unit else quantity
            converted = converted.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)
            if converted <= 0:
                raise ValueError("Physical receipt quantity is below the supported six-decimal precision.")
            if inventory is None:
                inventory = await self.inventory_repo.create({
                    "ingredient_id": ingredient_id, "unit": inventory_unit,
                    "quantity_on_hand": Decimal("0"), "min_stock_level": Decimal("0"),
                    "last_delivery_date": delivery_date, "spoilage_expected_date": spoilage_expected_date,
                })
            lot = await self.inventory_lot_repo.create({
                "inventory_id": inventory.inventory_id, "ingredient_id": ingredient_id,
                "receipt_source": receipt_source, "purchase_order_id": purchase_order_id,
                "purchase_order_item_id": purchase_order_item_id,
                "delivery_date": delivery_date, "spoilage_expected_date": spoilage_expected_date,
                "quantity": converted, "unit": inventory_unit,
                "total_received": Decimal(str(total_received)),
                "ingredient_supplier_id": ingredient_supplier_id,
            })
            await self.inventory_repo.update(inventory.inventory_id, {
                "quantity_on_hand": Decimal(str(inventory.quantity_on_hand or 0)) + converted,
                "last_delivery_date": delivery_date, "spoilage_expected_date": spoilage_expected_date,
            })
            return {"lot_id": lot.lot_id, "inventory_id": inventory.inventory_id,
                    "ingredient_id": ingredient_id, "received_quantity": converted, "unit": inventory_unit}
