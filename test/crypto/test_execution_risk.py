from __future__ import annotations

import pytest

from rdagent.crypto.execution.order_events import order_event
from rdagent.crypto.execution.order_state_machine import transition_order
from rdagent.crypto.execution.planning import execution_plan_from_source
from rdagent.crypto.execution.reconcile import execution_feedback_artifact, reconcile_positions
from rdagent.crypto.risk.approvals import approval_allows_execution
from rdagent.crypto.risk.kill_switch import KillSwitch
from rdagent.crypto.risk.pretrade import pretrade_risk_check


def test_execution_and_risk_primitives():
    plan = execution_plan_from_source({"strategy_id": "s1", "orders": [{"symbol": "BTCUSDT", "price": 100, "quantity": 1}]})
    assert plan["strategy_id"] == "s1"

    order = transition_order({"order_id": "o1", "status": "created"}, "validated")
    assert order["status"] == "validated"
    with pytest.raises(ValueError):
        transition_order(order, "filled")

    event = order_event("o1", "order.validated", order)
    assert event["entity_type"] == "order"

    risk = pretrade_risk_check(plan["orders"], max_notional=1000, min_order_notional=5)
    assert risk["pass"] is True

    kill_switch = KillSwitch().to_dict()
    gate = approval_allows_execution({"status": "approved"}, risk, kill_switch)
    assert gate["allowed"] is True

    drift = reconcile_positions([{"symbol": "BTCUSDT", "quantity": 1.1}], [{"symbol": "BTCUSDT", "quantity": 1.0}])
    assert drift["mismatch_count"] == 1

    feedback = execution_feedback_artifact(
        plan_id=plan["plan_id"],
        orders=plan["orders"],
        fills=[{"symbol": "BTCUSDT", "price": 100, "fill_price": 101, "quantity": 1}],
        positions=[{"symbol": "BTCUSDT", "quantity": 1}],
        expected_positions=[{"symbol": "BTCUSDT", "quantity": 1}],
    )
    assert feedback["fill_ratio"] == 1.0


def test_spot_demo_adapter_uses_spot_demo_paths(monkeypatch):
    from rdagent.crypto.execution.adapters import SpotDemoExecutionAdapter

    calls = []

    def fake_request(self, method, path, params=None):
        calls.append((method, path, params))
        if path == "/v3/order":
            return {"orderId": 123, "status": "FILLED", "price": "100.0"}
        if path == "/v3/account":
            return {"balances": [{"asset": "USDT", "free": "10", "locked": "0"}]}
        raise AssertionError(path)

    monkeypatch.setattr(SpotDemoExecutionAdapter, "_request", fake_request)
    adapter = SpotDemoExecutionAdapter("key", "secret", "https://demo-api.binance.com/api")
    orders = adapter.place_orders(
        [
            {
                "order_id": "o1",
                "strategy_id": "s1",
                "symbol": "BTCUSDT",
                "side": "BUY",
                "quantity": 0.001,
                "order_type": "MARKET",
            }
        ]
    )
    assert orders[0].mode == "spot_demo"
    assert calls[0][1] == "/v3/order"
    positions = adapter.reconcile_positions("s1")
    assert positions.mode == "spot_demo"
    assert positions.positions[0]["asset"] == "USDT"


def test_spot_testnet_adapter_uses_spot_paths_and_supports_query_cancel(monkeypatch):
    from rdagent.crypto.execution.adapters import SpotTestnetExecutionAdapter

    calls = []

    def fake_request(self, method, path, params=None):
        calls.append((method, path, params))
        if method == "POST" and path == "/v3/order":
            return {"orderId": 456, "status": "NEW", "price": "9000.0"}
        if method == "GET" and path == "/v3/order":
            return {"orderId": 456, "status": "NEW"}
        if method == "DELETE" and path == "/v3/order":
            return {"orderId": 456, "status": "CANCELED"}
        if path == "/v3/account":
            return {"balances": [{"asset": "USDT", "free": "1000", "locked": "0"}]}
        raise AssertionError((method, path))

    monkeypatch.setattr(SpotTestnetExecutionAdapter, "_request", fake_request)
    adapter = SpotTestnetExecutionAdapter("key", "secret", "https://testnet.binance.vision/api")
    orders = adapter.place_orders(
        [
            {
                "order_id": "o2",
                "strategy_id": "spot_testnet_minimal",
                "symbol": "BTCUSDT",
                "side": "BUY",
                "quantity": 0.001,
                "order_type": "LIMIT",
                "price": 9000,
            }
        ]
    )
    assert orders[0].mode == "spot_testnet"
    assert orders[0].status == "acknowledged"
    queried = adapter.query_order("BTCUSDT", orders[0].venue_order_id)
    canceled = adapter.cancel_order("BTCUSDT", orders[0].venue_order_id)
    positions = adapter.reconcile_positions("spot_testnet_minimal")
    assert queried["status"] == "NEW"
    assert canceled["status"] == "CANCELED"
    assert positions.mode == "spot_testnet"
    assert any(call[:2] == ("DELETE", "/v3/order") for call in calls)


def test_futures_testnet_adapter_supports_query_cancel_and_positions(monkeypatch):
    from rdagent.crypto.execution.adapters import TestnetExecutionAdapter

    calls = []

    def fake_request(self, method, path, params=None):
        calls.append((method, path, params))
        if method == "POST" and path == "/fapi/v1/order":
            return {"orderId": 654, "status": "NEW", "avgPrice": "68000.0"}
        if method == "GET" and path == "/fapi/v1/order":
            return {"orderId": 654, "status": "NEW"}
        if method == "DELETE" and path == "/fapi/v1/order":
            return {"orderId": 654, "status": "CANCELED"}
        if path == "/fapi/v2/positionRisk":
            return [{"symbol": "BTCUSDT", "positionAmt": "0.001", "entryPrice": "68000", "markPrice": "68100", "unRealizedProfit": "0.1"}]
        raise AssertionError((method, path))

    monkeypatch.setattr(TestnetExecutionAdapter, "_request", fake_request)
    adapter = TestnetExecutionAdapter("key", "secret", "https://demo-fapi.binance.com")
    orders = adapter.place_orders(
        [
            {
                "order_id": "o3",
                "strategy_id": "futures_testnet_minimal",
                "symbol": "BTCUSDT",
                "side": "BUY",
                "quantity": 0.0015,
                "order_type": "LIMIT",
                "price": 68000,
            }
        ]
    )
    assert orders[0].mode == "testnet"
    assert orders[0].status == "acknowledged"
    queried = adapter.query_order("BTCUSDT", orders[0].venue_order_id)
    canceled = adapter.cancel_order("BTCUSDT", orders[0].venue_order_id)
    positions = adapter.reconcile_positions("futures_testnet_minimal")
    assert queried["status"] == "NEW"
    assert canceled["status"] == "CANCELED"
    assert positions.mode == "testnet"
    assert any(call[:2] == ("DELETE", "/fapi/v1/order") for call in calls)
