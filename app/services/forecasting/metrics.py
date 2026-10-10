from typing import Dict, List, Optional
import numpy as np


def mape(predicted: int, actual: int) -> float:
    """
    Calculates MAPE (Mean Absolute Percentage Error) for a single forecast.
    - Returns 0.0 if actual is 0 and predicted is also 0 (perfect prediction).
    - Returns 100.0 if actual is 0 and predicted > 0 (maximum possible error).
    """
    if actual == 0:
        return 0.0 if predicted == 0 else 100.0
    return abs(predicted - actual) / abs(actual) * 100


def derive_confidence_score(
    metrics: Optional[Dict[str, Optional[float]]],
) -> Optional[float]:
    if not metrics:
        return None

    components: List[float] = []

    mape_value = metrics.get("mape")
    if mape_value is not None and not np.isnan(mape_value):
        components.append(max(0.0, min(1.0, 1 - float(mape_value))))

    r2_value = metrics.get("r2")
    if r2_value is not None and not np.isnan(r2_value):
        normalized_r2 = float(r2_value)
        if normalized_r2 < 0:
            normalized_r2 = (normalized_r2 + 1.0) / 2.0
        components.append(max(0.0, min(1.0, normalized_r2)))

    if not components:
        return None

    return round(sum(components) / len(components), 3)
