"""Safety helpers for the explicitly live demo-only HTTP smoke; no database IO."""

import pytest
from scripts.exercise_rolling_demo import (
    ALLOWED_RESTAURANT,
    SmokeFailure,
    enrolled_full_demo,
    safe_failure,
)


def test_live_write_enrollment_never_accepts_customer_ids_basic_or_duplicate_entries():
    assert ALLOWED_RESTAURANT == 9
    for entries in [
        [{"restaurant_id": 1, "tier": "full"}],
        [{"restaurant_id": 9, "tier": "basic"}],
        [{"restaurant_id": 9, "tier": "full"}, {"restaurant_id": 9, "tier": "full"}],
    ]:
        with pytest.raises(SmokeFailure):
            enrolled_full_demo({"tenants": entries})
    proof = {
        "restaurant_id": 9,
        "tier": "full",
        "token": "private-proof",
        "password": "private-password",
    }
    assert (
        enrolled_full_demo({"tenants": [proof, {"restaurant_id": 10, "tier": "basic"}]})
        is proof
    )


def test_failure_summary_keeps_validation_location_but_discards_submitted_credentials():
    secret = "private-password-sentinel"
    error = {
        "detail": [
            {
                "loc": ["body", "password"],
                "type": "value_error",
                "input": secret,
                "msg": secret,
            }
        ]
    }
    summary = safe_failure(body=error)
    assert summary["validation"] == [
        {"loc": ["body", "password"], "type": "value_error"}
    ]
    assert secret not in str(summary)
    assert secret not in str(safe_failure(RuntimeError(secret)))


def test_database_failure_summary_reports_only_code_and_column_not_sql_parameters():
    class DatabaseFailure(Exception):
        pass

    error = DatabaseFailure("Internal SQL parameters include a private credential")
    error.orig = Exception(
        1048, "Column 'login_code' cannot be null; ignored extra details"
    )
    summary = safe_failure(error)
    assert summary == {
        "error_type": "DatabaseFailure",
        "database_error_code": 1048,
        "column": "login_code",
    }
    assert "credential" not in str(summary)
