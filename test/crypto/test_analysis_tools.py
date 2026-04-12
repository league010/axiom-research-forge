from __future__ import annotations

import pandas as pd

from rdagent.crypto.analysis.factor import factor_diagnostics
from rdagent.crypto.analysis.model import model_diagnostics
from rdagent.crypto.analysis.regime import regime_diagnostics
from rdagent.crypto.analysis.reporting import build_report
from rdagent.crypto.analysis.strategy import strategy_analytics
from rdagent.crypto.analysis.trade_quality import trade_quality_analytics


def test_factor_model_strategy_reporting_calculators_are_json_ready():
    index = pd.MultiIndex.from_product(
        [pd.date_range("2026-01-01", periods=4, freq="D", tz="UTC"), ["BTCUSDT", "ETHUSDT"]],
        names=["datetime", "symbol"],
    )
    factor = pd.Series([1, 2, 2, 1, 3, 1, 4, 2], index=index, name="factor")
    returns = pd.Series([0.01, -0.01, 0.02, -0.02, 0.03, -0.01, 0.02, -0.03], index=index, name="return")
    factor_payload = factor_diagnostics(factor, returns)
    assert "rank_ic" in factor_payload["summary"]
    assert factor_payload["quantile_returns"]

    model_payload = model_diagnostics(
        pd.DataFrame(
            {
                "prediction": [0.1, 0.2, 0.3, 0.4],
                "target": [0.12, 0.18, 0.33, 0.35],
                "regime": ["low", "low", "high", "high"],
            }
        ),
        regime_col="regime",
        feature_importance={"mom": 0.7},
    )
    assert model_payload["calibration"]
    assert model_payload["feature_importance"][0]["feature"] == "mom"

    strategy_payload = strategy_analytics(pd.Series([0.01, -0.02, 0.03]))
    assert strategy_payload["summary"]["max_drawdown"] is not None

    regime_payload = regime_diagnostics(pd.DataFrame({"return": [0.01, -0.02, 0.03], "funding_rate": [0.1, -0.1, 0.2], "volume": [1, 5, 2]}))
    assert regime_payload["funding_regime"]

    report = build_report(
        report_type="factor_report",
        owner_type="research_run",
        owner_id="run_1",
        title="Factor Report",
        sections={"factor": factor_payload, "model": model_payload},
    )
    assert report["owner_id"] == "run_1"


def test_trade_quality_analytics_summarizes_fills_and_drift():
    orders = [{"order_id": "o1", "symbol": "BTCUSDT", "status": "filled", "price": 100, "quantity": 1}]
    fills = [{"order_id": "o1", "symbol": "BTCUSDT", "price": 100, "fill_price": 101, "quantity": 1}]
    payload = trade_quality_analytics(
        orders,
        fills,
        positions=[{"symbol": "BTCUSDT", "quantity": 1.2}],
        expected_positions=[{"symbol": "BTCUSDT", "quantity": 1.0}],
    )
    assert payload["fill_ratio"] == 1.0
    assert payload["position_drift_summary"]["mismatches"]
