from app.services.utils.forecast_snapshot import restore
from app.services.reorder.pack_contract import pack_order

from typing import Any, Dict, List, Optional, Union
from decimal import Decimal
from datetime import date, datetime, timedelta
from sqlalchemy.ext.asyncio import AsyncSession
from app.repositories.inventory_repo import InventoryRepository
from app.repositories.supplier_repo import SupplierRepository
from app.repositories.ingredient_supplier_repo import IngredientSupplierRepository
from app.repositories.ingredients_repo import IngredientRepository
from app.repositories.ingredient_forecast_breakdown_repo import IngredientForecastBreakdownRepository
from app.repositories.forecast_run_ledger_repo import ForecastRunLedgerRepository
from app.repositories.forecasts_repo import ForecastRepository
from app.services.utils.unit_conversion import convert_unit
from app.services.purchasing.notes import (
    build_purchase_order_explanation_item,
    build_purchase_order_review_context,
)
from app.services.utils.forecast_contract import build_forecast_contract

from app.services.purchasing.order_service import PurchaseOrderService
from app.services.purchasing.serialization import UNSPECIFIED_SUPPLIER_NAME


class InventoryService:
    UNSPECIFIED_SUPPLIER_NAME = UNSPECIFIED_SUPPLIER_NAME


    # --- Purchase Orders ---


    async def generate_purchase_order_suggestions(
        self, 
        horizon_days: int = 7, 
        use_cached_forecast: bool = True
    ) -> dict:
        """
        Generate PO suggestions based on forecast data.
        
        Args:
            horizon_days: Number of days to forecast for ordering
            use_cached_forecast: If True, use cached forecast from last EOD run.
                                If False, run fresh forecast (slower but more accurate).
        
        Returns:
            dict with 'suggestions' grouped by supplier, 'last_eod_run_date', and 'forecast_source'
        """
        import math
        from decimal import Decimal
        from app.repositories.restaurants_repo import RestaurantRepository
        from app.services.reorder_forecast_engine import ReorderForecastEngine
        from app.services.forecasting_engine import ForecastingEngine
        from app.core.logging import logger

        restaurant_repo = RestaurantRepository(self.db, self.restaurant_id)
        reorder_engine = ReorderForecastEngine(self.db, self.restaurant_id, self.subscription_tier)

        restaurant = await restaurant_repo.get_by_id(self.restaurant_id)
        from app.utils.business_date import trading_date
        self.planning_date = trading_date(datetime.utcnow(), restaurant)
        last_eod_run_date = getattr(restaurant, 'last_eod_run_date', None)
        resolved_cached_run_date = await self._resolve_cached_forecast_run_date(last_eod_run_date)

        ingredient_forecast: Dict[int, Dict[str, Any]] = {}
        recent_eod_metadata = await self._get_forecast_batch_metadata(resolved_cached_run_date)
        forecast_state = self._build_forecast_state(
            forecast_source="cached" if use_cached_forecast else "fresh",
            forecast_source_type="eod" if use_cached_forecast else "on_demand",
            forecast_run_date=resolved_cached_run_date if use_cached_forecast else None,
            forecast_generated_at=None,
            forecast_reused=use_cached_forecast,
            forecast_stale=False,
            forecast_status="ready",
            forecast_status_message=(
                "Using the latest finalized EOD forecast for reorder suggestions."
                if use_cached_forecast
                else "Using a fresh on-demand forecast preview for reorder suggestions."
            ),
            **(recent_eod_metadata if use_cached_forecast else {"forecast_confidence_score": None, "forecast_version": None}),
        )

        async def load_recent_eod_forecast() -> tuple[Dict[int, Dict[str, Any]], Optional[Any], Optional[date]]:
            effective_run_date = await self._resolve_cached_forecast_run_date(last_eod_run_date)
            if effective_run_date is None:
                return {}, None, None

            ledger = await self._get_last_eod_ledger(effective_run_date)
            if not ledger or not getattr(ledger, "finalized", False):
                return {}, ledger, effective_run_date
            cached_forecast = await self._load_cached_ingredient_forecast(
                horizon_days=horizon_days,
                ledger_finished_at=getattr(ledger, "finished_at", None),
                forecast_run_date=effective_run_date,
            )
            return cached_forecast, ledger, effective_run_date

        if use_cached_forecast:
            cached_forecast, ledger, effective_run_date = await load_recent_eod_forecast()
            ingredient_forecast = cached_forecast
            forecast_state["forecast_generated_at"] = self._serialize_forecast_timestamp(
                getattr(ledger, "finished_at", None) or effective_run_date
            )
            forecast_state["forecast_stale"] = self._is_forecast_stale(
                preferred_run_date=last_eod_run_date,
                authoritative_run_date=effective_run_date,
            )

            if ingredient_forecast:
                if forecast_state["forecast_stale"]:
                    forecast_state["forecast_status"] = "stale"
                    forecast_state["forecast_status_message"] = (
                        f"Using the most recent finalized EOD forecast from {effective_run_date.isoformat()}. "
                        "A newer EOD cycle still needs to finalize before this forecast becomes current."
                    )
                else:
                    forecast_state["forecast_status"] = "ready"
                    forecast_state["forecast_status_message"] = (
                        "Using the latest finalized EOD forecast for reorder suggestions."
                    )
            else:
                forecast_state["forecast_status"] = "failed"
                forecast_state["forecast_status_message"] = (
                    "The latest finalized EOD forecast did not include reusable ingredient breakdowns."
                    if effective_run_date is not None and ledger and getattr(ledger, "finalized", False)
                    else "No finalized EOD forecast was available to reuse."
                )
        else:
            forecasting_engine = ForecastingEngine(
                self.db, self.restaurant_id, self.subscription_tier
            )
            try:
                await forecasting_engine.initialize()
                ingredient_forecast = await forecasting_engine.run_forecasting_pipeline(
                    horizon_days=horizon_days,
                    reorder_horizon_days=horizon_days,
                    forecast_date=self.planning_date - timedelta(days=1),
                )
                self.forecast_history_quality = {"review_required": bool(getattr(forecasting_engine, "latest_material_plan", {}).get("review_required", False)) or any((menu.get("forecast_strategy") or {}).get("history_quality", {}).get("review_required", False) for menu in forecasting_engine.latest_menu_item_forecasts.values())}
                forecast_state["forecast_generated_at"] = self._serialize_forecast_timestamp(
                    datetime.utcnow()
                )
                forecast_state["forecast_reused"] = False
                forecast_state.update(await self._get_forecast_batch_metadata(self.planning_date - timedelta(days=1)))
                forecast_state["forecast_status_message"] = (
                    "Using a fresh on-demand forecast preview for reorder suggestions."
                )

                if not ingredient_forecast:
                    cached_forecast, ledger, effective_run_date = await load_recent_eod_forecast()
                    if cached_forecast:
                        cached_forecast_stale = self._is_forecast_stale(
                            preferred_run_date=last_eod_run_date,
                            authoritative_run_date=effective_run_date,
                        )
                        ingredient_forecast = cached_forecast
                        forecast_state.update(
                            self._build_forecast_state(
                                forecast_source="cached",
                                forecast_source_type="eod",
                                forecast_generated_at=self._serialize_forecast_timestamp(
                                    getattr(ledger, "finished_at", None) or effective_run_date
                                ),
                                forecast_reused=True,
                                forecast_stale=cached_forecast_stale,
                                forecast_status="degraded",
                                forecast_status_message=(
                                    "Fresh forecast returned no usable output. Using the latest finalized EOD forecast instead."
                                    if not cached_forecast_stale
                                    else (
                                        f"Fresh forecast returned no usable output. Using the most recent finalized EOD forecast from {effective_run_date.isoformat()} until the newer cycle finalizes."
                                    )
                                ),
                                **recent_eod_metadata,
                            )
                        )
                    else:
                        forecast_state["forecast_status"] = "failed"
                        forecast_state["forecast_status_message"] = (
                            "Fresh forecast produced no usable output and no finalized EOD forecast was available."
                        )
            except Exception as exc:
                logger.exception("[PO_SUGGEST] Fresh forecast failed: %s", exc)
                cached_forecast, ledger, effective_run_date = await load_recent_eod_forecast()
                if cached_forecast:
                    cached_forecast_stale = self._is_forecast_stale(
                        preferred_run_date=last_eod_run_date,
                        authoritative_run_date=effective_run_date,
                    )
                    ingredient_forecast = cached_forecast
                    forecast_state.update(
                        self._build_forecast_state(
                            forecast_source="cached",
                            forecast_source_type="eod",
                            forecast_generated_at=self._serialize_forecast_timestamp(
                                getattr(ledger, "finished_at", None) or effective_run_date
                            ),
                            forecast_reused=True,
                            forecast_stale=cached_forecast_stale,
                            forecast_status="degraded",
                            forecast_status_message=(
                                "Fresh forecast failed. Using the latest finalized EOD forecast instead."
                                if not cached_forecast_stale
                                else (
                                    f"Fresh forecast failed. Using the most recent finalized EOD forecast from {effective_run_date.isoformat()} until the newer cycle finalizes."
                                )
                            ),
                            **recent_eod_metadata,
                        )
                    )
                else:
                    forecast_state["forecast_status"] = "failed"
                    forecast_state["forecast_status_message"] = (
                        "Fresh forecast failed and no finalized EOD forecast was available."
                    )

        if getattr(self, "forecast_history_quality", {}).get("review_required"):
            forecast_state.update(self._build_forecast_state(
                forecast_source=forecast_state["forecast_source"],
                forecast_source_type=forecast_state["forecast_source_type"],
                forecast_run_date=forecast_state.get("forecast_run_date"),
                forecast_generated_at=forecast_state.get("forecast_generated_at"),
                forecast_reused=forecast_state["forecast_reused"], forecast_stale=forecast_state["forecast_stale"],
                forecast_status="degraded", forecast_status_message="Import completeness or demand censoring requires review"))
        if not ingredient_forecast:
            return {
                "suggestions": [],
                "all_items": [],
                "last_eod_run_date": str(resolved_cached_run_date) if resolved_cached_run_date else None,
                "horizon_days": horizon_days,
                **forecast_state,
            }
        
        # Generate suggestions from forecast
        suggestions_by_supplier = {}
        all_suggestions = []
        
        for ingredient_id in ingredient_forecast.keys():
            suppliers = await self.ingredient_supplier_repo.get_all_by_ingredient_id(ingredient_id)
            ingredient = await self.ingredient_repo.get_by_id(ingredient_id)
            ingredient_name = ingredient.name if ingredient else f"Ingredient {ingredient_id}"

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
                supplier_selection = await reorder_engine.choose_supplier_option(suppliers, as_of_date=self.planning_date)
                if not supplier_selection:
                    continue

                supplier = supplier_selection["supplier"]
                ingredient_supplier_id = supplier.ingredient_supplier_id
                supplier_id = supplier.supplier_id
                lead_time = supplier.lead_time_days or 0
                supplier_unit = supplier.unit or supplier_unit
                min_order_quantity = Decimal(str(supplier.min_order_quantity or 0)).quantize(
                    Decimal("0.000001")
                )
                pack_size = supplier.pack_size or 1
                quantity_per_pack_item = Decimal(str(supplier.quantity_per_pack_item or 1)).quantize(
                    Decimal("0.000001")
                )

                supplier_obj = await self.supplier_repo.get_by_id(supplier_id)
                supplier_name = supplier_obj.name if supplier_obj else f"Supplier {supplier_id}"
            else:
                logger.info(
                    "[PO_SUGGEST] No suppliers configured for ingredient=%s; using unspecified supplier fallback",
                    ingredient_id,
                )

            inventory = await self.inventory_repo.get_inventory_by_ingredient(ingredient_id)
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
                shelf_life = supplier.shelf_life_days if supplier and supplier.shelf_life_days is not None else horizon_days
                inventory_unit = supplier_unit
                current_stock = Decimal("0.00")
                shelf_life_source = (
                    "supplier"
                    if supplier and supplier.shelf_life_days is not None
                    else "forecast_horizon"
                )
                inventory_source = "missing_assumed_zero"

            daily_forecast = ingredient_forecast[ingredient_id].get("daily_breakdown", [])
            unit = ingredient_forecast[ingredient_id].get("unit", "?")

            today = self.planning_date

            try:
                decision = await reorder_engine.build_reorder_decision(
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

            # Convert units
            packed = pack_order(decision, stock_unit=inventory_unit,
                supplier_unit=supplier_unit, pack_size=pack_size,
                quantity_per_pack_item=quantity_per_pack_item,
                minimum_quantity=min_order_quantity)
            converted_qty = convert_unit(decision["final_quantity"], inventory_unit, supplier_unit)
            quantity_per_pack = packed["pack_quantity"]
            packs_to_order = packed["pack_count"]
            total_quantity_ordered = packed["quantity"]
            unit_conversion_fallback = False

            # Get ingredient and supplier names
            explanation = reorder_engine.build_explanation_payload(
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
                        else ("no_supplier_assumed_zero" if not suppliers else "missing_assumed_zero")
                    ),
                    "moq_source": (
                        "supplier"
                        if supplier and supplier.min_order_quantity is not None
                        else ("no_supplier_assumed_zero" if not suppliers else "missing_assumed_zero")
                    ),
                    "shelf_life_source": shelf_life_source,
                    "unit_conversion_fallback": unit_conversion_fallback,
                    "pricing_missing": supplier is None or supplier.cost_per_unit is None,
                },
            )

            explanation["review_required"] = packed["review_required"]
            explanation.setdefault("warnings", []).extend(packed["warnings"])
            explanation.setdefault("assumption_flags", {}).setdefault("warnings", []).extend(packed["warnings"])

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
                "line_total": float(total_quantity_ordered) * (float(supplier.cost_per_unit or 0) if supplier else 0.0),
                "lead_time_days": lead_time,
                "min_order_quantity": float(min_order_quantity),
                "lead_demand": float(decision["lead_demand"]),
                "shelf_demand": float(decision["shelf_demand"]),
                "explanation": explanation,
            }
            
            all_suggestions.append(suggestion)
            
            # Group by supplier
            if supplier_id not in suggestions_by_supplier:
                suggestions_by_supplier[supplier_id] = {
                    "supplier_id": supplier_id,
                    "supplier_name": supplier_name,
                    "items": [],
                    "total_cost": 0,
                }
            
            item_cost = float(total_quantity_ordered) * (float(supplier.cost_per_unit or 0) if supplier else 0.0)
            suggestions_by_supplier[supplier_id]["items"].append(suggestion)
            suggestions_by_supplier[supplier_id]["total_cost"] += item_cost
        
        return {
            "suggestions": list(suggestions_by_supplier.values()),
            "all_items": all_suggestions,
            "last_eod_run_date": str(resolved_cached_run_date) if resolved_cached_run_date else None,
            "horizon_days": horizon_days,
            **forecast_state,
        }


    @staticmethod
    def _resolve_stock_watch_threshold(
        *,
        safety_stock: Union[Decimal, float, int, None],
        reorder_point: Union[Decimal, float, int, None],
    ) -> tuple[Optional[float], Optional[str], Optional[str]]:
        safety_stock_value = float(safety_stock or 0)
        reorder_point_value = float(reorder_point or 0)

        if safety_stock_value > 0:
            return safety_stock_value, "safety_stock", "Safety buffer"
        if reorder_point_value > 0:
            return reorder_point_value, "reorder_point", "Reorder point"
        return None, None, None

    @staticmethod
    def _classify_stock_watch_status(
        *,
        current_stock: float,
        threshold_available: bool,
        watch_threshold: Optional[float],
    ) -> str:
        if current_stock <= 0:
            return "critical"
        if not threshold_available or watch_threshold is None or watch_threshold <= 0:
            return "unavailable"
        if current_stock <= watch_threshold:
            return "low"
        if current_stock <= watch_threshold * 1.5:
            return "warning"
        return "ok"

    async def get_ingredients_with_stock_levels(self) -> list:
        """
        Get all ingredients with current stock levels and forecast-backed stock-watch thresholds.
        """
        from app.core.logging import logger
        from app.repositories.restaurants_repo import RestaurantRepository
        from app.services.reorder_forecast_engine import ReorderForecastEngine

        restaurant_repo = RestaurantRepository(self.db, self.restaurant_id)
        reorder_engine = ReorderForecastEngine(
            self.db,
            self.restaurant_id,
            self.subscription_tier,
        )

        ingredients = await self.ingredient_repo.get_all(limit=1000)
        if not ingredients:
            return []

        ingredient_ids = [ingredient.ingredient_id for ingredient in ingredients]
        supplier_rows = await self.ingredient_supplier_repo.get_by_ingredient_ids(ingredient_ids)
        suppliers_by_ingredient: Dict[int, List[Any]] = {}
        for supplier_row in supplier_rows:
            suppliers_by_ingredient.setdefault(supplier_row.ingredient_id, []).append(supplier_row)

        restaurant = await restaurant_repo.get_by_id(self.restaurant_id)
        last_eod_run_date = getattr(restaurant, "last_eod_run_date", None) if restaurant else None
        horizon_days = max(int(getattr(restaurant, "forecast_length", None) or 30), 1)
        resolved_cached_run_date = await self._resolve_cached_forecast_run_date(last_eod_run_date)
        forecast_message: Optional[str] = None
        ingredient_forecast: Dict[int, Dict[str, Any]] = {}

        if resolved_cached_run_date is None:
            forecast_message = "No finalized EOD forecast is available for the stock watch yet."
        else:
            ledger = await self._get_last_eod_ledger(resolved_cached_run_date)
            if not ledger or not getattr(ledger, "finalized", False):
                forecast_message = (
                    "The latest EOD forecast has not finalized yet, so stock-watch thresholds are unavailable."
                )
            else:
                ingredient_forecast = await self._load_cached_ingredient_forecast(
                    horizon_days=horizon_days,
                    ledger_finished_at=getattr(ledger, "finished_at", None),
                    forecast_run_date=resolved_cached_run_date,
                )
                if not ingredient_forecast:
                    forecast_message = (
                        "The latest finalized EOD forecast did not contain reusable ingredient breakdowns for the stock watch."
                    )

        result = []
        today = date.today()

        for ing in ingredients:
            inventory = await self.inventory_repo.get_inventory_by_ingredient(ing.ingredient_id)
            current_stock = float(getattr(inventory, "quantity_on_hand", 0) or 0)
            unit = getattr(inventory, "unit", None) or getattr(ing, "unit", None) or "unit"
            suppliers = suppliers_by_ingredient.get(ing.ingredient_id, [])

            supplier = None
            if suppliers:
                supplier_selection = await reorder_engine.choose_supplier_option(suppliers, as_of_date=date.today())
                supplier = supplier_selection["supplier"] if supplier_selection else None

            lead_time = getattr(supplier, "lead_time_days", 0) or 0
            min_order_quantity = Decimal(
                str(getattr(supplier, "min_order_quantity", 0) or 0)
            ).quantize(Decimal("0.000001"))

            if inventory and getattr(inventory, "shelf_life_days", None) is not None:
                shelf_life = inventory.shelf_life_days
            elif supplier and getattr(supplier, "shelf_life_days", None) is not None:
                shelf_life = supplier.shelf_life_days
            elif not suppliers:
                shelf_life = horizon_days
            else:
                shelf_life = 0

            decision = None
            threshold_message = forecast_message
            forecast_context = ingredient_forecast.get(ing.ingredient_id, {})
            daily_forecast = forecast_context.get("daily_breakdown") or []
            forecast_unit = forecast_context.get("unit") or unit

            if daily_forecast:
                try:
                    decision = await reorder_engine.build_reorder_decision(
                        ingredient_id=ing.ingredient_id,
                        unit=forecast_unit,
                        lead_time=lead_time,
                        daily_forecast=daily_forecast,
                        supplier=supplier,
                        as_of_date=today,
                        shelf_life_days=shelf_life,
                        current_stock=Decimal(str(current_stock)).quantize(Decimal("0.000001")),
                        current_unit=unit,
                        moq=min_order_quantity,
                        manage_alerts=False,
                    )
                    threshold_message = None
                except ValueError as exc:
                    logger.warning(
                        "[STOCK_WATCH] Unable to compute threshold ingredient=%s error=%s",
                        ing.ingredient_id,
                        exc,
                    )
                    threshold_message = f"Policy data is incomplete for this ingredient: {exc}"
                except Exception:
                    logger.exception(
                        "[STOCK_WATCH] Unexpected failure computing threshold ingredient=%s",
                        ing.ingredient_id,
                    )
                    threshold_message = "The stock watch could not calculate a threshold for this ingredient."
            elif threshold_message is None:
                threshold_message = "No finalized forecast breakdown is available for this ingredient yet."

            reorder_point = float(decision.get("reorder_point") or 0) if decision else 0.0
            safety_stock = float(decision.get("safety_stock") or 0) if decision else 0.0
            watch_threshold, watch_threshold_kind, watch_threshold_label = self._resolve_stock_watch_threshold(
                safety_stock=safety_stock,
                reorder_point=reorder_point,
            )
            threshold_available = bool(watch_threshold is not None and watch_threshold > 0)

            status = self._classify_stock_watch_status(
                current_stock=current_stock,
                threshold_available=threshold_available,
                watch_threshold=watch_threshold,
            )

            if not threshold_available and threshold_message is None:
                threshold_message = (
                    "This ingredient does not yet have a computed safety buffer or reorder point."
                )

            result.append({
                "ingredient_id": ing.ingredient_id,
                "ingredient_name": ing.name,
                "current_stock": current_stock,
                "unit": unit,
                "reorder_point": reorder_point,
                "safety_stock": safety_stock,
                "watch_threshold": watch_threshold,
                "watch_threshold_kind": watch_threshold_kind,
                "watch_threshold_label": watch_threshold_label,
                "threshold_available": threshold_available,
                "threshold_message": threshold_message,
                "status": status,
                "supplier_count": len(suppliers),
                "abc_class": ing.abc_class or "C",
                "forecast_run_date": resolved_cached_run_date,
            })

        status_order = {"critical": 0, "low": 1, "warning": 2, "unavailable": 3, "ok": 4}
        result.sort(key=lambda x: (status_order.get(x["status"], 4), x["ingredient_name"]))

        return result

    async def create_purchase_orders_from_suggestions(
        self, 
        suggestions: list, 
        notes: str = None
    ) -> list:
        """
        Create purchase orders from generated suggestions.
        Groups items by supplier and creates one PO per supplier with status='cart'.
        
        Args:
            suggestions: List of suggestion items (can be flat list or grouped by supplier)
            notes: Optional notes to add to all created POs
        
        Returns:
            List of created order IDs
        """
        from collections import defaultdict
        
        # Handle both flat list and grouped format
        items_by_supplier = defaultdict(list)
        supplier_identity: dict[str, dict[str, Any]] = {}

        def resolve_group_key(item: dict) -> str:
            supplier_id = item.get("supplier_id")
            if supplier_id is None:
                return "unspecified"
            return f"supplier:{supplier_id}"
        
        for item in suggestions:
            # If it's a grouped supplier object with 'items' array
            if "items" in item and isinstance(item["items"], list):
                for sub_item in item["items"]:
                    group_key = resolve_group_key(sub_item)
                    items_by_supplier[group_key].append(sub_item)
                    supplier_identity[group_key] = {
                        "supplier_id": sub_item.get("supplier_id"),
                        "supplier_name": sub_item.get("supplier_name") or self.UNSPECIFIED_SUPPLIER_NAME,
                    }
            else:
                # Flat item
                group_key = resolve_group_key(item)
                items_by_supplier[group_key].append(item)
                supplier_identity[group_key] = {
                    "supplier_id": item.get("supplier_id"),
                    "supplier_name": item.get("supplier_name") or self.UNSPECIFIED_SUPPLIER_NAME,
                }
        
        created_orders = []
        
        for group_key, items in items_by_supplier.items():
            if not items:
                continue
            supplier_id = supplier_identity.get(group_key, {}).get("supplier_id")
            
            delivery_dates = [(date.fromisoformat(item["expected_delivery_date"]) if isinstance(item.get("expected_delivery_date"), str) else item.get("expected_delivery_date")) for item in items]
            known_dates = [day for day in delivery_dates if day is not None]
            expected_delivery = max(known_dates) if known_dates else None
            
            # Prepare items for create_purchase_order
            po_items = []
            for item in items:
                po_items.append({
                    "ingredient_id": item["ingredient_id"],
                    "ingredient_supplier_id": item.get("ingredient_supplier_id"),
                    "quantity_ordered": item["quantity_to_order"],
                    "pack_quantity": item.get("pack_quantity"),
                    "pack_count": item.get("packs_to_order"),
                    "unit": item.get("unit", "unit"),
                    "unit_price": item.get("unit_price", 0),
                })

            review_context = build_purchase_order_review_context(
                source_type="suggestion",
                explanation_items=[build_purchase_order_explanation_item(item) for item in items],
            )
            
            # Create the PO
            result = await self.purchase_order_service.create_purchase_order(
                supplier_id=supplier_id,
                expected_delivery_date=expected_delivery,
                items=po_items,
                notes=notes,
                review_context=review_context,
            )
            
            created_orders.append(result)
        
        return created_orders

    def __init__(self, db: AsyncSession, restaurant_id: int, subscription_tier: str, employee_id: int):
        self.db = db
        self.restaurant_id = restaurant_id
        self.subscription_tier = subscription_tier
        self.employee_id = employee_id
        self.inventory_repo = InventoryRepository(db, restaurant_id)
        self.supplier_repo = SupplierRepository(db, restaurant_id)
        self.ingredient_supplier_repo = IngredientSupplierRepository(db, restaurant_id)
        self.ingredient_repo = IngredientRepository(db, restaurant_id)
        self.purchase_order_service = PurchaseOrderService(db, restaurant_id, subscription_tier, employee_id)
        self.ingredient_forecast_breakdown_repo = IngredientForecastBreakdownRepository(db, restaurant_id)
        self.forecast_run_ledger_repo = ForecastRunLedgerRepository(db, restaurant_id)
        self.forecast_repo = ForecastRepository(db, restaurant_id)

    @staticmethod
    def _serialize_forecast_timestamp(value: Optional[Union[datetime, date]]) -> Optional[str]:
        if value is None:
            return None
        if isinstance(value, datetime):
            return value.isoformat()
        return datetime.combine(value, datetime.min.time()).isoformat()

    @staticmethod
    def _is_forecast_stale(
        *,
        preferred_run_date: Optional[date],
        authoritative_run_date: Optional[date],
    ) -> bool:
        return (
            preferred_run_date is not None
            and authoritative_run_date is not None
            and authoritative_run_date < preferred_run_date
        )

    @staticmethod
    def _build_forecast_state(
        *,
        forecast_source: str,
        forecast_source_type: str,
        forecast_run_date: Optional[date] = None,
        forecast_generated_at: Optional[str],
        forecast_reused: bool,
        forecast_stale: bool,
        forecast_status: str,
        forecast_status_message: Optional[str],
        forecast_confidence_score: Optional[float] = None,
        forecast_version: Optional[int] = None,
    ) -> Dict[str, Any]:
        return build_forecast_contract(
            forecast_source=forecast_source,
            forecast_source_type=forecast_source_type,
            forecast_run_date=forecast_run_date,
            forecast_generated_at=forecast_generated_at,
            forecast_reused=forecast_reused,
            forecast_stale=forecast_stale,
            forecast_status=forecast_status,
            forecast_status_message=forecast_status_message,
            forecast_confidence_score=forecast_confidence_score,
            forecast_version=forecast_version,
        )

    async def _get_forecast_batch_metadata(self, run_date: Optional[date]) -> Dict[str, Optional[float | int]]:
        if run_date is None:
            return {
                "forecast_confidence_score": None,
                "forecast_version": None,
            }

        ledger = await self.forecast_run_ledger_repo.get_one_by({"run_date": run_date})
        snapshot = getattr(ledger, "result_snapshot", None)
        if isinstance(snapshot, dict) and snapshot.get("version") == 1:
            stored = restore(snapshot)
            self.forecast_history_quality = {**stored.get("history_quality", {}), "review_required": bool(stored.get("history_quality", {}).get("review_required") or stored.get("material_plan", {}).get("review_required"))}
            menus = stored.get("menus", {})
            scores = [float(menu["confidence_score"]) for menu in menus.values() if menu.get("confidence_score") is not None]
            versions = [menu.get("forecast_version", 1) for menu in menus.values()]
            return {"forecast_confidence_score": sum(scores) / len(scores) if scores else None,
                    "forecast_version": max(versions) if versions else None}
        start_dt = datetime.combine(run_date, datetime.min.time())
        end_dt = datetime.combine(run_date, datetime.max.time())
        forecasts = await self.forecast_repo.get_forecasts_created_between(start_dt, end_dt)
        if not forecasts:
            return {
                "forecast_confidence_score": None,
                "forecast_version": None,
            }

        confidence_scores = [
            float(forecast.confidence_score)
            for forecast in forecasts
            if getattr(forecast, "confidence_score", None) is not None
        ]
        version_candidates = [
            int(forecast.forecast_version)
            for forecast in forecasts
            if getattr(forecast, "forecast_version", None) is not None
        ]

        return {
            "forecast_confidence_score": round(sum(confidence_scores) / len(confidence_scores), 2)
            if confidence_scores
            else None,
            "forecast_version": max(version_candidates) if version_candidates else None,
        }

    async def _get_last_eod_ledger(self, run_date: Optional[date]):
        if run_date is None:
            return None
        return await self.forecast_run_ledger_repo.get_one_by({"run_date": run_date})

    async def _resolve_cached_forecast_run_date(self, preferred_run_date: Optional[date]) -> Optional[date]:
        if preferred_run_date is not None:
            ledger = await self._get_last_eod_ledger(preferred_run_date)
            if ledger and getattr(ledger, "finalized", False):
                return preferred_run_date

        latest_finalized = await self.forecast_run_ledger_repo.get_latest_finalized()
        if latest_finalized and getattr(latest_finalized, "finalized", False):
            return getattr(latest_finalized, "run_date", None)

        return preferred_run_date

    async def _load_cached_ingredient_forecast(
        self,
        *,
        horizon_days: int,
        ledger_finished_at: Optional[datetime],
        forecast_run_date: Optional[date],
    ) -> Dict[int, Dict[str, Any]]:
        ledger = await self.forecast_run_ledger_repo.get_one_by({"run_date": forecast_run_date})
        snapshot = getattr(ledger, "result_snapshot", None)
        if isinstance(snapshot, dict) and snapshot.get("version") == 1:
            stored = restore(snapshot)
            self.forecast_history_quality = {**stored.get("history_quality", {}), "review_required": bool(stored.get("history_quality", {}).get("review_required") or stored.get("material_plan", {}).get("review_required"))}
            decoded = stored["aggregated"]
            today = getattr(self, "planning_date", None) or date.today()
            cutoff = today + timedelta(days=horizon_days)
            return {item_id: {**payload, "daily_breakdown": [(day, qty) for day, qty in payload["daily_breakdown"] if today <= day < cutoff]}
                    for item_id, payload in decoded.items()}
        self.forecast_history_quality = {"review_required": True, "warnings": ["Legacy forecast lacks a canonical snapshot; regenerate before ordering"]}
        today = date.today()
        end_date = today + timedelta(days=horizon_days)
        breakdowns = await self.ingredient_forecast_breakdown_repo.get_latest_by_date_range_before(
            today,
            end_date,
            created_at_cutoff=ledger_finished_at,
            forecast_run_date=forecast_run_date,
        )

        if not breakdowns:
            return {}

        ingredient_forecast: Dict[int, Dict[str, Any]] = {}
        inventory_units: Dict[int, str] = {}
        ingredient_units: Dict[int, str] = {}

        for breakdown in breakdowns:
            ingredient_id = breakdown.ingredient_id
            if ingredient_id not in inventory_units and ingredient_id not in ingredient_units:
                inventory = await self.inventory_repo.get_inventory_by_ingredient(ingredient_id)
                if inventory and getattr(inventory, "unit", None):
                    inventory_units[ingredient_id] = inventory.unit
                else:
                    ingredient = await self.ingredient_repo.get_by_id(ingredient_id)
                    ingredient_units[ingredient_id] = getattr(ingredient, "unit", "unit")

            ingredient = await self.ingredient_repo.get_by_id(ingredient_id)
            unit = ingredient.unit if ingredient else ingredient_units.get(ingredient_id) or "unit"
            ingredient_forecast.setdefault(
                ingredient_id,
                {
                    "daily_breakdown": [],
                    "unit": unit,
                    "forecast_run_date": forecast_run_date,
                },
            )
            ingredient_forecast[ingredient_id]["daily_breakdown"].append(
                (breakdown.forecast_date, float(breakdown.quantity or 0))
            )

        for forecast in ingredient_forecast.values():
            forecast["daily_breakdown"].sort(key=lambda item: item[0])

        return ingredient_forecast

    async def get_last_eod_date(self) -> dict:
        from app.repositories.restaurants_repo import RestaurantRepository
        restaurant = await RestaurantRepository(self.db, self.restaurant_id).get_by_id(self.restaurant_id)
        last_eod = await self._resolve_cached_forecast_run_date(getattr(restaurant, "last_eod_run_date", None))
        return {"last_eod_run_date": str(last_eod) if last_eod else None}
