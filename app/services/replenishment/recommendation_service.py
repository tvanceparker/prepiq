"""One supplier, stock, pack and explanation assembly for EOD and previews."""

from app.utils.logger_helpers import log_method
from decimal import Decimal
from app.core.logging import logger
from app.repositories.inventory.inventory_repo import InventoryRepository
from app.repositories.purchasing.ingredient_supplier_repo import IngredientSupplierRepository
from app.repositories.catalog.ingredients_repo import IngredientRepository
from app.repositories.purchasing.supplier_repo import SupplierRepository
from app.services.replenishment.packs import pack_order
from app.services.replenishment.explanation import build_explanation_payload
from app.utils.unit_conversion import convert_unit
from app.services.purchasing.serialization import UNSPECIFIED_SUPPLIER_NAME


class RecommendationService:
    UNSPECIFIED_SUPPLIER_NAME = UNSPECIFIED_SUPPLIER_NAME

    def __init__(
        self,
        db,
        restaurant_id,
        subscription_tier=None,
        employee_id=None,
        *,
        inventory_repo=None,
        ingredient_repo=None,
        ingredient_supplier_repo=None,
        supplier_repo=None,
    ):
        self.inventory_repo = (
            inventory_repo
            if inventory_repo is not None
            else InventoryRepository(db, restaurant_id)
        )
        self.ingredient_supplier_repo = (
            ingredient_supplier_repo
            if ingredient_supplier_repo is not None
            else IngredientSupplierRepository(db, restaurant_id)
        )
        self.ingredient_repo = (
            ingredient_repo
            if ingredient_repo is not None
            else IngredientRepository(db, restaurant_id)
        )
        self.supplier_repo = (
            supplier_repo
            if supplier_repo is not None
            else SupplierRepository(db, restaurant_id)
        )

    @log_method("Assemble")
    async def assemble(
        self,
        ingredient_forecast,
        *,
        engine,
        planning_date,
        horizon_days,
        require_supplier=False,
        review_required=False,
    ):
        # Generate suggestions from forecast
        all_suggestions = []

        for ingredient_id in ingredient_forecast.keys():
            suppliers = await self.ingredient_supplier_repo.get_all_by_ingredient_id(
                ingredient_id
            )
            ingredient = await self.ingredient_repo.get_by_id(ingredient_id)
            if ingredient is None or getattr(ingredient, "is_active", True) is False:
                continue
            ingredient_name = ingredient.name

            supplier = None
            ingredient_supplier_id = None
            supplier_id = None
            supplier_name = self.UNSPECIFIED_SUPPLIER_NAME
            supplier_unit = ingredient_forecast[ingredient_id].get("unit", "unit")
            lead_time = 0
            min_order_quantity = Decimal("0.00")
            pack_size = 1
            quantity_per_pack_item = Decimal("1.00")
            supplier_selection = {
                "reason_code": "unspecified_supplier",
                "preferred_supplier_available": False,
                "selected_supplier_priority": None,
                "selected_supplier_preferred": False,
                "pricing_available": False,
            }

            if suppliers:
                supplier_selection = (
                    await engine.context_builder.choose_supplier_option(
                        suppliers, as_of_date=planning_date
                    )
                )
                if not supplier_selection:
                    if require_supplier:
                        raise ValueError(
                            f"Ingredient {ingredient_id} has no usable supplier option; review cadence and retry EOD"
                        )
                    continue

                supplier = supplier_selection["supplier"]
                ingredient_supplier_id = supplier.ingredient_supplier_id
                supplier_id = supplier.supplier_id
                lead_time = supplier.lead_time_days or 0
                supplier_unit = supplier.unit or supplier_unit
                min_order_quantity = Decimal(
                    str(supplier.min_order_quantity or 0)
                ).quantize(Decimal("0.000001"))
                pack_size = supplier.pack_size or 1
                quantity_per_pack_item = Decimal(
                    str(supplier.quantity_per_pack_item or 1)
                ).quantize(Decimal("0.000001"))

            else:
                if require_supplier:
                    raise ValueError(
                        f"Ingredient {ingredient_id} has no supplier mapping; configure it and retry EOD"
                    )
                logger.info(
                    "[PO_SUGGEST] No suppliers configured for ingredient=%s; using unspecified supplier fallback",
                    ingredient_id,
                )

            inventory = await self.inventory_repo.get_inventory_by_ingredient(
                ingredient_id
            )
            if inventory:
                if inventory.shelf_life_days is not None:
                    shelf_life = inventory.shelf_life_days
                    shelf_life_source = "inventory"
                elif supplier and supplier.shelf_life_days is not None:
                    shelf_life = supplier.shelf_life_days
                    shelf_life_source = "supplier"
                elif not suppliers:
                    shelf_life = horizon_days
                    shelf_life_source = "forecast_horizon"
                else:
                    shelf_life = 0
                    shelf_life_source = "missing_assumed_zero"
                inventory_unit = inventory.unit
                current_stock = Decimal(str(inventory.quantity_on_hand or 0)).quantize(
                    Decimal("0.000001")
                )
                inventory_source = "inventory_summary"
            else:
                shelf_life = (
                    supplier.shelf_life_days
                    if supplier and supplier.shelf_life_days is not None
                    else (0 if require_supplier else horizon_days)
                )
                inventory_unit = supplier_unit
                current_stock = Decimal("0.00")
                shelf_life_source = (
                    "supplier"
                    if supplier and supplier.shelf_life_days is not None
                    else (
                        "missing_assumed_zero"
                        if require_supplier
                        else "forecast_horizon"
                    )
                )
                inventory_source = "missing_assumed_zero"

            daily_forecast = ingredient_forecast[ingredient_id].get(
                "daily_breakdown", []
            )
            unit = ingredient_forecast[ingredient_id].get("unit", "?")

            today = planning_date

            try:
                decision = await engine.build_reorder_decision(
                    ingredient_id=ingredient_id,
                    unit=unit,
                    lead_time=lead_time,
                    daily_forecast=daily_forecast,
                    supplier=supplier,
                    as_of_date=today,
                    shelf_life_days=shelf_life,
                    current_stock=current_stock,
                    current_unit=inventory_unit or supplier_unit,
                    moq=min_order_quantity,
                    manage_alerts=True,
                )
            except ValueError as exc:
                logger.warning(
                    "[PO_SUGGEST] Skip ingredient=%s due to invalid replenishment policy configuration: %s",
                    ingredient_id,
                    exc,
                )
                continue

            if not decision["should_reorder"]:
                continue

            if supplier_id is not None:
                supplier_obj = await self.supplier_repo.get_by_id(supplier_id)
                supplier_name = (
                    supplier_obj.name if supplier_obj else f"Supplier {supplier_id}"
                )

            # Convert units
            packed = pack_order(
                decision,
                stock_unit=inventory_unit,
                supplier_unit=supplier_unit,
                pack_size=pack_size,
                quantity_per_pack_item=quantity_per_pack_item,
                minimum_quantity=min_order_quantity,
            )
            converted_qty = convert_unit(
                decision["final_quantity"], inventory_unit, supplier_unit
            )
            quantity_per_pack = packed["pack_quantity"]
            packs_to_order = packed["pack_count"]
            total_quantity_ordered = packed["quantity"]

            # Get ingredient and supplier names
            explanation = build_explanation_payload(
                decision=decision,
                supplier_selection=supplier_selection,
                supplier_name=supplier_name,
                inventory_unit=inventory_unit,
                supplier_unit=supplier_unit,
                converted_quantity_needed=converted_qty,
                pack_size=pack_size,
                quantity_per_pack_item=quantity_per_pack_item,
                packs_to_order=packs_to_order,
                total_quantity_ordered=total_quantity_ordered,
                assumption_flags={
                    "inventory_source": inventory_source,
                    "lead_time_source": (
                        "supplier"
                        if supplier and supplier.lead_time_days is not None
                        else (
                            "no_supplier_assumed_zero"
                            if not suppliers
                            else "missing_assumed_zero"
                        )
                    ),
                    "moq_source": (
                        "supplier"
                        if supplier and supplier.min_order_quantity is not None
                        else (
                            "no_supplier_assumed_zero"
                            if not suppliers
                            else "missing_assumed_zero"
                        )
                    ),
                    "shelf_life_source": shelf_life_source,
                    "unit_conversion_fallback": False,
                    "pricing_missing": supplier is None
                    or supplier.cost_per_unit is None,
                },
            )

            explanation["review_required"] = packed["review_required"]
            explanation.setdefault("warnings", []).extend(packed["warnings"])
            explanation.setdefault("assumption_flags", {}).setdefault(
                "warnings", []
            ).extend(packed["warnings"])

            suggestion = {
                "ingredient_id": ingredient_id,
                "ingredient_name": ingredient_name,
                "pack_quantity": float(quantity_per_pack),
                "review_required": packed["review_required"],
                "next_order_date": decision.get("next_order_date"),
                "expected_delivery_date": decision.get("next_delivery_date"),
                "ingredient_supplier_id": ingredient_supplier_id,
                "supplier_id": supplier_id,
                "supplier_name": supplier_name,
                "current_stock": float(decision["current_stock"]),
                "raw_quantity_needed": float(converted_qty),
                "quantity_to_order": float(total_quantity_ordered),
                "packs_to_order": packs_to_order,
                "pack_size": pack_size,
                "quantity_per_pack_item": float(quantity_per_pack_item),
                "unit": supplier_unit,
                "unit_price": float(supplier.cost_per_unit or 0) if supplier else 0.0,
                "line_total": float(total_quantity_ordered)
                * (float(supplier.cost_per_unit or 0) if supplier else 0.0),
                "lead_time_days": lead_time,
                "min_order_quantity": float(min_order_quantity),
                "lead_demand": float(decision["lead_demand"]),
                "shelf_demand": float(decision["shelf_demand"]),
                "explanation": explanation,
            }

            if require_supplier:
                suggestion.update(
                    {
                        "forecast_unit": inventory_unit,
                        "converted_quantity_needed": float(converted_qty),
                        "suggested_packs_to_order": packs_to_order,
                        "total_quantity_ordered": float(total_quantity_ordered),
                        "supplier_unit": supplier_unit,
                        "inventory_unit": inventory_unit,
                        "shelf_life_days": shelf_life,
                    }
                )
            if review_required:
                suggestion["review_required"] = True
                explanation["review_required"] = True
                explanation.setdefault("warnings", []).append(
                    "Sales history or incomplete/excess prep requires review"
                )
            all_suggestions.append(suggestion)

        return all_suggestions
