from __future__ import annotations

from typing import Any

import pandas as pd

from rdagent.crypto.analysis.core import trade_quality as core_trade_quality


def _safe(value: Any) -> float | None:
    try:
        if pd.isna(value):
            return None
        return round(float(value), 8)
    except Exception:
        return None


def trade_quality_analytics(
    orders: list[dict[str, Any]],
    fills: list[dict[str, Any]] | None = None,
    *,
    positions: list[dict[str, Any]] | None = None,
    expected_positions: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    fills = fills or [order for order in orders if str(order.get("status", "")).lower() == "filled"]
    normalized_orders = []
    for index, order in enumerate(orders):
        normalized = dict(order)
        normalized.setdefault("created_at", f"1970-01-01T00:00:{index:02d}")
        normalized_orders.append(normalized)
    normalized_fills = []
    for index, fill in enumerate(fills):
        normalized = dict(fill)
        normalized.setdefault("fill_time", f"1970-01-01T00:00:{index+1:02d}")
        normalized_fills.append(normalized)
    report = core_trade_quality(pd.DataFrame(normalized_orders), pd.DataFrame(normalized_fills))
    drift_rows = []
    current_map = {row.get("symbol"): float(row.get("quantity", row.get("position_amt", 0)) or 0) for row in positions or []}
    expected_map = {row.get("symbol"): float(row.get("quantity", row.get("position_amt", 0)) or 0) for row in expected_positions or []}
    for symbol in sorted(set(current_map) | set(expected_map)):
        delta = current_map.get(symbol, 0.0) - expected_map.get(symbol, 0.0)
        if abs(delta) > 1e-9:
            drift_rows.append({"symbol": symbol, "current": current_map.get(symbol, 0.0), "expected": expected_map.get(symbol, 0.0), "delta": delta})
    summary_cards = [
        {"key": "fill_ratio", "label": "Fill Ratio", "value": report.get("fill_ratio", {}).get("quantity"), "tone": "success" if (report.get("fill_ratio", {}).get("quantity") or 0) >= 0.95 else "warn"},
        {"key": "cancel_ratio", "label": "Cancel Ratio", "value": report.get("cancel_ratio", {}).get("count"), "tone": "warn"},
        {"key": "delay", "label": "Mean Delay (s)", "value": report.get("delay", {}).get("summary", {}).get("mean_seconds"), "tone": "neutral"},
        {"key": "slippage", "label": "Mean Slippage (bps)", "value": report.get("slippage_breakdown", {}).get("summary", {}).get("mean_bps"), "tone": "danger" if abs(report.get("slippage_breakdown", {}).get("summary", {}).get("mean_bps") or 0) > 10 else "success"},
    ]
    return {
        **report,
        "order_fill_timeline": report.get("order_fill_timeline", []),
        "slippage_breakdown": report.get("slippage_breakdown", {}).get("summary", {}),
        "fill_ratio": report.get("fill_ratio", {}).get("quantity"),
        "cancel_ratio": report.get("cancel_ratio", {}).get("count"),
        "order_delay": report.get("delay", {}).get("summary", {}),
        "position_drift_summary": {"mismatches": drift_rows},
        "reconcile_mismatch_summary": report.get("reconcile_mismatch_summary", {}).get("summary", {}),
        "summary_cards": summary_cards,
        "charts": [
            {"key": "timeline", "title": "Order Lifecycle", "kind": "table", "rows": report.get("order_fill_timeline", [])},
            {"key": "slippage_by_side", "title": "Slippage by Side", "kind": "bar", "rows": report.get("slippage_breakdown", {}).get("by_side", [])},
        ],
        "tables": {
            "drift": {"title": "Position Drift", "columns": ["symbol", "current", "expected", "delta"], "rows": drift_rows},
        },
        "insights": ["Execution quality should be judged jointly on fill ratio, slippage, and delay."],
        "warnings": ["Position drift exists and needs reconciliation."] if drift_rows else [],
        "next_actions": ["Review canceled or partially filled orders before promoting execution settings."],
    }
