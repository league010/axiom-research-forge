from __future__ import annotations

from typing import Any


def reconcile_positions(current: list[dict[str, Any]], expected: list[dict[str, Any]]) -> dict[str, Any]:
    current_map = {row.get("symbol"): float(row.get("quantity", row.get("position_amt", 0)) or 0) for row in current}
    expected_map = {row.get("symbol"): float(row.get("quantity", row.get("position_amt", 0)) or 0) for row in expected}
    mismatches = []
    for symbol in sorted(set(current_map) | set(expected_map)):
        delta = current_map.get(symbol, 0.0) - expected_map.get(symbol, 0.0)
        if abs(delta) > 1e-9:
            mismatches.append({"symbol": symbol, "current": current_map.get(symbol, 0.0), "expected": expected_map.get(symbol, 0.0), "delta": delta})
    return {"mismatch_count": len(mismatches), "mismatches": mismatches, "gross_abs_drift": sum(abs(item["delta"]) for item in mismatches)}


def execution_feedback_artifact(
    *,
    plan_id: str,
    orders: list[dict[str, Any]],
    fills: list[dict[str, Any]],
    positions: list[dict[str, Any]],
    expected_positions: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    reconcile = reconcile_positions(positions, expected_positions or [])
    fill_ratio = len(fills) / len(orders) if orders else None
    slippage = []
    for fill in fills:
        expected_price = fill.get("expected_price") or fill.get("price")
        fill_price = fill.get("fill_price") or fill.get("avg_price") or fill.get("price")
        if expected_price and fill_price:
            slippage.append((float(fill_price) - float(expected_price)) / float(expected_price))
    return {
        "plan_id": plan_id,
        "orders": orders,
        "fills": fills,
        "positions": positions,
        "fill_ratio": fill_ratio,
        "slippage": {"mean": sum(slippage) / len(slippage) if slippage else None, "samples": slippage},
        "drift": reconcile,
        "reconcile": reconcile,
    }
