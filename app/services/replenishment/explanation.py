"""Explain a completed decision without querying or changing inventory."""

from decimal import Decimal
from typing import Any, Dict, Optional
from app.services.replenishment.values import to_float, to_decimal, normalize_date_value


def build_policy_summary(
    *,
    decision: Dict[str, Any],
    supplier_name: str,
    inventory_unit: Optional[str],
    supplier_unit: str,
    packs_to_order: int,
    total_quantity_ordered: Decimal,
) -> str:
    policy_type = decision.get("policy_type")
    current_unit = decision["current_unit"] or inventory_unit or supplier_unit
    if policy_type == "fresh_perishable":
        summary = (
            f"Fresh-perishable ordering uses a shelf-life-capped window of {decision.get('usable_window_days') or 0} day(s). "
            f"Forecast use {decision.get('forecast_use') or Decimal('0.00')} plus small reserve {decision.get('policy_buffer_quantity') or Decimal('0.00')} "
            f"sets target stock {decision['reorder_target']}. Inventory position {decision.get('inventory_position') or Decimal('0.00')} "
            f"produced raw order {decision['raw_order_quantity']}; spoilage cap, stock-position cap, and max-stock safeguards reduced the spoilage-safe quantity to {decision.get('policy_safe_quantity') or Decimal('0.00')}. "
            f"Final pre-pack quantity is {decision['final_quantity']} {current_unit}, then {packs_to_order} pack(s) from {supplier_name} total {total_quantity_ordered} {supplier_unit}."
        )
        if decision.get("moq_review_required"):
            summary += (
                " Configured MOQ exceeds the waste-safe cap and should be reviewed."
            )
        if to_decimal(total_quantity_ordered) > to_decimal(
            decision.get("policy_safe_quantity")
        ) and to_decimal(total_quantity_ordered) > to_decimal(
            decision.get("final_quantity")
        ):
            summary += " Pack rounding pushes the ordered quantity above the spoilage-safe quantity."
        return summary

    if policy_type == "stable_stocked":
        comparison = "is at or below" if decision.get("should_reorder") else "is above"
        return (
            f"Stable-stocked ordering uses reorder point {decision['reorder_point']} from lead-time demand {decision['lead_demand']} plus safety stock {decision['safety_stock']}. "
            f"The protection window target is {decision['reorder_target']} over {decision.get('coverage_days') or decision.get('protection_window_days') or 0} day(s). "
            f"Inventory position {decision.get('inventory_position') or Decimal('0.00')} {comparison} the reorder point, so the final pre-pack quantity is {decision['final_quantity']} {current_unit}, then {packs_to_order} pack(s) from {supplier_name}."
        )

    if policy_type == "recipe_dependent":
        summary = (
            f"Recipe-dependent ordering uses forecast-owned ingredient net requirement {decision.get('net_requirement_quantity') or Decimal('0.00')} "
            f"over {decision.get('coverage_days') or decision.get('protection_window_days') or 0} day(s). "
            f"Dependency mode {str(decision.get('recipe_dependency_mode') or 'unknown').replace('_', ' ')} adds guard {decision.get('policy_buffer_quantity') or Decimal('0.00')}, "
            f"setting target stock {decision['reorder_target']}. Inventory position {decision.get('inventory_position') or Decimal('0.00')} "
            f"produced policy-safe quantity {decision.get('policy_safe_quantity') or Decimal('0.00')}. Final pre-pack quantity is {decision['final_quantity']} {current_unit}, "
            f"then {packs_to_order} pack(s) from {supplier_name} total {total_quantity_ordered} {supplier_unit}."
        )
        if to_decimal(decision.get("final_quantity")) > to_decimal(
            decision.get("policy_safe_quantity")
        ):
            summary += " Configured MOQ increased the pre-pack quantity above the recipe policy-safe quantity."
        return summary

    if policy_type == "intermittent_low_turn":
        summary = (
            f"Intermittent low-turn ordering uses next sparse event {decision['reorder_point']} with sparse guard {decision.get('policy_buffer_quantity') or Decimal('0.00')}, "
            f"setting target stock {decision['reorder_target']}. Inventory position {decision.get('inventory_position') or Decimal('0.00')} "
            f"produced sparse policy-safe quantity {decision.get('policy_safe_quantity') or Decimal('0.00')}. Final pre-pack quantity is {decision['final_quantity']} {current_unit}, "
            f"then {packs_to_order} pack(s) from {supplier_name} total {total_quantity_ordered} {supplier_unit}."
        )
        if decision.get("moq_review_required"):
            summary += " Configured MOQ materially exceeds the sparse policy-safe quantity and should be reviewed."
        if to_decimal(total_quantity_ordered) > to_decimal(
            decision.get("policy_safe_quantity")
        ) and to_decimal(total_quantity_ordered) > to_decimal(
            decision.get("final_quantity")
        ):
            summary += " Pack rounding pushes the ordered quantity further above the sparse policy-safe quantity."
        return summary

    reorder_method = str(decision.get("reorder_method") or "policy").replace("_", " ")
    demand_source = str(decision.get("demand_source") or "forecast").replace("_", " ")
    return (
        f"Suggested because stock {decision['current_stock']} {current_unit} is below reorder point {decision['reorder_point']}. "
        f"Raw reorder {decision['raw_order_quantity']} became {decision['final_quantity']} after {reorder_method} on {demand_source} demand, then {packs_to_order} packs from {supplier_name}."
    )


def build_explanation_payload(
    *,
    decision: Dict[str, Any],
    supplier_selection: Dict[str, Any],
    supplier_name: str,
    inventory_unit: Optional[str],
    supplier_unit: str,
    converted_quantity_needed: Decimal,
    pack_size: int,
    quantity_per_pack_item: Decimal,
    packs_to_order: int,
    total_quantity_ordered: Decimal,
    assumption_flags: Dict[str, Any],
) -> Dict[str, Any]:
    quantity_per_pack = (
        Decimal(str(pack_size or 1)) * quantity_per_pack_item
    ).quantize(Decimal("0.000001"))
    warning_list = list(decision.get("cadence_warnings") or [])
    warning_list.extend(decision.get("assumption_warnings") or [])
    warning_list.extend(decision.get("policy_review_warnings") or [])
    if (
        decision.get("policy_type") == "fresh_perishable"
        and to_decimal(total_quantity_ordered)
        > to_decimal(decision.get("policy_safe_quantity"))
        and to_decimal(total_quantity_ordered)
        > to_decimal(decision.get("final_quantity"))
    ):
        warning_list.append("pack rounding exceeds spoilage-safe quantity")
    if (
        decision.get("policy_type") == "intermittent_low_turn"
        and to_decimal(total_quantity_ordered)
        > to_decimal(decision.get("policy_safe_quantity"))
        and to_decimal(total_quantity_ordered)
        > to_decimal(decision.get("final_quantity"))
    ):
        warning_list.append("pack rounding exceeds sparse policy-safe quantity")
    next_delivery = normalize_date_value(decision.get("next_delivery_date"))
    cadence_summary = ""
    if decision.get("protection_window_days"):
        cadence_summary = (
            f" Coverage protects {decision.get('coverage_days') or decision.get('protection_window_days')} day(s)"
            f" with next delivery on {next_delivery.isoformat() if next_delivery else 'unscheduled'}"
            f" and {str(decision.get('order_schedule_type') or 'ad_hoc').replace('_', ' ')} cadence."
        )
    shelf_life_cap_summary = ""
    if decision.get("coverage_capped_by_shelf_life"):
        shelf_life_cap_summary = (
            " Coverage was capped by shelf life before sizing the order."
        )
    usable_stock_summary = ""
    usable_until = normalize_date_value(decision.get("usable_until_date"))
    projected_waste_quantity = to_float(
        decision.get(
            "projected_waste_quantity", decision.get("excluded_expiring_stock")
        )
    )
    if projected_waste_quantity:
        if decision.get("fefo_applied"):
            usable_stock_summary = (
                f" {projected_waste_quantity:.2f} stock is projected to expire before it can be consumed by "
                f"{usable_until.isoformat() if usable_until else 'the demand window'} when FEFO lot consumption is applied"
                "."
            )
        else:
            usable_stock_summary = (
                f" {projected_waste_quantity:.2f} stock was excluded because it expires before "
                f"{usable_until.isoformat() if usable_until else 'the replenishment window'}"
                "."
            )
    summary = build_policy_summary(
        decision=decision,
        supplier_name=supplier_name,
        inventory_unit=inventory_unit,
        supplier_unit=supplier_unit,
        packs_to_order=packs_to_order,
        total_quantity_ordered=total_quantity_ordered,
    )
    summary = (
        f"{summary}{cadence_summary}{shelf_life_cap_summary}{usable_stock_summary}"
    )

    return {
        "summary": summary,
        "why_reorder": {
            "current_stock": to_float(decision["current_stock"]),
            "total_stock": to_float(decision.get("total_stock")),
            "excluded_expiring_stock": to_float(
                decision.get("excluded_expiring_stock")
            ),
            "projected_waste_quantity": projected_waste_quantity,
            "usable_until_date": normalize_date_value(
                decision.get("usable_until_date")
            ),
            "fefo_applied": bool(decision.get("fefo_applied")),
            "current_unit": decision["current_unit"] or inventory_unit or supplier_unit,
            "reorder_point": to_float(decision["reorder_point"]),
            "lead_demand": to_float(decision["lead_demand"]),
            "shelf_demand": to_float(decision["shelf_demand"]),
            "safety_stock": to_float(decision["safety_stock"]),
            "reorder_target": to_float(decision["reorder_target"]),
            "max_target_stock": to_float(decision.get("max_target_stock")),
            "effective_lead_days": decision.get("effective_lead_days"),
            "coverage_days": decision.get("coverage_days"),
            "protection_window_days": decision.get("protection_window_days"),
        },
        "quantity_factors": {
            "raw_order_quantity": to_float(decision["raw_order_quantity"]),
            "buffered_quantity": to_float(decision["buffered_quantity"]),
            "policy_safe_quantity": to_float(decision.get("policy_safe_quantity")),
            "max_order_cap": to_float(decision.get("max_order_cap")),
            "final_quantity_before_pack_rounding": to_float(decision["final_quantity"]),
            "converted_quantity_needed": to_float(converted_quantity_needed),
            "pack_size": int(pack_size or 1),
            "quantity_per_pack_item": to_float(quantity_per_pack_item),
            "quantity_per_pack": to_float(quantity_per_pack),
            "packs_to_order": int(packs_to_order),
            "total_quantity_ordered": to_float(total_quantity_ordered),
            "inventory_unit": inventory_unit,
            "supplier_unit": supplier_unit,
        },
        "policy_factors": {
            "service_level_z": to_float(decision["service_level_z"]),
            "target_service_level": to_float(decision.get("target_service_level")),
            "service_level_source": decision.get("service_level_source"),
            "demand_source": decision.get("demand_source"),
            "reorder_method": decision.get("reorder_method"),
            "policy_type": decision.get("policy_type"),
            "policy_assignment_mode": decision.get("policy_assignment_mode"),
            "policy_buffer_quantity": to_float(decision.get("policy_buffer_quantity")),
            "abc_class": decision["abc_class"],
            "abc_multiplier": to_float(decision["abc_multiplier"]),
            "moq": to_float(decision["moq"]),
            "moq_floor": to_float(decision["moq_floor"]),
            "max_allowed": to_float(decision["max_allowed"]),
        },
        "supplier_factors": {
            "selected_supplier": supplier_name,
            "selection_rule": supplier_selection["reason_code"],
            "preferred_supplier_available": supplier_selection[
                "preferred_supplier_available"
            ],
            "selected_supplier_priority": supplier_selection[
                "selected_supplier_priority"
            ],
            "selected_supplier_preferred": supplier_selection[
                "selected_supplier_preferred"
            ],
            "pricing_available": supplier_selection["pricing_available"],
            "order_schedule_type": decision.get("order_schedule_type"),
            "review_period_days": decision.get("review_period_days"),
            "allowed_order_days": decision.get("allowed_order_days") or [],
            "allowed_delivery_days": decision.get("allowed_delivery_days") or [],
            "next_order_date": normalize_date_value(decision.get("next_order_date")),
            "next_delivery_date": normalize_date_value(
                decision.get("next_delivery_date")
            ),
            "cadence_source": decision.get("cadence_source"),
            "cadence_confidence_score": decision.get("cadence_confidence_score"),
        },
        "assumption_flags": {
            **assumption_flags,
            "abc_defaulted": decision["abc_defaulted"],
            "policy_inferred": decision.get("policy_inferred", False),
            "coverage_capped_by_shelf_life": decision.get(
                "coverage_capped_by_shelf_life", False
            ),
            "service_level_source": decision.get("service_level_source"),
            "usable_stock_applied": decision.get("usable_until_date") is not None,
            "inventory_source": decision.get("inventory_source")
            or assumption_flags.get("inventory_source"),
            "inventory_conversion_fallback": decision.get(
                "inventory_conversion_fallback", False
            ),
            "review_required": decision.get("review_required", False),
            "cadence_warnings": warning_list,
        },
    }
