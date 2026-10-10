from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock

import numpy as np
import pandas as pd
import pytest

from app.services.forecasting import training
from app.services.forecasting.features import CALENDAR_FEATURES


class Column:
    def __init__(self, frame):
        self.frame = frame

    def asfactor(self):
        return self

    def asnumeric(self):
        return self

    def as_data_frame(self):
        return self.frame


class Frame:
    def __init__(self, frame):
        self.frame = frame.copy()
        self.columns = frame.columns

    def __getitem__(self, name):
        return Column(self.frame[[name]])

    def __setitem__(self, name, value):
        self.frame[name] = value.frame[name]


def sales_frame(size=25):
    return pd.DataFrame(
        {
            "date": pd.date_range("2026-04-01", periods=size),
            "quantity_sold": np.arange(size) + 1,
        }
    )


def predictor_boundary(monkeypatch):
    monkeypatch.setattr(
        training.h2o, "cluster", lambda: SimpleNamespace(is_running=lambda: True)
    )
    monkeypatch.setattr(training.h2o, "H2OFrame", Frame)
    model = MagicMock()
    model.r2.return_value = 0.8
    model.predict.side_effect = lambda frame: SimpleNamespace(
        as_data_frame=lambda: frame.frame[["quantity_sold"]]
    )
    monkeypatch.setattr(
        training, "H2OGradientBoostingEstimator", lambda **kwargs: model
    )
    saved = MagicMock()
    monkeypatch.setattr(training, "save_model", saved)
    return model, saved


def test_trainer_uses_chronological_observable_rows_and_shared_predictors(monkeypatch):
    model, saved = predictor_boundary(monkeypatch)
    result, metrics = training.train_calendar_model(
        sales_frame(), restaurant_id=1, menu_item_id=11, as_of_date=date(2026, 4, 25)
    )
    assert result is model and metrics == {"mape": 0.0, "r2": 0.8}
    arguments = model.train.call_args.kwargs
    assert arguments["x"] == list(CALENDAR_FEATURES)
    assert len(arguments["training_frame"].frame) == 20
    assert len(arguments["validation_frame"].frame) == 5
    assert arguments["training_frame"].frame.quantity_sold.tolist() == list(
        range(1, 21)
    )
    assert arguments["validation_frame"].frame.quantity_sold.tolist() == list(
        range(21, 26)
    )
    saved.assert_called_once_with(
        1, 11, model, trained_through=date(2026, 4, 25), feature_version="calendar_v1"
    )


def test_insufficient_history_never_initializes_predictors(monkeypatch):
    initialize = MagicMock(side_effect=AssertionError("Insufficient data cannot train"))
    monkeypatch.setattr(training.h2o, "init", initialize)
    assert training.train_calendar_model(
        sales_frame(19), restaurant_id=1, menu_item_id=11, as_of_date=date(2026, 4, 25)
    ) == (None, {"mape": None, "r2": None})
    initialize.assert_not_called()


def test_training_failure_preserves_fallback_without_persisting_model(monkeypatch):
    model, saved = predictor_boundary(monkeypatch)
    model.train.side_effect = RuntimeError("Predictor unavailable")
    assert training.train_calendar_model(
        sales_frame(), restaurant_id=1, menu_item_id=11, as_of_date=date(2026, 4, 25)
    ) == (None, {"mape": None, "r2": None})
    saved.assert_not_called()


def test_prediction_shape_mismatch_cannot_save_invalid_model(monkeypatch):
    model, saved = predictor_boundary(monkeypatch)
    model.predict.side_effect = lambda frame: SimpleNamespace(
        as_data_frame=lambda: pd.DataFrame({"predict": [1]})
    )
    with pytest.raises(ValueError, match="Prediction shape"):
        training.train_calendar_model(
            sales_frame(),
            restaurant_id=1,
            menu_item_id=11,
            as_of_date=date(2026, 4, 25),
        )
    saved.assert_not_called()
