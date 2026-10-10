from app.services.replenishment.values import to_decimal
from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from app.repositories.ingredients_repo import IngredientRepository
from app.repositories.ingredient_supplier_repo import IngredientSupplierRepository
from app.repositories.inventory_repo import InventoryRepository
from app.repositories.purchase_order_items_repo import PurchaseOrderItemRepository
from app.services.utils.unit_conversion import convert_unit
from app.repositories.recipe_ingredients_repo import RecipeIngredientRepository
from app.repositories.batch_recipe_ingredients_repo import (
    BatchRecipeIngredientRepository,
)
from app.repositories.menu_item_recipes_repo import MenuItemRecipeRepository
from app.services.inventory.statistics_service import InventoryStatsService
from app.services.replenishment.context_builder import ReorderContextBuilder
from app.services.replenishment.policy_bootstrap import PolicyBootstrapService
from app.services.replenishment.policy_math import PolicyCalculator
from app.repositories.alerts_repo import AlertRepository
from app.core.logging import logger
from app.utils.logger_helpers import log_method
import math


class ReorderForecastEngine:
    """
    Engine for calculating reorder points, safety stock, and suggested reorder quantities
    for ingredients based on inventory statistics and forecasting data.
    """

    def __init__(
        self, db: AsyncSession, restaurant_id: int, subscription_tier: str = None
    ):
        """
        Initialize the reorder forecast engine with the necessary repositories and services.

        Args:
            db (AsyncSession): The async database session.
            restaurant_id (int): ID of the restaurant for which forecast data is handled.
        """
        self.db = db
        self.restaurant_id = restaurant_id
        self.subscription_tier = subscription_tier
        self.ingredient_repo = IngredientRepository(db, restaurant_id)
        self.ingredient_supplier_repo = IngredientSupplierRepository(db, restaurant_id)
        self.stats_service = InventoryStatsService(db, restaurant_id)
        self.alert_repo = AlertRepository(db, restaurant_id)
        self._abc_cache: Dict[int, str] = {}
        self.context_builder = ReorderContextBuilder(
            self.ingredient_repo,
            PurchaseOrderItemRepository(db, restaurant_id),
            self.stats_service,
        )
        self.policy_math = PolicyCalculator(
            self.context_builder,
            self.calculate_safety_stock,
            RecipeIngredientRepository(db, restaurant_id),
            BatchRecipeIngredientRepository(db, restaurant_id),
            MenuItemRecipeRepository(db, restaurant_id),
        )
        self.policy_bootstrap = PolicyBootstrapService(
            db,
            self.ingredient_repo,
            self.ingredient_supplier_repo,
            InventoryRepository(db, restaurant_id),
            self.context_builder,
            self.policy_math,
        )

    async def _dispatch_policy_quantities(
        self,
        *,
        ingredient_id: int,
        policy_type: str,
        demand_context: Dict[str, Any],
        daily_forecast: List[Any],
        inventory_position_context: Dict[str, Any],
        service_level_z: Decimal,
        supplier: Optional[Any],
        as_of_date: date,
    ) -> Dict[str, Any]:
        if policy_type == "fresh_perishable":
            return self.policy_math.build_fresh_perishable_decision(
                demand_context=demand_context,
                daily_forecast=daily_forecast,
                inventory_position_context=inventory_position_context,
                supplier=supplier,
                as_of_date=as_of_date,
            )
        if policy_type == "stable_stocked":
            return await self.policy_math.build_stable_stocked_decision(
                ingredient_id=ingredient_id,
                demand_context=demand_context,
                inventory_position_context=inventory_position_context,
                service_level_z=service_level_z,
            )
        if policy_type == "recipe_dependent":
            return await self.policy_math.build_recipe_dependent_decision(
                ingredient_id=ingredient_id,
                demand_context=demand_context,
                inventory_position_context=inventory_position_context,
            )
        if policy_type == "intermittent_low_turn":
            return self.policy_math.build_intermittent_low_turn_decision(
                demand_context=demand_context,
                daily_forecast=daily_forecast,
                inventory_position_context=inventory_position_context,
                as_of_date=as_of_date,
            )

        raise ValueError(f"unsupported replenishment policy_type: {policy_type}")

    async def _get_abc_context(self, ingredient_id: int) -> Dict[str, Any]:
        cached = self._abc_cache.get(ingredient_id)
        if cached:
            return {"abc_class": cached, "used_default": False}

        ingredient = await self.ingredient_repo.get_by_id(ingredient_id)
        abc_class = (getattr(ingredient, "abc_class", None) or "C").upper()
        self._abc_cache[ingredient_id] = abc_class
        return {
            "abc_class": abc_class,
            "used_default": getattr(ingredient, "abc_class", None) in (None, ""),
        }

    def _build_stock_position_cap_context(
        self,
        *,
        inventory_position: Decimal,
        lead_demand: Decimal,
        capped_tail_demand: Decimal,
        safety_stock: Decimal,
        max_allowed: Decimal,
    ) -> Dict[str, Decimal]:
        max_target_stock = (
            to_decimal(lead_demand)
            + to_decimal(safety_stock)
            + to_decimal(capped_tail_demand)
        ).quantize(Decimal("0.000001"))
        max_order_cap = max(
            max_target_stock - to_decimal(inventory_position),
            Decimal("0.00"),
        ).quantize(Decimal("0.000001"))
        effective_constraint_cap = min(max_order_cap, max_allowed).quantize(
            Decimal("0.000001")
        )
        return {
            "max_target_stock": max_target_stock,
            "max_order_cap": max_order_cap,
            "effective_constraint_cap": effective_constraint_cap,
        }

    def _build_moq_review_context(
        self,
        *,
        policy_type: str,
        policy_safe_quantity: Decimal,
        moq_floor: Decimal,
        effective_constraint_cap: Decimal,
        final_quantity: Decimal,
    ) -> Dict[str, Any]:
        cap_warning = None
        if policy_type == "fresh_perishable":
            if moq_floor > to_decimal(policy_safe_quantity):
                cap_warning = "configured MOQ exceeds waste-safe cap; review required"
        elif moq_floor > to_decimal(effective_constraint_cap):
            cap_warning = "configured MOQ exceeds stock-position cap; review required"

        moq_review_required = bool(cap_warning)
        policy_review_warnings = [cap_warning] if cap_warning else []

        if policy_type == "intermittent_low_turn":
            intermittent_review_flags = (
                self.policy_math.build_intermittent_review_flags(
                    policy_safe_quantity=policy_safe_quantity,
                    moq_floor=moq_floor,
                    final_quantity=final_quantity,
                )
            )
            moq_review_required = (
                moq_review_required or intermittent_review_flags["moq_review_required"]
            )
            for warning in intermittent_review_flags["policy_review_warnings"]:
                if warning not in policy_review_warnings:
                    policy_review_warnings.append(warning)

        return {
            "moq_review_required": moq_review_required,
            "policy_review_warnings": policy_review_warnings,
        }

    async def build_reorder_decision(
        self,
        *,
        ingredient_id: int,
        unit: str,
        lead_time: int,
        daily_forecast: Optional[List[Any]] = None,
        supplier: Optional[Any] = None,
        as_of_date: Optional[date] = None,
        shelf_life_days: Optional[int] = None,
        current_stock: Optional[Decimal] = None,
        current_unit: Optional[str] = None,
        moq: Optional[Decimal] = None,
        manage_alerts: bool = True,
    ) -> Dict[str, Any]:
        abc_context = await self._get_abc_context(ingredient_id)
        abc_class = abc_context["abc_class"]
        if daily_forecast is None:
            raise ValueError("daily_forecast is required for reorder decisions")
        daily_forecast = daily_forecast or []

        if current_stock is None or current_unit is None:
            current_stock, current_unit = (
                await self.stats_service.get_current_inventory(ingredient_id)
            )
        current_stock = to_decimal(current_stock)
        current_unit = current_unit or unit or ""
        total_stock = current_stock
        excluded_expiring_stock = Decimal("0.00")
        projected_waste_quantity = Decimal("0.00")
        usable_until_date = None
        inventory_source = "inventory_summary"
        inventory_conversion_fallback = False
        fefo_applied = False
        lot_projection_summary: List[Dict[str, Any]] = []

        if moq is None:
            moq = await self.stats_service.get_moq(ingredient_id)
        if supplier is not None:
            moq = convert_unit(Decimal(str(moq)), supplier.unit, current_unit)
        moq = to_decimal(moq)
        daily_forecast = [
            (day, convert_unit(Decimal(str(quantity)), unit, current_unit))
            for day, quantity in daily_forecast
        ]
        self.stats_service.as_of_date = as_of_date or date.today()

        anchor_date = as_of_date or date.today()
        normalized_shelf_life_days = (
            max(int(shelf_life_days), 0) if shelf_life_days is not None else None
        )
        policy_context = await self.context_builder.resolve_policy_context(
            ingredient_id,
            shelf_life_days=normalized_shelf_life_days,
        )
        demand_context = await self.context_builder.build_demand_context(
            ingredient_id=ingredient_id,
            daily_forecast=daily_forecast,
            supplier=supplier,
            as_of_date=anchor_date,
            lead_time=lead_time,
            shelf_life_days=normalized_shelf_life_days,
            current_unit=current_unit,
            current_stock=current_stock,
        )
        cadence_context = demand_context["cadence_context"]
        effective_lead_days = demand_context["effective_lead_days"]
        lead_demand = demand_context["lead_demand"]
        shelf_demand = demand_context["shelf_demand"]
        capped_tail_demand = to_decimal(
            demand_context.get("capped_tail_demand", shelf_demand)
        )
        total_demand = demand_context["total_demand"]
        coverage_days = demand_context["coverage_days"]
        uncapped_coverage_days = demand_context["uncapped_coverage_days"]
        coverage_capped_by_shelf_life = demand_context["coverage_capped_by_shelf_life"]
        usable_until_date = demand_context["usable_until_date"]
        current_stock = demand_context["current_stock"]
        current_unit = demand_context["current_unit"]
        total_stock = demand_context["total_stock"]
        excluded_expiring_stock = demand_context["excluded_expiring_stock"]
        projected_waste_quantity = demand_context.get(
            "projected_waste_quantity",
            excluded_expiring_stock,
        )
        inventory_source = demand_context["inventory_source"]
        inventory_conversion_fallback = demand_context["inventory_conversion_fallback"]
        fefo_applied = bool(demand_context.get("fefo_applied"))
        lot_projection_summary = demand_context.get("lot_projection_summary") or []
        inventory_position_context = (
            self.context_builder.build_inventory_position_context(
                demand_context=demand_context,
            )
        )

        service_level_z = policy_context["service_level_z"]
        policy_quantities = await self._dispatch_policy_quantities(
            ingredient_id=ingredient_id,
            policy_type=policy_context["policy_type"],
            demand_context=demand_context,
            daily_forecast=daily_forecast,
            inventory_position_context=inventory_position_context,
            service_level_z=service_level_z,
            supplier=supplier,
            as_of_date=anchor_date,
        )

        reorder_point = policy_quantities["reorder_point"]
        reorder_target = policy_quantities["reorder_target"]
        raw_order_quantity = to_decimal(
            policy_quantities.get(
                "raw_order_quantity",
                max(
                    reorder_target - inventory_position_context["inventory_position"],
                    Decimal("0.00"),
                ),
            )
        )
        policy_capped_quantity = to_decimal(
            policy_quantities.get("policy_capped_quantity", raw_order_quantity)
        )
        policy_safe_quantity = to_decimal(
            policy_quantities.get("policy_safe_quantity", policy_capped_quantity)
        )
        safety_stock = to_decimal(
            policy_quantities.get(
                "safety_stock",
                policy_quantities.get("policy_buffer_quantity"),
            )
        )
        inventory_position = inventory_position_context["inventory_position"]
        max_allowed = await self.calculate_max_order(
            ingredient_id, current_stock, current_unit=current_unit
        )
        cap_context = self._build_stock_position_cap_context(
            inventory_position=inventory_position,
            lead_demand=lead_demand,
            capped_tail_demand=capped_tail_demand,
            safety_stock=to_decimal(policy_quantities.get("policy_buffer_quantity")),
            max_allowed=max_allowed,
        )
        max_target_stock = cap_context["max_target_stock"]
        max_order_cap = cap_context["max_order_cap"]
        effective_constraint_cap = cap_context["effective_constraint_cap"]
        policy_safe_quantity = min(
            policy_safe_quantity,
            effective_constraint_cap,
        ).quantize(Decimal("0.000001"))
        buffered_quantity = min(
            policy_capped_quantity,
            effective_constraint_cap,
        ).quantize(Decimal("0.000001"))
        moq_floor = (
            moq.quantize(Decimal("0.000001"))
            if buffered_quantity > 0
            else Decimal("0.00")
        )
        if policy_context["policy_type"] == "fresh_perishable":
            proposed_quantity = policy_safe_quantity
            final_quantity = max(policy_safe_quantity, Decimal("0.00")).quantize(
                Decimal("0.000001")
            )
        else:
            proposed_quantity = max(buffered_quantity, moq_floor)
            final_quantity = min(proposed_quantity, effective_constraint_cap)
            final_quantity = max(final_quantity, Decimal("0.00")).quantize(
                Decimal("0.000001")
            )
        review_context = self._build_moq_review_context(
            policy_type=policy_context["policy_type"],
            policy_safe_quantity=policy_safe_quantity,
            moq_floor=moq_floor,
            effective_constraint_cap=effective_constraint_cap,
            final_quantity=final_quantity,
        )
        trigger_met = bool(
            policy_quantities.get("trigger_met", inventory_position < reorder_point)
        )
        should_reorder = reorder_target > 0 and trigger_met and final_quantity > 0
        coverage_days = int(policy_quantities.get("coverage_days", coverage_days) or 0)
        coverage_capped_by_shelf_life = bool(
            policy_quantities.get(
                "coverage_capped_by_shelf_life",
                coverage_capped_by_shelf_life,
            )
        )

        logger.debug(
            "[REORDER] Decision ingredient=%s policy=%s abc=%s current=%s%s inventory_position=%s lead_demand=%s shelf_demand=%s reserve=%s moq=%s proposed=%s max_order_cap=%s max_allowed=%s final=%s",
            ingredient_id,
            policy_context["policy_type"],
            abc_class,
            current_stock,
            current_unit,
            inventory_position,
            lead_demand,
            shelf_demand,
            safety_stock,
            moq,
            proposed_quantity,
            max_order_cap,
            max_allowed,
            final_quantity,
        )

        if manage_alerts:
            if not should_reorder:
                await self.alert_repo.resolve_open_low_stock_alerts(ingredient_id)
            else:
                await self.create_low_stock_alert(
                    ingredient_id, current_stock, reorder_point
                )

        return {
            "ingredient_id": ingredient_id,
            "unit": unit,
            "current_stock": current_stock,
            "total_stock": total_stock,
            "excluded_expiring_stock": excluded_expiring_stock,
            "projected_waste_quantity": to_decimal(projected_waste_quantity),
            "current_unit": current_unit,
            "lead_demand": lead_demand.quantize(Decimal("0.000001")),
            "shelf_demand": shelf_demand.quantize(Decimal("0.000001")),
            "total_demand": total_demand.quantize(Decimal("0.000001")),
            "safety_stock": safety_stock,
            "reorder_point": reorder_point,
            "reorder_target": reorder_target,
            "raw_order_quantity": raw_order_quantity,
            "buffered_quantity": buffered_quantity,
            "moq": moq,
            "moq_floor": moq_floor,
            "max_allowed": max_allowed,
            "max_target_stock": max_target_stock,
            "max_order_cap": max_order_cap,
            "final_quantity": final_quantity,
            "effective_constraint_cap": effective_constraint_cap,
            "should_reorder": should_reorder,
            "skip_reason": (
                None
                if should_reorder
                else (
                    "no_forecast_demand"
                    if reorder_target <= 0
                    else (
                        "inventory_position_at_or_above_target_stock"
                        if policy_context["policy_type"]
                        in {
                            "fresh_perishable",
                            "recipe_dependent",
                            "intermittent_low_turn",
                        }
                        else "stock_at_or_above_reorder_point"
                    )
                )
            ),
            "service_level_z": service_level_z,
            "abc_class": abc_class,
            "abc_multiplier": None,
            "abc_defaulted": abc_context["used_default"],
            "demand_source": demand_context["demand_source"],
            "reorder_method": policy_quantities["reorder_method"],
            "policy_buffer_quantity": policy_quantities["policy_buffer_quantity"],
            "reserve_type": policy_quantities.get("reserve_type"),
            "policy_type": policy_context["policy_type"] if policy_context else None,
            "policy_assignment_mode": (
                policy_context["policy_assignment_mode"] if policy_context else None
            ),
            "target_service_level": (
                policy_context["target_service_level"] if policy_context else None
            ),
            "service_level_source": (
                policy_context["service_level_source"] if policy_context else None
            ),
            "policy_override_reason": (
                policy_context["policy_override_reason"] if policy_context else None
            ),
            "policy_inferred": (
                policy_context["policy_inferred"] if policy_context else False
            ),
            "effective_lead_days": effective_lead_days,
            "coverage_days": coverage_days,
            "uncapped_coverage_days": uncapped_coverage_days,
            "coverage_capped_by_shelf_life": coverage_capped_by_shelf_life,
            "demand_event_count": demand_context["demand_event_count"],
            "next_event_demand": demand_context["next_event_demand"],
            "inventory_position": inventory_position,
            "inbound_quantity": inventory_position_context["inbound_quantity"],
            "backorder_quantity": inventory_position_context["backorder_quantity"],
            "inbound_quantity_assumed_zero": inventory_position_context[
                "inbound_quantity_assumed_zero"
            ],
            "backorder_quantity_assumed_zero": inventory_position_context[
                "backorder_quantity_assumed_zero"
            ],
            "assumption_warnings": inventory_position_context["assumption_warnings"],
            "policy_safe_quantity": policy_safe_quantity,
            "spoilage_cap_quantity": policy_quantities.get("spoilage_cap_quantity"),
            "usable_window_days": policy_quantities.get("usable_window_days"),
            "forecast_use": policy_quantities.get("forecast_use"),
            "net_requirement_quantity": policy_quantities.get(
                "net_requirement_quantity"
            ),
            "recipe_dependency_mode": policy_quantities.get("recipe_dependency_mode"),
            "recipe_count": policy_quantities.get("recipe_count"),
            "batch_recipe_count": policy_quantities.get("batch_recipe_count"),
            "menu_item_count": policy_quantities.get("menu_item_count"),
            "menu_guard_quantity": policy_quantities.get("menu_guard_quantity"),
            "batch_guard_quantity": policy_quantities.get("batch_guard_quantity"),
            "demand_sparsity_classification": policy_quantities.get(
                "demand_sparsity_classification"
            ),
            "event_spacing_days": policy_quantities.get("event_spacing_days") or [],
            "days_until_next_event": policy_quantities.get("days_until_next_event"),
            "moq_review_required": review_context["moq_review_required"],
            "review_required": bool(
                review_context["moq_review_required"]
                or demand_context.get("inventory_reconciliation_required")
                or demand_context.get("supply_timing_review")
            ),
            "inventory_reconciliation_required": demand_context.get(
                "inventory_reconciliation_required", False
            ),
            "pre_delivery_shortfall": demand_context.get(
                "pre_delivery_shortfall", Decimal("0")
            ),
            "policy_review_warnings": review_context["policy_review_warnings"],
            "usable_until_date": usable_until_date,
            "fefo_applied": fefo_applied,
            "lot_projection_summary": lot_projection_summary,
            "inventory_source": inventory_source,
            "inventory_conversion_fallback": inventory_conversion_fallback,
            "next_order_date": (
                cadence_context["next_order_date"] if cadence_context else None
            ),
            "next_delivery_date": (
                cadence_context["next_delivery_date"] if cadence_context else None
            ),
            "days_until_next_order": (
                cadence_context["days_until_next_order"] if cadence_context else None
            ),
            "review_period_days": (
                cadence_context["review_period_days"] if cadence_context else None
            ),
            "protection_window_days": (
                uncapped_coverage_days if cadence_context else None
            ),
            "order_schedule_type": (
                cadence_context["order_schedule_type"] if cadence_context else None
            ),
            "allowed_order_days": (
                cadence_context["allowed_order_days"] if cadence_context else []
            ),
            "allowed_delivery_days": (
                cadence_context["allowed_delivery_days"] if cadence_context else []
            ),
            "cadence_source": (
                cadence_context["cadence_source"] if cadence_context else None
            ),
            "cadence_confidence_score": (
                cadence_context["cadence_confidence_score"] if cadence_context else None
            ),
            "cadence_warnings": cadence_context["warnings"] if cadence_context else [],
        }

    @log_method("Reorder: Safety Stock")
    async def calculate_safety_stock(
        self,
        ingredient_id: int,
        lead_time: int,
        service_level_z: Decimal,
        *,
        current_unit: Optional[str] = None,
    ) -> Decimal:
        """
        Calculate the safety stock for an ingredient based on its standard deviation of usage and lead time.

        Args:
            ingredient_id (int): ID of the ingredient.
            lead_time (int): Lead time in days for ordering the ingredient.

        Returns:
            Decimal: The calculated safety stock rounded to two decimal places.
        """
        if lead_time <= 0:
            return Decimal("0.00")
        stddev_usage = await self.stats_service.get_std_dev_usage(ingredient_id)
        target_unit = current_unit
        if target_unit:
            ingredient = await self.ingredient_repo.get_by_id(ingredient_id)
            stddev_usage = convert_unit(stddev_usage, ingredient.unit, target_unit)
        safety_stock = service_level_z * stddev_usage * Decimal(math.sqrt(lead_time))
        safety_stock = safety_stock.quantize(Decimal("0.000001"))
        logger.debug(
            f"[REORDER] SafetyStock ingredient={ingredient_id} stddev={stddev_usage} lead_time={lead_time} value={safety_stock}"
        )
        return safety_stock

    @log_method("Reorder: Max Order")
    async def calculate_max_order(
        self,
        ingredient_id: int,
        current_stock: Decimal,
        *,
        current_unit: Optional[str] = None,
    ) -> Decimal:
        """
        Calculate the maximum allowable order quantity for an ingredient based on its max stock level and current stock.

        Args:
            ingredient_id (int): ID of the ingredient.
            current_stock (Decimal): Current inventory level of the ingredient.

        Returns:
            Decimal: The maximum allowable order quantity.
        """
        max_stock = await self.stats_service.get_max_stock_level(ingredient_id)
        if max_stock is not None:
            target_unit = current_unit
            if target_unit:
                ingredient = await self.ingredient_repo.get_by_id(ingredient_id)
                max_stock = convert_unit(max_stock, ingredient.unit, target_unit)
            max_allowed = max_stock - current_stock
            max_allowed = max(max_allowed, Decimal(0))
            logger.debug(
                f"[REORDER] MaxOrder ingredient={ingredient_id} max_stock={max_stock} current={current_stock} allowed={max_allowed}"
            )
            return max_allowed
        logger.debug(f"[REORDER] MaxOrder ingredient={ingredient_id} no_limit")
        return Decimal("Infinity")

    @log_method("Reorder: Classify All ABC")
    async def classify_all_ingredients(self, days: int = 90):
        """
        Automatically classify all ingredients based on their consumption value (usage * cost)
        over the past `days`. Updates the ABC classification in the ingredients table.

        Args:
            days (int, optional): Number of days to consider for classification. Defaults to 90.
        """
        ingredients = await self.ingredient_repo.get_all()
        usage_data = []

        self._abc_cache = {}

        for ingredient in ingredients:
            usage = await self.stats_service.get_total_usage_last_n_days(
                ingredient.ingredient_id, days
            )
            supplier = await self.ingredient_supplier_repo.get_preferred_or_lowest_priority_supplier(
                ingredient.ingredient_id
            )
            cost_value = supplier.cost_per_unit if supplier else None
            cost = Decimal(cost_value or 0)
            if supplier:
                usage = convert_unit(usage, ingredient.unit, supplier.unit)
            value = usage * cost
            usage_data.append((ingredient.ingredient_id, value, ingredient.abc_class))

        if not usage_data:
            logger.info("[REORDER] ABC classify none_found")
            return

        usage_data.sort(key=lambda x: x[1], reverse=True)
        total_value = sum(v for _, v, _ in usage_data)
        if total_value == 0:
            logger.info(
                f"[REORDER] ABC classify zero_total_value days={days} default_all=C"
            )

        cumulative = Decimal("0")

        for ingredient_id, value, current_class in usage_data:
            cumulative += value
            pct = (
                (cumulative / total_value * Decimal("100"))
                if total_value
                else Decimal("100")
            )
            if pct <= Decimal("70"):
                abc = "A"
            elif pct <= Decimal("90"):
                abc = "B"
            else:
                abc = "C"

            self._abc_cache[ingredient_id] = abc

            if current_class != abc:
                await self.ingredient_repo.update(ingredient_id, {"abc_class": abc})
                logger.debug(
                    f"[REORDER] ABC update ingredient={ingredient_id} from={current_class} to={abc} value={value} pct={pct}"
                )
            else:
                logger.debug(
                    f"[REORDER] ABC unchanged ingredient={ingredient_id} class={abc} value={value} pct={pct}"
                )

    @log_method("Reorder: Low Stock Alert")
    async def create_low_stock_alert(
        self, ingredient_id: int, current_stock: Decimal, reorder_point: Decimal
    ):
        ingredient = await self.ingredient_repo.get_by_id(
            ingredient_id, for_update=True
        )
        message = (
            f"Low stock alert: '{ingredient.name}' stock is at {current_stock} "
            f"which is below the reorder point ({reorder_point})."
        )
        alert_meta = {
            "ingredient_id": ingredient_id,
            "current_stock": float(current_stock),
            "reorder_point": float(reorder_point),
        }
        existing_alert = await self.alert_repo.get_open_low_stock_alert(ingredient_id)
        if existing_alert:
            await self.alert_repo.update(
                existing_alert.alert_id,
                {
                    "message": message,
                    "meta": alert_meta,
                },
            )
            logger.info(
                f"[REORDER] AlertUpdated ingredient={ingredient_id} current={current_stock} reorder_point={reorder_point}"
            )
            return

        alert_data = {
            "restaurant_id": self.restaurant_id,
            "employee_id": None,  # system-generated
            "role": "system",
            "alert_type": "LowStock",
            "message": message,
            "status": "Active",
            "is_acknowledged": 0,
            "severity": "warning",
            "meta": alert_meta,
        }
        await self.alert_repo.create(alert_data)
        logger.info(
            f"[REORDER] AlertCreated ingredient={ingredient_id} current={current_stock} reorder_point={reorder_point}"
        )
