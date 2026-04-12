from __future__ import annotations

import pytest
import pandas as pd

from rdagent.crypto.analysis import (
    assemble_report,
    build_factor_report,
    factor_diagnostics,
    model_diagnostics,
    slice_market_regimes,
    strategy_analytics,
    trade_quality,
)
def _panel_frame(rows: list[dict[str, object]]) -> pd.DataFrame:
    frame = pd.DataFrame(rows)
    frame["datetime"] = pd.to_datetime(frame["datetime"], utc=True).dt.tz_localize(None)
    return frame.set_index(["datetime", "symbol"]).sort_index()


def test_factor_diagnostics_returns_stable_metrics() -> None:
    frame = _panel_frame(
        [
            {"datetime": "2026-01-01T00:00:00", "symbol": "A", "factor_a": 1.0, "factor_b": 4.0, "forward_return": 0.1},
            {"datetime": "2026-01-01T00:00:00", "symbol": "B", "factor_a": 2.0, "factor_b": 3.0, "forward_return": 0.2},
            {"datetime": "2026-01-01T00:00:00", "symbol": "C", "factor_a": 3.0, "factor_b": 2.0, "forward_return": 0.3},
            {"datetime": "2026-01-01T00:00:00", "symbol": "D", "factor_a": 4.0, "factor_b": 1.0, "forward_return": 0.4},
            {"datetime": "2026-01-01T00:15:00", "symbol": "A", "factor_a": 1.0, "factor_b": 4.0, "forward_return": 0.1},
            {"datetime": "2026-01-01T00:15:00", "symbol": "B", "factor_a": 2.0, "factor_b": 3.0, "forward_return": 0.2},
            {"datetime": "2026-01-01T00:15:00", "symbol": "C", "factor_a": 3.0, "factor_b": 2.0, "forward_return": 0.3},
            {"datetime": "2026-01-01T00:15:00", "symbol": "D", "factor_a": 4.0, "factor_b": 1.0, "forward_return": 0.4},
        ]
    )

    report = factor_diagnostics(frame, factor_columns=["factor_a", "factor_b"], target_column="forward_return", quantiles=2, rolling_window=2)

    assert report["summary"]["factor_count"] == 2
    assert report["summary"]["mean_ic"] == pytest.approx(0.0)
    assert report["factor_reports"][0]["ic"]["summary"]["mean"] == pytest.approx(1.0)
    assert report["factor_reports"][1]["ic"]["summary"]["mean"] == pytest.approx(-1.0)
    assert report["factor_reports"][0]["quantile_returns"]["spread"] == pytest.approx(0.2)
    assert report["factor_reports"][0]["turnover"]["mean"] == pytest.approx(0.0)
    assert report["factor_reports"][0]["holding_period_proxy"] > 0.0
    assert report["factor_correlation_heatmap"]["matrix"][0][1] == pytest.approx(-1.0)


def test_model_diagnostics_covers_distribution_calibration_and_regimes() -> None:
    frame = _panel_frame(
        [
            {"datetime": "2026-01-01T00:00:00", "symbol": "A", "prediction": 0.0, "target": 0.0, "regime": "low"},
            {"datetime": "2026-01-01T00:00:00", "symbol": "B", "prediction": 1.0, "target": 1.0, "regime": "low"},
            {"datetime": "2026-01-01T00:15:00", "symbol": "A", "prediction": 2.0, "target": 1.0, "regime": "high"},
            {"datetime": "2026-01-01T00:15:00", "symbol": "B", "prediction": 3.0, "target": 4.0, "regime": "high"},
        ]
    )

    report = model_diagnostics(
        frame,
        feature_importance={"f1": 0.6, "f2": 0.3, "f3": 0.1},
        regime=frame["regime"],
        calibration_buckets=2,
    )

    assert report["summary"]["count"] == 4
    assert report["prediction_distribution"]["histogram"]["counts"] and sum(report["prediction_distribution"]["histogram"]["counts"]) == 4
    assert report["residual_analysis"]["summary"]["mae"] == pytest.approx(0.5)
    assert report["calibration_buckets"][0]["bucket"] == "1"
    assert report["feature_importance"]["summary"]["top_feature"] == "f1"
    assert len(report["regime_sliced_performance"]) == 2


def test_strategy_analytics_tracks_pnl_drawdown_and_turnover() -> None:
    frame = _panel_frame(
        [
            {"datetime": "2026-01-01T00:00:00", "symbol": "A", "position": 1.0, "asset_return": 0.02, "quote_volume": 100.0, "rebalance": True},
            {"datetime": "2026-01-01T00:00:00", "symbol": "B", "position": -1.0, "asset_return": -0.01, "quote_volume": 100.0, "rebalance": True},
            {"datetime": "2026-01-01T00:15:00", "symbol": "A", "position": 0.5, "asset_return": 0.01, "quote_volume": 120.0, "rebalance": False},
            {"datetime": "2026-01-01T00:15:00", "symbol": "B", "position": -0.5, "asset_return": 0.03, "quote_volume": 120.0, "rebalance": False},
        ]
    )

    report = strategy_analytics(
        frame,
        pnl_column="pnl",
        position_column="position",
        return_column="asset_return",
        adv_column="quote_volume",
        rebalance_column="rebalance",
        cost_bps=10.0,
        periods_per_year=2,
    )

    assert report["pnl_curve_summary"]["summary"]["total"] == pytest.approx(0.02)
    assert report["pnl_curve_summary"]["drawdown"]["max_drawdown"] == pytest.approx(-0.01)
    assert report["long_short_attribution"]["summary"]["net_pnl"] == pytest.approx(0.02)
    assert report["exposure_decomposition"]["summary"]["mean_gross_exposure"] == pytest.approx(1.5)
    assert report["turnover_rebalance_impact"]["summary"]["total_turnover"] == pytest.approx(1.0)
    assert report["capacity_proxy"]["summary"]["capacity_proxy"] > 0.0


def test_trade_quality_summarizes_orders_fills_and_reconciliation() -> None:
    orders = pd.DataFrame(
        [
            {"order_id": "o1", "symbol": "BTC", "side": "BUY", "quantity": 10.0, "price": 100.0, "status": "filled", "created_at": "2026-01-01T00:00:00"},
            {"order_id": "o2", "symbol": "ETH", "side": "SELL", "quantity": 5.0, "price": 50.0, "status": "canceled", "created_at": "2026-01-01T00:05:00"},
        ]
    )
    fills = pd.DataFrame(
        [
            {"order_id": "o1", "symbol": "BTC", "filled_qty": 6.0, "fill_price": 101.0, "fill_time": "2026-01-01T00:01:00"},
            {"order_id": "o1", "symbol": "BTC", "filled_qty": 4.0, "fill_price": 102.0, "fill_time": "2026-01-01T00:02:00"},
        ]
    )
    market = pd.DataFrame(
        [
            {"datetime": "2026-01-01T00:01:00", "symbol": "BTC", "mid_price": 100.5},
            {"datetime": "2026-01-01T00:02:00", "symbol": "BTC", "mid_price": 101.5},
        ]
    )

    report = trade_quality(orders, fills, market_data=market)

    assert len(report["order_fill_timeline"]) == 4
    assert report["fill_ratio"]["quantity"] == pytest.approx(2 / 3)
    assert report["cancel_ratio"]["count"] == pytest.approx(0.5)
    assert report["delay"]["summary"]["mean_seconds"] > 0.0
    assert report["reconcile_mismatch_summary"]["summary"]["order_count"] == 2
    assert report["slippage_breakdown"]["summary"]["mean_bps"] > 0.0


def test_slice_market_regimes_and_report_assembly() -> None:
    regime_frame = _panel_frame(
        [
            {"datetime": "2026-01-01T00:00:00", "symbol": "A", "return": 0.01, "funding_rate": 0.001, "quote_volume": 10.0},
            {"datetime": "2026-01-01T00:00:00", "symbol": "B", "return": -0.02, "funding_rate": 0.002, "quote_volume": 20.0},
            {"datetime": "2026-01-01T00:15:00", "symbol": "A", "return": 0.03, "funding_rate": 0.003, "quote_volume": 30.0},
            {"datetime": "2026-01-01T00:15:00", "symbol": "B", "return": -0.01, "funding_rate": 0.004, "quote_volume": 40.0},
        ]
    )

    regime_report = slice_market_regimes(regime_frame)
    assert len(regime_report["labels"]) == 2
    assert regime_report["regime_summary"]

    report = assemble_report(
        "strategy_candidate",
        {
            "factor_reports": [{"ic": {"summary": {"mean": 1.0}}, "rank_ic": {"summary": {"mean": 0.9}}}],
            "pnl_curve_summary": {"summary": {"total": 0.1, "sharpe": 1.2}, "drawdown": {"max_drawdown": -0.05}},
            "order_fill_timeline": [{"event_type": "fill"}],
        },
        {"artifact_id": "abc", "source": "unit-test"},
    )

    assert report["report_type"] == "strategy_candidate"
    assert report["summary"]["total_pnl"] == pytest.approx(0.1)
    assert report["artifact_metadata"]["artifact_id"] == "abc"
    assert "factor_reports" in report["sections"]


def test_build_factor_report_uses_payload_summary() -> None:
    report = build_factor_report(
        {
            "factor_reports": [{"ic": {"summary": {"mean": 0.25}}, "rank_ic": {"summary": {"mean": 0.5}}}],
            "factor_correlation_heatmap": {"columns": ["a"], "matrix": [[1.0]]},
            "summary": {"factor_count": 1},
        }
    )

    assert report["report_type"] == "factor"
    assert report["summary"]["mean_ic"] == pytest.approx(0.25)
