"""H2O model training from an observable calendar_v1 frame; no database/session dependency."""

from typing import List
import numpy as np
import pandas as pd
import h2o
from h2o.estimators import H2OGradientBoostingEstimator
from app.core.logging import logger
from app.services.forecasting.features import (
    CALENDAR_FEATURES,
    NUMERIC_FEATURES,
    FEATURE_VERSION,
    calendar_features,
)
from app.services.forecasting.model_store import save_model


def train_calendar_model(feature_df, *, restaurant_id, menu_item_id, as_of_date):
    MIN_ROWS_FOR_H2O = 20
    if len(feature_df) < MIN_ROWS_FOR_H2O:
        logger.warning(
            "Insufficient data to train H2O model for menu_item %s: %s rows < %s",
            menu_item_id,
            len(feature_df),
            MIN_ROWS_FOR_H2O,
        )
        return None, {"mape": None, "r2": None}

    feature_df["date"] = pd.to_datetime(feature_df["date"])
    feature_df = feature_df.sort_values("date").reset_index(drop=True)
    feature_df[list(CALENDAR_FEATURES)] = calendar_features(feature_df["date"])

    split_idx = int(len(feature_df) * 0.8)
    train_df = feature_df.iloc[:split_idx].reset_index(drop=True)
    valid_df = feature_df.iloc[split_idx:].reset_index(drop=True)

    base_features = list(CALENDAR_FEATURES)
    extra_feats: List[str] = []
    X_train = train_df[base_features + extra_feats]
    y_train = train_df["quantity_sold"]
    X_valid = valid_df[base_features + extra_feats]
    y_valid = valid_df["quantity_sold"]

    numeric_features = NUMERIC_FEATURES
    for frame in (X_train, X_valid):
        for column in numeric_features:
            if column in frame.columns:
                frame[column] = pd.to_numeric(frame[column], errors="coerce").fillna(
                    0.0
                )
    y_train = pd.to_numeric(y_train, errors="coerce").fillna(0.0)
    y_valid = pd.to_numeric(y_valid, errors="coerce").fillna(0.0)

    if not h2o.cluster().is_running():
        h2o.init()

    logger.info(
        "[FORECAST] Starting H2O GBM training for menu_item %s train_rows=%s valid_rows=%s",
        menu_item_id,
        len(train_df),
        len(valid_df),
    )

    train_h2o = h2o.H2OFrame(
        pd.concat(
            [X_train.reset_index(drop=True), y_train.reset_index(drop=True)], axis=1
        )
    )
    valid_h2o = h2o.H2OFrame(
        pd.concat(
            [X_valid.reset_index(drop=True), y_valid.reset_index(drop=True)], axis=1
        )
    )

    train_h2o["day_of_week"] = train_h2o["day_of_week"].asfactor()
    valid_h2o["day_of_week"] = valid_h2o["day_of_week"].asfactor()
    for column in numeric_features:
        if column in train_h2o.columns:
            train_h2o[column] = train_h2o[column].asnumeric()
        if column in valid_h2o.columns:
            valid_h2o[column] = valid_h2o[column].asnumeric()
    train_h2o["quantity_sold"] = train_h2o["quantity_sold"].asnumeric()
    valid_h2o["quantity_sold"] = valid_h2o["quantity_sold"].asnumeric()

    model = H2OGradientBoostingEstimator(
        ntrees=100,
        stopping_rounds=5,
        stopping_metric="RMSE",
        stopping_tolerance=0.001,
        seed=42,
    )

    try:
        model.train(
            x=base_features + extra_feats,
            y="quantity_sold",
            training_frame=train_h2o,
            validation_frame=valid_h2o,
        )
    except Exception as exc:  # pragma: no cover
        logger.error(
            "Error training H2O model for menu_item %s: %s",
            menu_item_id,
            exc,
        )
        return None, {"mape": None, "r2": None}

    preds = model.predict(valid_h2o).as_data_frame().values.flatten()
    true_y = valid_h2o["quantity_sold"].as_data_frame().values.flatten()

    if len(preds) != len(true_y):
        raise ValueError(
            f"Prediction shape {preds.shape} != true_y shape {true_y.shape}"
        )

    percentage_errors = (
        np.abs((true_y - preds) / np.where(true_y == 0, np.nan, true_y)) * 100
    )
    mape_metric = float(np.nanmean(percentage_errors))
    r2_metric = float(model.r2(valid=True))

    save_model(
        restaurant_id,
        menu_item_id,
        model,
        trained_through=as_of_date,
        feature_version=FEATURE_VERSION,
    )
    logger.info(
        "[FORECAST] Completed H2O training for menu_item %s mape=%s r2=%s",
        menu_item_id,
        round(mape_metric, 4),
        round(r2_metric, 4),
    )
    return model, {"mape": mape_metric, "r2": r2_metric}
