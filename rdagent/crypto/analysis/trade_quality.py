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


def trade_quality_analytics(
    orders: list[dict[str, Any]],
    fills: list[dict[str, Any]] | None = None,
    *,
    positions: list[dict[str, Any]] | None = None,
    expected_positions: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    fills = fills or [order for order in orders if str(order.get("status", "")).lower() in {"filled", "FILLED".lower()}]
    order_count = len(orders)
    fill_count = len(fills)
    canceled = [order for order in orders if "cancel" in str(order.get("status", "")).lower()]
    slippages = []
    for fill in fills:
        expected = fill.get("expected_price") or fill.get("price")
        actual = fill.get("fill_price") or fill.get("avg_price") or fill.get("price")
        if expected and actual:
            slippages.append((float(actual) - float(expected)) / float(expected))
    drift = reconcile_drift(positions or [], expected_positions or [])
    return {
        "order_fill_timeline": sorted(orders + fills, key=lambda item: str(item.get("created_at") or item.get("ts") or "")),
        "slippage_breakdown": {"mean": _safe(pd.Series(slippages).mean()) if slippages else None, "samples": [_safe(v) for v in slippages]},
        "fill_ratio": _safe(fill_count / order_count) if order_count else None,
        "cancel_ratio": _safe(len(canceled) / order_count) if order_count else None,
        "order_delay": {"mean_seconds": None},
        "position_drift_summary": drift,
        "reconcile_mismatch_summary": {"mismatch_count": len(drift.get("mismatches", []))},
    }


def reconcile_drift(current: list[dict[str, Any]], expected: list[dict[str, Any]]) -> dict[str, Any]:
    current_map = {row.get("symbol"): float(row.get("quantity", row.get("position_amt", 0)) or 0) for row in current}
    expected_map = {row.get("symbol"): float(row.get("quantity", row.get("position_amt", 0)) or 0) for row in expected}
    symbols = sorted(set(current_map) | set(expected_map))
    mismatches = []
    for symbol in symbols:
        delta = current_map.get(symbol, 0.0) - expected_map.get(symbol, 0.0)
        if abs(delta) > 1e-9:
            mismatches.append({"symbol": symbol, "current": current_map.get(symbol, 0.0), "expected": expected_map.get(symbol, 0.0), "delta": delta})
    return {"mismatches": mismatches, "gross_abs_drift": _safe(sum(abs(item["delta"]) for item in mismatches))}
