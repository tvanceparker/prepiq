"""Pure EOD status, trust and operator-guidance formatting."""

from datetime import date
from typing import Any, Dict, List
from app.services.forecasting.contract import build_forecast_contract
from app.services.forecasting.snapshot import restore


def build_run_status(ledger, *, is_historical: bool = False) -> tuple[str, str]:
    errors = getattr(ledger, "errors", None) or []
    run_label = "Historical EOD run" if is_historical else "EOD"

    if getattr(ledger, "running", False) and not getattr(ledger, "finalized", False):
        return "processing", f"{run_label} is currently running."
    if getattr(ledger, "finalized", False) and errors:
        return (
            "partial",
            f"{run_label} finalized with warnings and requires manual review.",
        )
    if getattr(ledger, "finalized", False):
        return "success", f"{run_label} finalized successfully."
    return "failed", f"{run_label} did not finalize successfully."


def build_forecast_summary(
    run_date: date,
    forecast_ledger,
    *,
    is_historical: bool = False,
) -> Dict[str, Any]:
    forecast_generated_at = (
        getattr(forecast_ledger, "finished_at", None) if forecast_ledger else None
    )

    if not forecast_ledger or not getattr(forecast_ledger, "finalized", False):
        return build_forecast_contract(
            forecast_source="cached",
            forecast_source_type="eod",
            forecast_run_date=run_date,
            forecast_generated_at=forecast_generated_at,
            forecast_reused=True,
            forecast_stale=False,
            forecast_status="failed",
            forecast_status_message=(
                "No finalized forecast is available for this historical EOD run."
                if is_historical
                else "No finalized forecast is available for this EOD run."
            ),
        )

    errors = getattr(forecast_ledger, "errors", None) or []
    snapshot = getattr(forecast_ledger, "result_snapshot", None)
    saved = restore(snapshot) if isinstance(snapshot, dict) else {}
    quality = saved.get("history_quality", {})
    plan_review = saved.get("material_plan", {}).get("review_required", False)
    if (
        errors
        or quality.get("review_required")
        or plan_review
        or not isinstance(snapshot, dict)
    ):
        summary = build_forecast_contract(
            forecast_source="cached",
            forecast_source_type="eod",
            forecast_run_date=run_date,
            forecast_generated_at=forecast_generated_at,
            forecast_reused=True,
            forecast_stale=False,
            forecast_status="degraded",
            forecast_status_message=(
                "The forecast finalized with warnings for this historical EOD run."
                if is_historical
                else "The forecast finalized with warnings for this EOD run."
            ),
        )
        if is_historical:
            summary["forecast_usage_action"] = "review"
            summary["forecast_usage_message"] = (
                "This forecast belongs to the selected historical business date and completed with warnings. "
                "Review downstream outputs in that context before using them in a live workflow."
            )
        return summary

    summary = build_forecast_contract(
        forecast_source="cached",
        forecast_source_type="eod",
        forecast_run_date=run_date,
        forecast_generated_at=forecast_generated_at,
        forecast_reused=True,
        forecast_stale=False,
        forecast_status="ready",
        forecast_status_message=(
            "Using the finalized forecast for this historical EOD run."
            if is_historical
            else "Using the finalized forecast for this EOD run."
        ),
    )
    if is_historical:
        summary["forecast_usage_action"] = "review"
        summary["forecast_usage_message"] = (
            "This finalized EOD forecast is trustworthy for the selected historical business date. "
            "Review downstream outputs in that business-date context before acting on them today."
        )
    return summary


def build_downstream_actions(
    *,
    ledger,
    run_status: str,
    forecast_summary: Dict[str, Any],
    discrepancy_count: int,
    is_historical: bool = False,
) -> Dict[str, str]:
    if run_status == "processing":
        return {
            "forecast_action": "block",
            "reorder_action": "block",
            "purchase_orders_action": "block",
            "message": (
                "This historical EOD run is still in progress. Wait for completion before trusting downstream outputs."
                if is_historical
                else "This EOD run is still in progress. Wait for completion before trusting downstream outputs."
            ),
        }

    if run_status == "failed":
        return {
            "forecast_action": "block",
            "reorder_action": "block",
            "purchase_orders_action": "block",
            "message": (
                "This historical EOD run did not finalize. Do not trust its forecast, reorder, or purchase-order outputs yet."
                if is_historical
                else "This EOD run did not finalize. Do not trust downstream forecast, reorder, or purchase-order outputs yet."
            ),
        }

    forecast_action = str(forecast_summary.get("forecast_usage_action") or "block")
    reorder_completed = bool(getattr(ledger, "reorder_completed", False))
    po_written = bool(getattr(ledger, "po_written", False))

    if not reorder_completed or forecast_action == "block":
        reorder_action = "block"
    elif (
        run_status == "partial" or forecast_action == "review" or discrepancy_count > 0
    ):
        reorder_action = "review"
    else:
        reorder_action = "allow"

    if not po_written or reorder_action == "block":
        purchase_orders_action = "block"
    elif run_status == "partial" or reorder_action == "review":
        purchase_orders_action = "review"
    else:
        purchase_orders_action = "allow"

    if is_historical and "block" not in {
        forecast_action,
        reorder_action,
        purchase_orders_action,
    }:
        forecast_action = "review"
        reorder_action = "review"
        if purchase_orders_action == "allow":
            purchase_orders_action = "review"
        message = "Historical downstream outputs are available for review. Use them to validate or repair that business date before reusing them in a live workflow."
    elif "block" in {forecast_action, reorder_action, purchase_orders_action}:
        message = "At least one downstream output is blocked pending rerun or repair."
    elif "review" in {forecast_action, reorder_action, purchase_orders_action}:
        message = "Downstream outputs are available, but they require manual review before operators act on them."
    else:
        message = "Forecast, reorder, and purchase-order outputs are safe to use."

    return {
        "forecast_action": forecast_action,
        "reorder_action": reorder_action,
        "purchase_orders_action": purchase_orders_action,
        "message": message,
    }


def build_operator_guidance(
    *,
    run_status: str,
    forecast_summary: Dict[str, Any],
    errors: List[Dict[str, Any]],
    discrepancy_count: int,
    purchase_order_suggestion_count: int,
    purchase_orders_created: int,
    is_historical: bool = False,
) -> Dict[str, Any]:
    steps: List[str] = []
    seen_steps = set()

    def add_step(step: str) -> None:
        if step not in seen_steps:
            steps.append(step)
            seen_steps.add(step)

    error_stages = {
        str(error.get("stage") or "").strip().lower()
        for error in errors
        if isinstance(error, dict)
    }
    error_messages = " ".join(
        str(error.get("message") or "") for error in errors if isinstance(error, dict)
    ).lower()

    if run_status == "processing":
        headline = (
            "Historical EOD run is still running."
            if is_historical
            else "EOD is still running."
        )
        add_step(
            "Wait for the current run to finish before trusting new EOD, reorder, or purchasing outputs."
        )
        return {"headline": headline, "steps": steps}

    if run_status == "partial":
        headline = (
            "Manual review is required before trusting this historical run."
            if is_historical
            else "Manual review is required before trusting every downstream output."
        )
    elif run_status == "failed":
        headline = (
            "This historical EOD run did not complete successfully."
            if is_historical
            else "This EOD run did not complete successfully."
        )
    elif is_historical:
        headline = "Historical outputs are available, but they should be reviewed in the context of that business date."
    elif (
        discrepancy_count > 0
        or purchase_orders_created > 0
        or purchase_order_suggestion_count > 0
    ):
        headline = (
            "The run finished, but there is follow-up work before you close the loop."
        )
    else:
        headline = "This EOD run is ready to use."

    if is_historical:
        add_step(
            "Treat this run as a historical record for the selected business date. Review reorder suggestions and draft purchase orders before reusing them in today's workflow."
        )

    if discrepancy_count > 0:
        if discrepancy_count == 1:
            add_step(
                "Open Inventory Review and resolve the remaining inventory shortfall from this run."
            )
        else:
            add_step(
                f"Open Inventory Review and resolve the {discrepancy_count} remaining inventory shortfalls from this run."
            )

    if {
        "validation",
        "sales_deducted",
        "sales_ingest",
        "sales",
    } & error_stages or "no sales data" in error_messages:
        add_step(
            "Upload or correct sales data before rerunning EOD or trusting forecast-driven outputs."
        )

    if {"po_write", "po_written"} & error_stages:
        add_step(
            "Review supplier setup and purchase-order creation errors before rerunning the PO stage."
        )

    forecast_status = str(forecast_summary.get("forecast_status") or "")
    if forecast_status in {"failed", "degraded"}:
        add_step(
            "Treat forecast-driven reorder and purchasing outputs as provisional until forecast review is complete."
        )
    elif forecast_status == "stale":
        add_step(
            "Review forecast freshness before using reorder and purchasing outputs for a new trading day."
        )

    if purchase_orders_created > 0:
        if purchase_orders_created == 1:
            add_step(
                "Review the historical draft purchase order before submitting, cancelling, or recreating it for today."
                if is_historical
                else "Review the draft purchase order before submission."
            )
        else:
            add_step(
                f"Review the {purchase_orders_created} historical draft purchase orders before submitting, cancelling, or recreating them for today."
                if is_historical
                else f"Review the {purchase_orders_created} draft purchase orders before submission."
            )
    elif purchase_order_suggestion_count > 0:
        if purchase_order_suggestion_count == 1:
            add_step(
                "Review the historical reorder suggestion before deciding whether to recreate a draft purchase order for today."
                if is_historical
                else "Review the reorder suggestion and decide whether to create a draft purchase order."
            )
        else:
            add_step(
                (
                    f"Review the {purchase_order_suggestion_count} historical reorder suggestions before deciding which draft purchase orders to recreate for today."
                )
                if is_historical
                else f"Review the {purchase_order_suggestion_count} reorder suggestions and decide which draft purchase orders to create."
            )

    if not steps:
        if run_status == "success":
            add_step(
                "No immediate repair work is required. Keep this run as the reconciled record for that business date."
                if is_historical
                else "No immediate repair work is required. You can use this EOD output as the current source of truth."
            )
        elif run_status == "failed":
            add_step(
                "Review the recorded errors, correct the blocking issue, and rerun EOD when the inputs are ready."
            )
        else:
            add_step(
                "Review the recorded warnings before treating the run as complete."
            )

    return {
        "headline": headline,
        "steps": steps,
    }
