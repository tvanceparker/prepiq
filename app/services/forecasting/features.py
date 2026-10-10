"""calendar_v1 predictors available at both training and forecast origin."""

import pandas as pd

FEATURE_VERSION = "calendar_v1"
CALENDAR_FEATURES = ("day_of_week", "day", "month", "year")
NUMERIC_FEATURES = ("day", "month", "year")


def calendar_features(dates) -> pd.DataFrame:
    dates = pd.Series(pd.to_datetime(list(dates)))
    return pd.DataFrame(
        {
            "day_of_week": dates.dt.dayofweek,
            "day": dates.dt.day,
            "month": dates.dt.month,
            "year": dates.dt.year,
        }
    )


def compatible_predictors(model) -> bool:
    names = getattr(model, "_model_json", {}).get("output", {}).get("names", [])
    return not names or not (set(names) - set(CALENDAR_FEATURES) - {"quantity_sold"})
