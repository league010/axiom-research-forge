from __future__ import annotations

import numpy as np
import pandas as pd

from rdagent.crypto.backtest.bar_engine import BarPortfolioEngine
from rdagent.crypto.contracts import SignalSpec


def test_bar_portfolio_engine_produces_core_metrics():
    datetimes = pd.date_range("2026-02-01", periods=96, freq="15min", tz="UTC")
    symbols = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT"]

    bar_records: list[dict] = []
    signal_records: list[dict] = []
    funding_records: list[dict] = []

    for s_idx, symbol in enumerate(symbols, start=1):
        base = 50 + 25 * s_idx
        drift = 0.0003 * s_idx
        noise = np.sin(np.linspace(0, 8, len(datetimes))) * 0.001
        close = base * np.exp(np.cumsum(drift + noise))
        open_ = np.concatenate([[close[0]], close[:-1]])

        for i, ts in enumerate(datetimes):
            bar_records.append(
                {
                    "datetime": ts,
                    "symbol": symbol,
                    "open": float(open_[i]),
                    "high": float(max(open_[i], close[i]) * 1.002),
                    "low": float(min(open_[i], close[i]) * 0.998),
                    "close": float(close[i]),
                    "volume": 1000 + 25 * i,
                    "quote_volume": float((1000 + 25 * i) * close[i]),
                    "trades": 100 + i,
                }
            )
            funding_records.append({"datetime": ts, "symbol": symbol, "funding_rate": 0.00001 * (-1) ** s_idx})
            if i >= 4:
                signal_records.append(
                    {
                        "datetime": ts,
                        "symbol": symbol,
                        "signal": float(close[i] / close[i - 4] - 1.0),
                    }
                )

    engine = BarPortfolioEngine()
    report = engine.run(
        signal_frame=pd.DataFrame.from_records(signal_records),
        bars=pd.DataFrame.from_records(bar_records),
        funding=pd.DataFrame.from_records(funding_records),
        open_interest=pd.DataFrame(),
        signal_spec=SignalSpec(
            family="cross_sectional",
            frequency="15m",
            required_inputs=["bars", "funding", "open_interest"],
            output_type="score",
            portfolio_mode="market_neutral",
        ),
        strategy_id="test-strategy",
    )

    assert report.strategy_id == "test-strategy"
    assert report.artifact_path is not None
    for metric_name in (
        "rank_ic",
        "icir",
        "annualized_return_net",
        "sharpe",
        "max_drawdown",
        "turnover",
        "funding_pnl",
        "fee_pnl",
        "slippage_pnl",
        "capacity_proxy",
        "gross_exposure",
        "net_exposure",
    ):
        assert metric_name in report.metrics
    assert report.windows
