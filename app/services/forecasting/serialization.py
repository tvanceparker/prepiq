"""Forecast strategy metadata representation, distinct from lossless run snapshots."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, Optional
import math
import numpy as np


def json_safe_value(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): json_safe_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [json_safe_value(item) for item in value]
    if isinstance(value, tuple):
        return [json_safe_value(item) for item in value]
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        value = float(value)
    if isinstance(value, float):
        if math.isnan(value) or not math.isfinite(value):
            return None
        return round(value, 6)
    return value


def serialize_forecast_strategy_metadata(
    strategy_metadata: Optional[Dict[str, Any]],
    confidence_score: Optional[float],
) -> Optional[Dict[str, Any]]:
    if not strategy_metadata and confidence_score is None:
        return None

    serialized = json_safe_value(strategy_metadata or {})
    if not isinstance(serialized, dict):
        serialized = {}
    if confidence_score is not None:
        serialized["confidence_score"] = json_safe_value(confidence_score)
    return serialized or None


def build_persisted_forecast_strategy(forecast: Any) -> Dict[str, Any]:
    strategy = {}
    raw_metadata = getattr(forecast, "model_metadata", None)
    if isinstance(raw_metadata, dict):
        strategy.update(raw_metadata)

    model_type_used = getattr(forecast, "model_type_used", None)
    if model_type_used:
        strategy.setdefault("model_type_used", model_type_used)

    model_source = getattr(forecast, "model_source", None)
    if model_source:
        strategy.setdefault("model_source", model_source)

    confidence_score = getattr(forecast, "confidence_score", None)
    if confidence_score is not None:
        strategy["confidence_score"] = float(confidence_score)

    return strategy
