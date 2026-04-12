from __future__ import annotations

from typing import Any

import pandas as pd


def _safe(value: Any) -> float | None:
    try:
        if pd.isna(value):
            return None
        return round(float(value), 8)
    except Exception:
        return None


def model_diagnostics(
    predictions: pd.DataFrame,
    *,
    prediction_col: str = "prediction",
    target_col: str = "target",
    regime_col: str | None = None,
    feature_importance: dict[str, float] | None = None,
    buckets: int = 10,
) -> dict[str, Any]:
    frame = predictions.copy().dropna(subset=[prediction_col])
    if target_col in frame.columns:
        frame["residual"] = frame[target_col] - frame[prediction_col]
    else:
        frame["residual"] = pd.NA
    calibration = []
    if target_col in frame.columns and len(frame) > 0:
        labels = pd.qcut(frame[prediction_col].rank(method="first"), min(buckets, len(frame)), labels=False, duplicates="drop")
        frame["_bucket"] = labels
        calibration = (
            frame.groupby("_bucket")
            .agg(prediction_mean=(prediction_col, "mean"), target_mean=(target_col, "mean"), count=(prediction_col, "size"))
            .reset_index()
            .to_dict("records")
        )
    regime = []
    if regime_col and regime_col in frame.columns and target_col in frame.columns:
        regime = (
            frame.groupby(regime_col)
            .agg(prediction_mean=(prediction_col, "mean"), target_mean=(target_col, "mean"), residual_std=("residual", "std"))
            .reset_index()
            .to_dict("records")
        )
    importance = sorted((feature_importance or {}).items(), key=lambda item: abs(float(item[1])), reverse=True)
    return {
        "prediction_distribution": {
            "mean": _safe(frame[prediction_col].mean()),
            "std": _safe(frame[prediction_col].std()),
            "min": _safe(frame[prediction_col].min()),
            "max": _safe(frame[prediction_col].max()),
        },
        "residual_analysis": {
            "mean": _safe(frame["residual"].mean()),
            "std": _safe(frame["residual"].std()),
            "mae": _safe(frame["residual"].abs().mean()),
        },
        "calibration": [{k: _safe(v) if k != "count" else int(v) for k, v in row.items()} for row in calibration],
        "feature_importance": [{"feature": key, "importance": _safe(value)} for key, value in importance],
        "regime_sliced_performance": [{k: _safe(v) if k != regime_col else v for k, v in row.items()} for row in regime],
    }
