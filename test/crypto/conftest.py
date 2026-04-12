from __future__ import annotations

from pathlib import Path

import pytest

from rdagent.crypto.config import CRYPTO_SETTINGS


@pytest.fixture()
def crypto_test_dirs(tmp_path: Path):
    original = {
        "base_dir": CRYPTO_SETTINGS.base_dir,
        "workspace_data_dir": CRYPTO_SETTINGS.workspace_data_dir,
        "artifacts_data_dir": CRYPTO_SETTINGS.artifacts_data_dir,
        "parquet_data_dir": CRYPTO_SETTINGS.parquet_data_dir,
        "duckdb_data_dir": CRYPTO_SETTINGS.duckdb_data_dir,
        "logs_data_dir": CRYPTO_SETTINGS.logs_data_dir,
        "reports_data_dir": CRYPTO_SETTINGS.reports_data_dir,
        "market_data_dir": CRYPTO_SETTINGS.market_data_dir,
        "feature_dir": CRYPTO_SETTINGS.feature_dir,
        "backtest_dir": CRYPTO_SETTINGS.backtest_dir,
        "strategy_dir": CRYPTO_SETTINGS.strategy_dir,
        "execution_dir": CRYPTO_SETTINGS.execution_dir,
        "metadata_dir": CRYPTO_SETTINGS.metadata_dir,
        "implementation_source_dir": CRYPTO_SETTINGS.implementation_source_dir,
        "implementation_source_dir_debug": CRYPTO_SETTINGS.implementation_source_dir_debug,
        "qlib_dir": CRYPTO_SETTINGS.qlib_dir,
        "qlib_provider_dir": CRYPTO_SETTINGS.qlib_provider_dir,
        "qlib_dataset_dir": CRYPTO_SETTINGS.qlib_dataset_dir,
    }

    base_dir = tmp_path / "crypto_platform"
    CRYPTO_SETTINGS.base_dir = base_dir
    CRYPTO_SETTINGS.workspace_data_dir = tmp_path / "data"
    CRYPTO_SETTINGS.artifacts_data_dir = CRYPTO_SETTINGS.workspace_data_dir / "artifacts"
    CRYPTO_SETTINGS.parquet_data_dir = CRYPTO_SETTINGS.workspace_data_dir / "parquet"
    CRYPTO_SETTINGS.duckdb_data_dir = CRYPTO_SETTINGS.workspace_data_dir / "duckdb"
    CRYPTO_SETTINGS.logs_data_dir = CRYPTO_SETTINGS.workspace_data_dir / "logs"
    CRYPTO_SETTINGS.reports_data_dir = CRYPTO_SETTINGS.workspace_data_dir / "reports"
    CRYPTO_SETTINGS.market_data_dir = base_dir / "market_data"
    CRYPTO_SETTINGS.feature_dir = base_dir / "features"
    CRYPTO_SETTINGS.backtest_dir = base_dir / "backtests"
    CRYPTO_SETTINGS.strategy_dir = base_dir / "strategies"
    CRYPTO_SETTINGS.execution_dir = base_dir / "execution"
    CRYPTO_SETTINGS.metadata_dir = base_dir / "metadata"
    CRYPTO_SETTINGS.implementation_source_dir = base_dir / "implementation_source_data"
    CRYPTO_SETTINGS.implementation_source_dir_debug = base_dir / "implementation_source_data_debug"
    CRYPTO_SETTINGS.qlib_dir = base_dir / "qlib"
    CRYPTO_SETTINGS.qlib_provider_dir = CRYPTO_SETTINGS.qlib_dir / "provider"
    CRYPTO_SETTINGS.qlib_dataset_dir = CRYPTO_SETTINGS.qlib_dir / "dataset"
    CRYPTO_SETTINGS.ensure_directories()

    try:
        yield base_dir
    finally:
        for key, value in original.items():
            setattr(CRYPTO_SETTINGS, key, value)
        CRYPTO_SETTINGS.ensure_directories()
