from __future__ import annotations

from typing import Any

import pandas as pd

from rdagent.crypto.analysis.core import strategy_analytics as core_strategy_analytics


def _safe(value: Any) -> float | None:
    try:
        if pd.isna(value):
            return None
        return round(float(value), 8)
    except Exception:
        return None


def strategy_analytics(
    returns: pd.Series | pd.DataFrame,
    *,
    position_frame: pd.DataFrame | None = None,
    side_col: str = "side",
    exposure_col: str = "exposure",
    turnover_col: str = "turnover",
) -> dict[str, Any]:
    series = returns.iloc[:, 0] if isinstance(returns, pd.DataFrame) else pd.Series(returns).copy()
    series = pd.to_numeric(series, errors="coerce").dropna()
    if position_frame is None or position_frame.empty:
        equity = (1 + series).cumprod()
        running_max = equity.cummax()
        drawdown = equity / running_max - 1
        base = {
            "pnl_curve": [{"index": str(idx), "value": _safe(val)} for idx, val in equity.items()],
            "drawdown_curve": [{"index": str(idx), "value": _safe(val)} for idx, val in drawdown.items()],
            "summary": {
                "total_return": _safe(equity.iloc[-1] - 1) if len(equity) else None,
                "max_drawdown": _safe(drawdown.min()) if len(drawdown) else None,
                "volatility": _safe(series.std()),
                "sharpe_proxy": _safe(series.mean() / series.std()) if len(series) > 1 and series.std() else None,
            },
            "long_short_attribution": {},
            "exposure_decomposition": {},
            "turnover_rebalance": {},
            "capacity_proxy": None,
        }
        return {
            **base,
            "summary_cards": [
                {"key": "total_return", "label": "Total Return", "value": base["summary"].get("total_return"), "tone": "success" if (base["summary"].get("total_return") or 0) > 0 else "warn"},
                {"key": "max_drawdown", "label": "Max Drawdown", "value": base["summary"].get("max_drawdown"), "tone": "danger"},
                {"key": "volatility", "label": "Volatility", "value": base["summary"].get("volatility"), "tone": "neutral"},
                {"key": "sharpe_proxy", "label": "Sharpe Proxy", "value": base["summary"].get("sharpe_proxy"), "tone": "success" if (base["summary"].get("sharpe_proxy") or 0) > 1 else "warn"},
            ],
            "charts": [{"key": "pnl_curve", "title": "PnL Curve", "kind": "series", "rows": base["pnl_curve"]}],
            "tables": {},
            "insights": [],
            "warnings": [],
            "next_actions": ["Add position-level data for deeper exposure and contribution analysis."],
        }
    index = series.index
    if not isinstance(index, pd.DatetimeIndex):
        index = pd.date_range("2026-01-01", periods=len(series), freq="D")
    frame = pd.DataFrame({"pnl": series.values}, index=pd.DatetimeIndex(index, name="datetime"))
    frame = frame.copy()
    report = core_strategy_analytics(frame, pnl_column="pnl")
    curve_summary = report.get("pnl_curve_summary", {}).get("summary", {})
    drawdown = report.get("pnl_curve_summary", {}).get("drawdown", {})
    summary_cards = [
        {"key": "total", "label": "Total PnL", "value": curve_summary.get("total"), "tone": "success" if (curve_summary.get("total") or 0) > 0 else "warn"},
        {"key": "annualized_return", "label": "Annualized Return", "value": curve_summary.get("annualized_return"), "tone": "neutral"},
        {"key": "sharpe", "label": "Sharpe", "value": curve_summary.get("sharpe"), "tone": "success" if (curve_summary.get("sharpe") or 0) > 1 else "warn"},
        {"key": "max_drawdown", "label": "Max Drawdown", "value": drawdown.get("max_drawdown"), "tone": "danger"},
    ]
    insights = []
    warnings = []
    next_actions = []
    if (curve_summary.get("sharpe") or 0) > 1:
        insights.append("Return efficiency is acceptable on a simple Sharpe proxy basis.")
    else:
        warnings.append("Sharpe proxy is weak; inspect concentration, turnover, and downside behavior.")
    next_actions.append("Compare this strategy against alternatives on drawdown, turnover, and long-short contribution.")
    return {
        "pnl_curve": report.get("pnl_curve_summary", {}).get("series", []),
        "drawdown_curve": report.get("pnl_curve_summary", {}).get("drawdown", {}),
        "summary": {
            "total_return": curve_summary.get("total"),
            "max_drawdown": drawdown.get("max_drawdown"),
            "volatility": curve_summary.get("std"),
            "sharpe_proxy": curve_summary.get("sharpe"),
        },
        "long_short_attribution": report.get("long_short_attribution", {}),
        "exposure_decomposition": report.get("exposure_decomposition", {}),
        "turnover_rebalance": report.get("turnover_rebalance_impact", {}).get("summary", {}),
        "capacity_proxy": report.get("capacity_proxy", {}).get("summary", {}).get("capacity_proxy"),
        **report,
        "summary_cards": summary_cards,
        "charts": [
            {"key": "pnl_curve", "title": "PnL Curve", "kind": "series", "rows": report.get("pnl_curve_summary", {}).get("series", [])},
            {"key": "exposure", "title": "Exposure", "kind": "series", "rows": report.get("exposure_decomposition", {}).get("series", [])},
            {"key": "turnover", "title": "Turnover", "kind": "series", "rows": report.get("turnover_rebalance_impact", {}).get("series", [])},
        ],
        "tables": {
            "contributors": {
                "title": "Top Contributors",
                "columns": ["symbol", "pnl"],
                "rows": report.get("long_short_attribution", {}).get("top_contributors", []),
            }
        },
        "insights": insights,
        "warnings": warnings,
        "next_actions": next_actions,
    }
