from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pandas as pd
import pytest

from app.services.forecasting.features import (
    calendar_features,
    compatible_predictors,
    CALENDAR_FEATURES,
)
from app.services.forecasting.metrics import derive_confidence_score
from app.services.forecasting.snapshot import encode, restore
from app.services.forecasting import model_store


class Predictor:
    def predict(self, frame):
        return [1] * len(frame)


def test_calendar_schema_has_identical_training_and_future_features():
    dates = [date(2024, 2, 29), date(2026, 12, 31), date(2027, 1, 1)]
    training = calendar_features(pd.Series(pd.to_datetime(dates)))
    inference = calendar_features(dates)
    pd.testing.assert_frame_equal(training, inference)
    assert list(training.columns) == list(CALENDAR_FEATURES)
    assert training.to_dict("records") == [
        {"day_of_week": 3, "day": 29, "month": 2, "year": 2024},
        {"day_of_week": 3, "day": 31, "month": 12, "year": 2026},
        {"day_of_week": 4, "day": 1, "month": 1, "year": 2027},
    ]


@pytest.mark.parametrize(
    "names,expected",
    [
        ([], True),
        (list(CALENDAR_FEATURES) + ["quantity_sold"], True),
        (["day_of_week", "lag_1"], False),
        (["prev_error_percentage"], False),
        (["temperature"], False),
    ],
)
def test_models_reject_unavailable_future_predictors(names, expected):
    assert (
        compatible_predictors(SimpleNamespace(_model_json={"output": {"names": names}}))
        is expected
    )


@pytest.mark.parametrize(
    "metrics,expected",
    [
        (None, None),
        ({}, None),
        ({"mape": float("nan")}, None),
        ({"mape": 0.2, "r2": 0.8}, 0.8),
        ({"r2": -0.5}, 0.25),
        ({"mape": 3, "r2": 4}, 0.5),
    ],
)
def test_confidence_handles_missing_and_out_of_range_metrics(metrics, expected):
    assert derive_confidence_score(metrics) == expected


def test_frozen_snapshot_preserves_decimal_dates_and_item_identity():
    payload = {
        "version": 1,
        "menus": {},
        "aggregated": {
            101: {
                "unit": "kg",
                "daily_breakdown": [(date(2026, 5, 1), Decimal("0.123456"))],
            }
        },
    }
    assert restore(encode(payload)) == payload


def test_model_store_is_scoped_and_rejects_future_or_legacy_artifacts(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(model_store, "BASE_MODEL_DIR", tmp_path)
    day = date(2026, 5, 1)
    model_store.save_model(
        1, 11, Predictor(), trained_through=day, feature_version="calendar_v1"
    )
    assert isinstance(
        model_store.load_model(1, 11, as_of_date=day, feature_version="calendar_v1"),
        Predictor,
    )
    assert (
        model_store.load_model(2, 11, as_of_date=day, feature_version="calendar_v1")
        is None
    )
    assert (
        model_store.load_model(1, 12, as_of_date=day, feature_version="calendar_v1")
        is None
    )
    assert (
        model_store.load_model(
            1, 11, as_of_date=date(2026, 4, 30), feature_version="calendar_v1"
        )
        is None
    )
    assert (
        model_store.load_model(1, 11, as_of_date=day, feature_version="obsolete")
        is None
    )
    model_store.save_model(
        1, 11, "mape", trained_through=day, feature_version="calendar_v1"
    )
    assert (
        model_store.load_model(1, 11, as_of_date=day, feature_version="calendar_v1")
        is None
    )
    model_store.get_model_path(1, 11).with_name(
        "menu_item_11_manifest.json"
    ).write_text("{")
    assert (
        model_store.load_model(1, 11, as_of_date=day, feature_version="calendar_v1")
        is None
    )


@pytest.mark.parametrize(
    "history,expected",
    [
        ({"nonzero_days": 0}, "fallback"),
        (
            {"nonzero_days": 10, "recent_nonzero_days": 10, "intermittent_ratio": 0.0},
            "baseline",
        ),
        (
            {"nonzero_days": 10, "recent_nonzero_days": 10, "intermittent_ratio": 0.1},
            "baseline",
        ),
        (
            {"nonzero_days": 4, "recent_nonzero_days": 4, "intermittent_ratio": 0.7},
            "intermittent",
        ),
        (
            {"nonzero_days": 4, "recent_nonzero_days": 3, "intermittent_ratio": 0.1},
            "intermittent",
        ),
    ],
)
def test_strategy_selection_preserves_measured_zero_intermittency(history, expected):
    from app.services.forecasting.strategies import select_non_gbm_strategy

    assert select_non_gbm_strategy(history)["model_type_used"] == expected


def test_material_statistics_never_import_predictor_setup():
    import subprocess
    import sys

    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; from app.services.inventory.statistics_service import InventoryStatsService; "
            'assert "h2o" not in sys.modules; '
            'assert "app.services.forecasting.pipeline" not in sys.modules',
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr


def test_metadata_is_json_safe_and_keeps_persisted_strategy_defaults():
    import json
    import numpy as np
    from app.services.forecasting.serialization import (
        serialize_forecast_strategy_metadata,
        build_persisted_forecast_strategy,
    )

    result = serialize_forecast_strategy_metadata(
        {
            "values": (np.int64(3), np.float64(0.5), float("inf")),
            "date": date(2026, 5, 1),
            "amount": Decimal("0.123456"),
        },
        0.8,
    )
    assert json.loads(json.dumps(result, allow_nan=False)) == {
        "values": [3, 0.5, None],
        "date": "2026-05-01",
        "amount": 0.123456,
        "confidence_score": 0.8,
    }
    assert serialize_forecast_strategy_metadata(None, None) is None
    restored = build_persisted_forecast_strategy(
        SimpleNamespace(
            model_metadata={"model_source": "frozen"},
            model_type_used="baseline",
            model_source="old_source",
            confidence_score=Decimal("0.8"),
        )
    )
    assert restored == {
        "model_source": "frozen",
        "model_type_used": "baseline",
        "confidence_score": 0.8,
    }


def test_zero_and_intermittent_strategy_outputs_remain_nonnegative():
    from app.services.forecasting.strategies import (
        generate_zero_forecast,
        generate_intermittent_forecast,
    )

    dates = [date(2026, 5, 1), date(2026, 5, 2)]
    zero = [{"forecast_date": day, "predicted_quantity": 0.0} for day in dates]
    assert generate_zero_forecast(dates) == zero
    assert (
        generate_intermittent_forecast(pd.DataFrame(columns=["quantity_sold"]), dates)
        == zero
    )
    frame = pd.DataFrame(
        {"quantity_sold": [0, 0, 0]}, index=pd.date_range("2026-04-01", periods=3)
    )
    assert generate_intermittent_forecast(frame, dates) == zero
    frame = pd.DataFrame(
        {"quantity_sold": [3, 0, 0]}, index=pd.date_range("2026-04-01", periods=3)
    )
    result = generate_intermittent_forecast(frame, dates)
    assert [r["forecast_date"] for r in result] == dates
    assert all(0 < r["predicted_quantity"] <= 4.5 for r in result)
