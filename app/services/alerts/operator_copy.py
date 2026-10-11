"""Pure formatting of the existing operator-facing alert contract."""

import enum
import math
from typing import Optional, Dict

_SEVERITY_MAP = {"high": "urgent", "critical": "urgent"}
_SEVERITY_ALLOWED = {"info", "warning", "urgent"}


def normalize_severity(severity: Optional[object]) -> str:
    if severity is None:
        return "info"
    if isinstance(severity, enum.Enum):
        value = str(severity.value)
    else:
        value = str(severity)
    normalized = value.strip().lower()
    if normalized in _SEVERITY_ALLOWED:
        return normalized
    if normalized in _SEVERITY_MAP:
        return _SEVERITY_MAP[normalized]
    return "warning"


def normalize_alert(alert: Dict[str, object]) -> Dict[str, object]:
    if not alert:
        return alert
    alert = dict(alert)
    alert["severity"] = normalize_severity(alert.get("severity"))
    operator_copy = build_operator_copy(alert)
    alert.update(operator_copy)
    if operator_copy.get("description"):
        alert["message"] = operator_copy["description"]
    return alert


def humanize_alert_type(alert_type: str) -> str:
    cleaned = alert_type.replace(":", " ").replace("_", " ")
    return " ".join(part for part in cleaned.split() if part).title()


def format_quantity(value: object) -> Optional[str]:
    try:
        numeric = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if not math.isfinite(numeric):
        return None
    if numeric.is_integer():
        return str(int(numeric))
    return f"{numeric:.2f}".rstrip("0").rstrip(".")


def build_operator_copy(alert: Dict[str, object]) -> Dict[str, str]:
    alert_type = str(alert.get("alert_type") or "")
    meta = alert.get("meta") or {}
    meta = meta if isinstance(meta, dict) else {}
    raw_message = str(alert.get("message") or "").strip()

    if alert_type == "Inventory:DeductionFailed":
        item_name = (
            meta.get("ingredient_name")
            or meta.get("item_name")
            or meta.get("batch_recipe_name")
            or "inventory item"
        )
        required_quantity = format_quantity(meta.get("required_quantity"))
        available_quantity = format_quantity(
            meta.get("current_quantity_on_hand", meta.get("available_quantity"))
        )
        unit = str(meta.get("unit") or "").strip()
        quantity_suffix = f" {unit}" if unit else ""

        if required_quantity is not None and available_quantity is not None:
            description = (
                f"{item_name} needed {required_quantity}{quantity_suffix}, but only "
                f"{available_quantity}{quantity_suffix} was available. Review inventory and confirm the counted stock."
            )
        else:
            description = f"{item_name} could not be deducted from inventory. Review the item and confirm the counted stock."

        return {
            "title": f"Inventory shortfall: {item_name}",
            "action_label": "Review inventory",
            "description": description,
        }

    if alert_type == "DataQuality:MissingChannel":
        return {
            "title": "Missing sales channel",
            "action_label": "Set channel",
            "description": "A sale is missing its sales channel. Set the channel so reporting, forecasting, and channel mix stay trustworthy.",
        }

    if alert_type == "DataQuality:NullOrZeroQuantity":
        item_name = meta.get("menu_item_name") or "sale"
        return {
            "title": "Zero or missing quantity",
            "action_label": "Correct quantity",
            "description": f"A recorded {item_name} sale has a zero or missing quantity. Correct it before trusting sales totals or rerunning EOD.",
        }

    if alert_type == "DataQuality:QuantityOutlier":
        item_name = meta.get("menu_item_name") or "sale"
        return {
            "title": "Quantity looks unusual",
            "action_label": "Review quantity",
            "description": f"A recorded {item_name} sale looks unusual compared with recent activity. Review it before relying on forecast accuracy or demand analysis.",
        }

    if alert_type == "LowStock":
        item_name = meta.get("ingredient_name") or "An inventory item"
        current_stock = format_quantity(meta.get("current_stock"))
        reorder_point = format_quantity(meta.get("reorder_point"))
        if current_stock is not None and reorder_point is not None:
            description = f"{item_name} is at {current_stock}, below the reorder point of {reorder_point}. Review reorder suggestions before the shortage reaches service impact."
        else:
            description = f"{item_name} is below its reorder point. Review reorder suggestions before the shortage reaches service impact."
        return {
            "title": "Low stock warning",
            "action_label": "Review reorder",
            "description": description,
        }

    if alert_type == "MissingSalesData":
        return {
            "title": "Missing sales data",
            "action_label": "Upload sales",
            "description": "No sales data was found for this run. Upload or sync sales before rerunning EOD. Forecast, reorder, and purchasing outputs stay review-only until sales are restored.",
        }

    if alert_type == "prep_incomplete":
        batch_recipe_name = meta.get("batch_recipe_name")
        batch_recipe_id = meta.get("batch_recipe_id")
        if batch_recipe_name:
            description = f"Prep for {batch_recipe_name} was not marked complete. Confirm the prep outcome before trusting close-of-day usage and reorder outputs."
        elif batch_recipe_id is not None:
            description = f"A scheduled prep task for batch recipe {batch_recipe_id} was not marked complete. Confirm the prep outcome before trusting close-of-day usage and reorder outputs."
        else:
            description = "A scheduled prep task was not marked complete. Confirm prep status before trusting close-of-day usage and reorder outputs."
        return {
            "title": "Prep not completed",
            "action_label": "Review prep",
            "description": description,
        }

    return {
        "title": humanize_alert_type(alert_type),
        "action_label": "Review details",
        "description": raw_message or "Review this alert for more details.",
    }
