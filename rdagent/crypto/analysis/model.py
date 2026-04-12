from __future__ import annotations

from typing import Any

import pandas as pd

from rdagent.crypto.analysis.core import model_diagnostics as core_model_diagnostics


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
    regime = predictions[regime_col] if regime_col and regime_col in predictions.columns else None
    report = core_model_diagnostics(
        predictions,
        prediction_column=prediction_col,
        target_column=target_col,
        feature_importance=feature_importance,
        regime=regime,
        calibration_buckets=min(max(buckets, 2), 10),
    )
    summary = report.get("summary", {})
    summary_cards = [
        {"key": "count", "label": "Rows", "value": summary.get("count"), "tone": "neutral"},
        {"key": "pearson", "label": "Pearson", "value": summary.get("pearson"), "tone": "success" if (summary.get("pearson") or 0) > 0 else "warn"},
        {"key": "spearman", "label": "Spearman", "value": summary.get("spearman"), "tone": "success" if (summary.get("spearman") or 0) > 0 else "warn"},
        {"key": "mae", "label": "MAE", "value": report.get("residual_analysis", {}).get("summary", {}).get("mae"), "tone": "neutral"},
    ]
    insights = []
    warnings = []
    next_actions = []
    if (summary.get("pearson") or 0) > 0.2:
        insights.append("Prediction and target move in the same direction with non-trivial linear association.")
    else:
        warnings.append("Prediction-target alignment is weak; calibration and feature stability need attention.")
    if report.get("feature_importance", {}).get("summary", {}).get("feature_count", 0) <= 1:
        warnings.append("Feature attribution is sparse; interpret model diagnostics with care.")
    next_actions.append("Compare validation stability, calibration buckets, and residual structure before promotion.")
    charts = [
        {"key": "prediction_histogram", "title": "Prediction Distribution", "kind": "histogram", "rows": report.get("prediction_distribution", {}).get("histogram", {}).get("counts", [])},
        {"key": "residual_series", "title": "Residual Series", "kind": "series", "rows": report.get("residual_analysis", {}).get("series", [])},
        {"key": "calibration_buckets", "title": "Calibration Buckets", "kind": "bar", "rows": report.get("calibration_buckets", [])},
    ]
    tables = {
        "calibration": {
            "title": "Calibration Table",
            "columns": ["bucket", "count", "prediction_mean", "target_mean", "residual_mean", "mae", "directional_hit_rate"],
            "rows": report.get("calibration_buckets", []),
        },
        "feature_importance": {
            "title": "Feature Importance",
            "columns": ["feature", "importance", "normalized_importance"],
            "rows": report.get("feature_importance", {}).get("rows", []),
        },
    }
    return {
        **report,
        "prediction_distribution": report.get("prediction_distribution", {}).get("summary", {}),
        "residual_analysis": report.get("residual_analysis", {}).get("summary", {}),
        "calibration": report.get("calibration_buckets", []),
        "feature_importance": report.get("feature_importance", {}).get("rows", []),
        "regime_sliced_performance": report.get("regime_sliced_performance", []),
        "summary_cards": summary_cards,
        "charts": charts,
        "tables": tables,
        "insights": insights,
        "warnings": warnings,
        "next_actions": next_actions,
    }
