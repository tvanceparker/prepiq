from app.services.alerts.operator_copy import normalize_alert, build_operator_copy
from app.services.alerts.operator_copy import normalize_severity, format_quantity
import pytest
from enum import Enum


def test_normalize_alert_replaces_inventory_message_with_operator_description():
    normalized = normalize_alert(
        {
            "alert_type": "Inventory:DeductionFailed",
            "message": "Inventory deduction failed for olive oil.",
            "severity": "critical",
            "meta": {
                "ingredient_name": "Olive Oil",
                "required_quantity": 132,
                "available_quantity": 96,
                "unit": "oz",
            },
        }
    )

    assert normalized["severity"] == "urgent"
    assert normalized["title"] == "Inventory shortfall: Olive Oil"
    assert normalized["action_label"] == "Review inventory"
    assert normalized["description"] == (
        "Olive Oil needed 132 oz, but only 96 oz was available. "
        "Review inventory and confirm the counted stock."
    )
    assert normalized["message"] == normalized["description"]


def test_build_operator_copy_for_low_stock_uses_inventory_context():
    copy = build_operator_copy(
        {
            "alert_type": "LowStock",
            "message": "Low stock alert: 'Tomatoes' stock is at 4 which is below the reorder point (12).",
            "meta": {
                "ingredient_name": "Tomatoes",
                "current_stock": 4,
                "reorder_point": 12,
            },
        }
    )

    assert copy == {
        "title": "Low stock warning",
        "action_label": "Review reorder",
        "description": "Tomatoes is at 4, below the reorder point of 12. Review reorder suggestions before the shortage reaches service impact.",
    }


def test_build_operator_copy_preserves_unknown_alert_message():
    copy = build_operator_copy(
        {
            "alert_type": "Custom:SystemAlert",
            "message": "Background sync failed on worker 3.",
            "meta": {},
        }
    )

    assert copy == {
        "title": "Custom Systemalert",
        "action_label": "Review details",
        "description": "Background sync failed on worker 3.",
    }


@pytest.mark.parametrize(
    "source,expected",
    [
        (None, "info"),
        (" INFO ", "info"),
        ("warning", "warning"),
        ("urgent", "urgent"),
        ("high", "urgent"),
        ("critical", "urgent"),
        ("unrecognized", "warning"),
    ],
)
def test_severity_vocabulary(source, expected):
    assert normalize_severity(source) == expected
    assert normalize_severity(Enum("Severity", {"VALUE": "high"}).VALUE) == "urgent"


@pytest.mark.parametrize(
    "value,expected",
    [
        (2, "2"),
        (1.235, "1.24"),
        (None, None),
        ("bad", None),
        (float("nan"), None),
        (float("inf"), None),
    ],
)
def test_quantity_copy_omits_nonfinite_or_malformed_values(value, expected):
    assert format_quantity(value) == expected


@pytest.mark.parametrize(
    "kind,meta",
    [
        ("Inventory:DeductionFailed", {}),
        ("LowStock", {}),
        ("DataQuality:MissingChannel", {}),
        ("DataQuality:NullOrZeroQuantity", {}),
        ("DataQuality:QuantityOutlier", {"menu_item_name": "Burger"}),
        ("MissingSalesData", {}),
        ("prep_incomplete", {"batch_recipe_name": "Salsa"}),
        ("prep_incomplete", {"batch_recipe_id": 12}),
        ("prep_incomplete", {}),
        ("Other", []),
    ],
)
def test_supported_copy_and_fallback_are_nonempty_and_do_not_mutate_sources(kind, meta):
    source = {"alert_type": kind, "meta": meta}
    normalized = normalize_alert(source)
    assert (
        normalized["title"] and normalized["description"] and normalized["action_label"]
    )
    assert normalized["message"] == normalized["description"]
    assert "message" not in source and "severity" not in source
    assert normalize_alert({}) == {}
