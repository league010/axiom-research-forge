from __future__ import annotations

from typing import Any
from uuid import uuid4

from rdagent.crypto.contracts import utc_now_iso


def execution_plan_from_source(source: dict[str, Any], *, mode: str = "paper") -> dict[str, Any]:
    strategy_id = str(source.get("strategy_id") or source.get("id") or "strategy")
    orders = source.get("orders") or source.get("target_orders") or []
    return {
        "plan_id": source.get("plan_id") or uuid4().hex,
        "strategy_id": strategy_id,
        "mode": mode,
        "rebalance_ts": source.get("rebalance_ts") or utc_now_iso(),
        "orders": orders,
        "risk_checks": source.get("risk_checks") or {"pass": True, "source": "default"},
        "approved": bool(source.get("approved", False)),
        "created_at": source.get("created_at") or utc_now_iso(),
        "metadata": {"source_id": source.get("backtest_id") or source.get("strategy_id"), "source_type": source.get("source_type")},
    }
