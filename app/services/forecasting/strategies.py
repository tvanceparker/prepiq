"""Pure demand strategies operating on dated sales frames and future dates."""

from typing import Any, Dict, List, Optional
from datetime import date
import pandas as pd
from app.utils.business_date import sales_day


def select_non_gbm_strategy(
    history_summary: Dict[str, Any],
    *,
    model_source: Optional[str] = None,
    selection_reason: Optional[str] = None,
) -> Dict[str, Any]:
    nonzero_days = int(history_summary.get("nonzero_days") or 0)
    recent_nonzero_days = int(history_summary.get("recent_nonzero_days") or 0)
    intermittent_ratio = float(
        1.0
        if history_summary.get("intermittent_ratio") is None
        else history_summary["intermittent_ratio"]
    )

    if nonzero_days <= 0:
        return {
            "model_type_used": "fallback",
            "model_source": model_source or "cold_start_fallback",
            "selection_reason": selection_reason
            or "No sales history is available, so the forecast falls back to zero-demand output.",
        }

    if intermittent_ratio >= 0.6 or recent_nonzero_days <= 3:
        return {
            "model_type_used": "intermittent",
            "model_source": model_source or "intermittent_profile",
            "selection_reason": selection_reason
            or "Demand is sparse across the lookback window, so the intermittent path is used.",
        }

    return {
        "model_type_used": "baseline",
        "model_source": model_source or "historical_baseline",
        "selection_reason": selection_reason
        or "A usable GBM model is not available, so the baseline history-driven forecast is used.",
    }


def generate_zero_forecast(future_dates: List[date]) -> List[Dict[str, Any]]:
    return [
        {"forecast_date": forecast_date, "predicted_quantity": 0.0}
        for forecast_date in future_dates
    ]


def summarize_sales_history(daily_sales):
    if daily_sales.empty:
        return {
            "history_days": 0,
            "nonzero_days": 0,
            "recent_nonzero_days": 0,
            "intermittent_ratio": 1.0,
            "mean_daily_demand": 0.0,
            "mean_nonzero_demand": 0.0,
            "recent_mean_demand": 0.0,
            "max_daily_demand": 0.0,
            "total_units": 0.0,
            "has_recent_demand": False,
        }

    quantity_series = pd.to_numeric(
        daily_sales["quantity_sold"], errors="coerce"
    ).fillna(0.0)
    nonzero_series = quantity_series[quantity_series > 0]
    recent_series = quantity_series.tail(min(len(quantity_series), 14))
    recent_nonzero_series = recent_series[recent_series > 0]

    history_days = int(len(quantity_series))
    nonzero_days = int(len(nonzero_series))

    return {
        "history_days": history_days,
        "nonzero_days": nonzero_days,
        "recent_nonzero_days": int(len(recent_nonzero_series)),
        "intermittent_ratio": (
            round(1 - (nonzero_days / history_days), 4) if history_days else 1.0
        ),
        "mean_daily_demand": float(quantity_series.mean()) if history_days else 0.0,
        "mean_nonzero_demand": (float(nonzero_series.mean()) if nonzero_days else 0.0),
        "recent_mean_demand": (
            float(recent_series.mean()) if len(recent_series) else 0.0
        ),
        "max_daily_demand": float(quantity_series.max()) if history_days else 0.0,
        "total_units": float(quantity_series.sum()) if history_days else 0.0,
        "has_recent_demand": bool(len(recent_nonzero_series) > 0),
    }


def generate_intermittent_forecast(daily_sales, future_dates):
    if daily_sales.empty:
        return generate_zero_forecast(future_dates)

    quantity_series = pd.to_numeric(
        daily_sales["quantity_sold"], errors="coerce"
    ).fillna(0.0)
    nonzero_series = quantity_series[quantity_series > 0]
    if nonzero_series.empty:
        return generate_zero_forecast(future_dates)

    avg_nonzero_demand = float(nonzero_series.mean())
    avg_interval = float(len(quantity_series)) / float(len(nonzero_series))
    daily_rate = avg_nonzero_demand / max(avg_interval, 1.0)
    occurrence_probability_by_dow = (
        (quantity_series > 0).groupby(quantity_series.index.dayofweek).mean().to_dict()
    )
    size_by_dow = (
        nonzero_series.groupby(nonzero_series.index.dayofweek).mean().to_dict()
    )
    default_occurrence_probability = float(len(nonzero_series)) / float(
        len(quantity_series)
    )
    cap_quantity = max(float(nonzero_series.iloc[-1]), avg_nonzero_demand * 1.5)

    intermittent_result: List[Dict[str, Any]] = []
    for forecast_date in future_dates:
        day_of_week = pd.Timestamp(forecast_date).dayofweek
        occurrence_probability = float(
            occurrence_probability_by_dow.get(
                day_of_week,
                default_occurrence_probability,
            )
        )
        mean_size = float(size_by_dow.get(day_of_week, avg_nonzero_demand))
        prediction = (occurrence_probability * mean_size * 0.6) + (daily_rate * 0.4)
        intermittent_result.append(
            {
                "forecast_date": forecast_date,
                "predicted_quantity": max(0.0, min(prediction, cap_quantity)),
            }
        )

    return intermittent_result


def prepare_sales_dataframe(sales_history, as_of_date=None):
    if not sales_history:
        return pd.DataFrame(columns=["quantity_sold"])

    records = [
        {
            "sale_timestamp": sales_day(row),
            "quantity_sold": getattr(row, "quantity_sold", row.quantity_sold),
        }
        for row in sales_history
    ]

    df = pd.DataFrame(records)
    df["sale_date"] = pd.to_datetime(df["sale_timestamp"]).dt.date
    df = df.groupby("sale_date")["quantity_sold"].sum().sort_index()
    df.index = pd.to_datetime(df.index)
    df = df.reindex(
        pd.date_range(df.index.min(), as_of_date or df.index.max(), freq="D"),
        fill_value=0,
    )
    return df.to_frame()


def generate_baseline_forecast(daily_sales, future_dates):
    if daily_sales.empty:
        return generate_zero_forecast(future_dates)

    quantity_series = pd.to_numeric(
        daily_sales["quantity_sold"], errors="coerce"
    ).fillna(0.0)
    weekday_means = (
        quantity_series.groupby(quantity_series.index.dayofweek).mean().to_dict()
    )
    last_14_mean = float(quantity_series.tail(min(len(quantity_series), 14)).mean())
    last_7_mean = float(quantity_series.tail(min(len(quantity_series), 7)).mean())
    recent_mean = (last_7_mean * 0.6) + (last_14_mean * 0.4)

    baseline_result: List[Dict[str, Any]] = []
    for forecast_date in future_dates:
        day_of_week = pd.Timestamp(forecast_date).dayofweek
        weekday_mean = float(weekday_means.get(day_of_week, recent_mean))
        prediction = max(0.0, (weekday_mean * 0.65) + (recent_mean * 0.35))
        baseline_result.append(
            {
                "forecast_date": forecast_date,
                "predicted_quantity": prediction,
            }
        )

    return baseline_result
