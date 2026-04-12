from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from rdagent.crypto.analysis.core import factor_diagnostics as core_factor_diagnostics


def _safe(value: Any) -> float | None:
    try:
        if pd.isna(value):
            return None
        return round(float(value), 8)
    except Exception:
        return None


def factor_diagnostics(
    factor: pd.Series | pd.DataFrame,
    forward_returns: pd.Series | pd.DataFrame,
    *,
    factor_col: str = "factor",
    return_col: str = "return",
    quantiles: int = 5,
    rolling_window: int = 20,
) -> dict[str, Any]:
    factor_frame = factor.to_frame(name=factor_col) if isinstance(factor, pd.Series) else factor.copy()
    return_frame = forward_returns.to_frame(name=return_col) if isinstance(forward_returns, pd.Series) else forward_returns.copy()
    merged = factor_frame.join(return_frame, how="inner")
    report = core_factor_diagnostics(
        merged,
        factor_columns=[factor_col] if factor_col in merged.columns else None,
        target_column=return_col if return_col in merged.columns else None,
        quantiles=quantiles,
        rolling_window=max(2, min(rolling_window, 10)),
    )
    primary = report["factor_reports"][0] if report.get("factor_reports") else {}
    summary_cards = [
        {"key": "factor_count", "label": "Factor Count", "value": report["summary"].get("factor_count", 0), "tone": "neutral"},
        {"key": "mean_ic", "label": "Mean IC", "value": report["summary"].get("mean_ic"), "tone": "success" if (report["summary"].get("mean_ic") or 0) > 0 else "warn"},
        {"key": "mean_rank_ic", "label": "Mean RankIC", "value": report["summary"].get("mean_rank_ic"), "tone": "success" if (report["summary"].get("mean_rank_ic") or 0) > 0 else "warn"},
        {"key": "turnover", "label": "Turnover", "value": primary.get("turnover", {}).get("mean"), "tone": "neutral"},
    ]
    insights: list[str] = []
    warnings: list[str] = []
    next_actions: list[str] = []
    mean_rank_ic = report["summary"].get("mean_rank_ic") or 0
    if mean_rank_ic > 0.03:
        insights.append("Cross-sectional ordering is positive enough to warrant deeper factor review.")
    else:
        warnings.append("Average RankIC is weak; signal separation may be fragile.")
    turnover_mean = primary.get("turnover", {}).get("mean") or 0
    if turnover_mean > 0.35:
        warnings.append("Turnover is high and may erode net edge after realistic costs.")
        next_actions.append("Inspect holding-period proxy or reduce signal refresh frequency.")
    else:
        next_actions.append("Compare this factor against neighboring candidates on RankIC, turnover, and stability.")
    charts = [
        {"key": "ic_series", "title": "IC Series", "kind": "series", "rows": primary.get("ic", {}).get("series", [])},
        {"key": "rank_ic_series", "title": "RankIC Series", "kind": "series", "rows": primary.get("rank_ic", {}).get("series", [])},
        {"key": "quantile_returns", "title": "Quantile Return Spread", "kind": "bar", "rows": primary.get("quantile_returns", {}).get("by_quantile", [])},
    ]
    tables = {
        "factor_reports": {
            "title": "Factor Report Table",
            "columns": ["factor", "mean_ic", "mean_rank_ic", "turnover_mean", "holding_period_proxy", "stability_score"],
            "rows": [
                {
                    "factor": item.get("factor"),
                    "mean_ic": item.get("ic", {}).get("summary", {}).get("mean"),
                    "mean_rank_ic": item.get("rank_ic", {}).get("summary", {}).get("mean"),
                    "turnover_mean": item.get("turnover", {}).get("mean"),
                    "holding_period_proxy": item.get("holding_period_proxy"),
                    "stability_score": item.get("stability", {}).get("score"),
                }
                for item in report.get("factor_reports", [])
            ],
        }
    }
    return {
        **report,
        "summary": {
            **report["summary"],
            "ic": primary.get("ic", {}).get("summary", {}).get("mean"),
            "rank_ic": primary.get("rank_ic", {}).get("summary", {}).get("mean"),
            "ir": primary.get("stability", {}).get("score"),
        },
        "ic_series": primary.get("ic", {}).get("series", []),
        "quantile_returns": primary.get("quantile_returns", {}).get("by_quantile", []),
        "turnover": primary.get("turnover", {}).get("mean"),
        "stability": primary.get("stability", {}).get("score"),
        "summary_cards": summary_cards,
        "charts": charts,
        "tables": tables,
        "insights": insights,
        "warnings": warnings,
        "next_actions": next_actions,
    }
