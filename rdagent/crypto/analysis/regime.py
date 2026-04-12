from __future__ import annotations

from typing import Any

import pandas as pd

from rdagent.crypto.analysis.core import slice_market_regimes


def _safe(value: Any) -> float | None:
    try:
        if pd.isna(value):
            return None
        return round(float(value), 8)
    except Exception:
        return None


def regime_diagnostics(
    market: pd.DataFrame,
    *,
    return_col: str = "return",
    funding_col: str = "funding_rate",
    liquidity_col: str = "volume",
) -> dict[str, Any]:
    frame = market.copy()
    if "datetime" not in frame.columns and not isinstance(frame.index, pd.DatetimeIndex):
        frame["datetime"] = pd.date_range("2026-01-01", periods=len(frame), freq="D")
        frame["symbol"] = "ALL"
    if liquidity_col in frame.columns and "quote_volume" not in frame.columns:
        frame = frame.rename(columns={liquidity_col: "quote_volume"})
    report = slice_market_regimes(
        frame,
        volatility_column=return_col if return_col in frame.columns else "return",
        funding_column=funding_col if funding_col in frame.columns else "funding_rate",
        liquidity_column="quote_volume" if "quote_volume" in frame.columns else liquidity_col,
    )
    labels = report.get("labels", [])
    regime_summary = report.get("regime_summary", [])
    return {
        "volatility_regime": {row.get("volatility_bucket"): sum(1 for item in labels if item.get("volatility_bucket") == row.get("volatility_bucket")) for row in regime_summary},
        "funding_regime": {row.get("regime"): row.get("funding_mean") for row in regime_summary},
        "liquidity_regime": {row.get("regime"): row.get("liquidity_mean") for row in regime_summary},
        "market_state_slicing": regime_summary,
        **report,
        "summary_cards": [
            {"key": "regimes", "label": "Regimes", "value": len(regime_summary), "tone": "neutral"},
            {"key": "volatility_mean", "label": "Vol Mean", "value": report.get("metric_summary", {}).get("volatility", {}).get("mean"), "tone": "warn"},
            {"key": "funding_mean", "label": "Funding Mean", "value": report.get("metric_summary", {}).get("funding", {}).get("mean"), "tone": "neutral"},
            {"key": "liquidity_mean", "label": "Liquidity Mean", "value": report.get("metric_summary", {}).get("liquidity", {}).get("mean"), "tone": "success"},
        ],
        "charts": [
            {"key": "regime_labels", "title": "Regime Labels", "kind": "series", "rows": labels},
            {"key": "regime_summary", "title": "Regime Summary", "kind": "table", "rows": regime_summary},
        ],
        "tables": {
            "regime_summary": {"title": "Regime Summary", "columns": ["regime", "count", "volatility_mean", "funding_mean", "liquidity_mean"], "rows": regime_summary},
        },
        "insights": ["Regime slicing helps separate signal quality from market-state effects."],
        "warnings": [] if regime_summary else ["No regime buckets could be formed from the selected market data."],
        "next_actions": ["Compare strategy quality and factor stability across the detected regimes."],
    }
