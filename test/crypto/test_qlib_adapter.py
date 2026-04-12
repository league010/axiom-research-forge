from __future__ import annotations

import pandas as pd

from rdagent.crypto.data.qlib_adapter import CryptoQlibDataAdapter
from rdagent.crypto.data.storage import LocalCryptoDataStore


def test_crypto_qlib_adapter_builds_provider_and_static_dataset(crypto_test_dirs):
    store = LocalCryptoDataStore()
    store.ensure_sample_market_data(periods=96 * 10, symbols=6)

    artifacts = CryptoQlibDataAdapter(store).ensure_ready()

    assert artifacts.provider_uri.exists()
    assert artifacts.base_dataset_path.exists()
    assert "cn_data" not in str(artifacts.provider_uri)
    assert (artifacts.provider_uri / "calendars" / "15min.txt").exists()
    assert (artifacts.provider_uri / "instruments" / "crypto.txt").exists()
    assert (artifacts.provider_uri / "features" / "coin1usdt" / "close.15min.bin").exists()
    instruments = {
        line.split("\t", 1)[0]
        for line in (artifacts.provider_uri / "instruments" / "crypto.txt").read_text(encoding="utf-8").splitlines()
        if line.strip()
    }
    assert artifacts.benchmark_symbol in instruments

    base_dataset = pd.read_parquet(artifacts.base_dataset_path)
    assert isinstance(base_dataset.columns, pd.MultiIndex)
    assert "feature" in base_dataset.columns.get_level_values(0)
    assert "label" in base_dataset.columns.get_level_values(0)


def test_crypto_qlib_adapter_builds_feature_group_for_generated_signals(crypto_test_dirs):
    store = LocalCryptoDataStore()
    store.ensure_sample_market_data(periods=96 * 10, symbols=4)
    adapter = CryptoQlibDataAdapter(store)
    bars = store.load_frame("market_data", "bars_15m")
    signal_frame = bars[["datetime", "symbol"]].copy()
    signal_frame["signal"] = 1.0

    signal_dataset = adapter.build_signal_dataset({"demo_signal": signal_frame})

    assert isinstance(signal_dataset.columns, pd.MultiIndex)
    assert signal_dataset.columns.get_level_values(0).tolist() == ["feature"]
    assert signal_dataset.columns.get_level_values(1).tolist() == ["demo_signal"]
    assert signal_dataset.index.names == ["datetime", "instrument"]
