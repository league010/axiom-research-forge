from __future__ import annotations

from typing import Any


def pretrade_risk_check(
    orders: list[dict[str, Any]],
    *,
    max_notional: float,
    min_order_notional: float = 0.0,
    max_order_count: int | None = None,
) -> dict[str, Any]:
    total = sum(float(order.get("price") or 0) * float(order.get("quantity") or 0) for order in orders)
    violations = []
    if total > max_notional:
        violations.append("total_notional_exceeds_limit")
    if any(float(order.get("price") or 0) * float(order.get("quantity") or 0) < min_order_notional for order in orders):
        violations.append("order_below_min_notional")
    if max_order_count is not None and len(orders) > max_order_count:
        violations.append("order_count_exceeds_limit")
    return {"pass": not violations, "violations": violations, "total_notional": total, "max_notional": max_notional}
