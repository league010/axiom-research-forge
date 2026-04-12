from __future__ import annotations

from pathlib import Path

import pandas as pd

from rdagent.crypto.research import CryptoFactorMiningScenario, CryptoSignalTask, RUNTIME_HELPER


def test_crypto_signal_task_exposes_runtime_contract():
    task = CryptoSignalTask(
        factor_name="funding_zscore",
        factor_description="Funding-rate cross-sectional z-score.",
        factor_formulation="zscore(funding_rate)",
    )

    info = task.get_task_information()
    assert "load_bars()" in info
    assert "load_funding()" in info
    assert "load_open_interest()" in info
    assert 'write_factor(obj, column_name="signal")' in info
    assert "Do not call or assume any other dataset helper" in info
    assert "get_universe" in info


def test_crypto_scenario_exposes_runtime_contract():
    scenario = CryptoFactorMiningScenario()

    desc = scenario.get_scenario_all_desc()
    assert "Runtime contract:" in desc
    assert "load_bars()" in desc
    assert "load_funding()" in desc
    assert "load_open_interest()" in desc
    assert "load_data" in desc
    assert "get_data" in desc


def test_runtime_helper_writes_timezone_aware_multiindex_to_parquet(tmp_path: Path):
    runtime_path = tmp_path / "crypto_factor_runtime.py"
    runtime_path.write_text(RUNTIME_HELPER, encoding="utf-8")

    namespace: dict[str, object] = {"__file__": str(runtime_path)}
    exec(RUNTIME_HELPER, namespace)

    bars = pd.DataFrame(
        {
            "datetime": pd.to_datetime(["2024-01-01T00:00:00Z", "2024-01-01T00:15:00Z"], utc=True),
            "symbol": ["BTCUSDT", "ETHUSDT"],
            "close": [42000.0, 2500.0],
        }
    )
    bars.to_parquet(tmp_path / "bars_15m.parquet")
    bars[["datetime", "symbol"]].assign(funding_rate=[0.0001, -0.0002]).to_parquet(tmp_path / "funding_15m.parquet")
    bars[["datetime", "symbol"]].assign(open_interest=[1000.0, 1200.0]).to_parquet(
        tmp_path / "open_interest_15m.parquet"
    )
    loaded_bars = namespace["load_bars"]()
    loaded_funding = namespace["load_funding"]()
    loaded_open_interest = namespace["load_open_interest"]()
    assert isinstance(loaded_bars.index, pd.MultiIndex)
    assert loaded_bars.index.names == ["datetime", "symbol"]
    assert loaded_funding.index.names == ["datetime", "symbol"]
    assert loaded_open_interest.index.names == ["datetime", "symbol"]

    index = pd.MultiIndex.from_arrays(
        [
            pd.to_datetime(["2024-01-01T00:00:00Z", "2024-01-01T00:15:00Z"], utc=True),
            ["BTCUSDT", "ETHUSDT"],
        ],
        names=["datetime", "symbol"],
    )
    signal = pd.Series([1.0, -1.0], index=index, name="signal")

    write_factor = namespace["write_factor"]
    write_factor(signal)

    result = pd.read_parquet(tmp_path / "result.parquet")
    assert isinstance(result.index, pd.MultiIndex)
    assert result.index.names == ["datetime", "symbol"]
    assert str(result.index.get_level_values("datetime").dtype) == "datetime64[ns]"


def test_runtime_helper_preserves_panel_index_for_symbol_and_cross_sectional_ops(tmp_path: Path):
    runtime_path = tmp_path / "crypto_factor_runtime.py"
    runtime_path.write_text(RUNTIME_HELPER, encoding="utf-8")

    namespace: dict[str, object] = {"__file__": str(runtime_path)}
    exec(RUNTIME_HELPER, namespace)

    datetimes = pd.date_range("2024-01-01", periods=4, freq="15min", tz="UTC")
    index = pd.MultiIndex.from_product([datetimes, ["BTCUSDT", "ETHUSDT"]], names=["datetime", "symbol"])
    close = pd.Series([100.0, 200.0, 101.0, 198.0, 103.0, 201.0, 102.0, 205.0], index=index, name="close")
    funding = pd.Series([0.0001, 0.0003, 0.0002, 0.0001, -0.0001, 0.0004, 0.0000, 0.0002], index=index)

    ret = namespace["by_symbol_pct_change"](close, periods=1)
    vol = namespace["by_symbol_rolling_std"](ret, window=2, min_periods=1)
    smooth = namespace["by_symbol_ewm_mean"](ret.fillna(0.0), span=2)
    p60 = namespace["cross_sectional_quantile"](funding, 0.6)
    funding = namespace["align_to_panel"](funding, p60)
    rank = namespace["cross_sectional_rank"](smooth)
    signal = namespace["safe_divide"](ret.fillna(0.0), vol.fillna(0.0)) * (funding < p60).astype(float) * rank.fillna(0.0)
    aligned_to_frame = namespace["align_to_panel"](funding, close.to_frame("close"))

    for series in [ret, vol, smooth, p60, rank, signal, aligned_to_frame]:
        assert isinstance(series.index, pd.MultiIndex)
        assert series.index.names == ["datetime", "symbol"]
        assert series.index.nlevels == 2
        assert str(series.index.get_level_values("datetime").dtype) == "datetime64[ns]"
        assert series.index.equals(close.index.set_levels(close.index.levels[0].tz_localize(None), level="datetime"))

    namespace["write_factor"](signal.fillna(0.0))
    result = pd.read_parquet(tmp_path / "result.parquet")
    assert result.index.names == ["datetime", "symbol"]
    assert result.shape == (8, 1)
