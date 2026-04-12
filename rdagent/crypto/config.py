from __future__ import annotations

from pathlib import Path

from pydantic_settings import SettingsConfigDict

from rdagent.core.conf import ExtendedBaseSettings


class CryptoSettings(ExtendedBaseSettings):
    model_config = SettingsConfigDict(env_prefix="CRYPTO_", protected_namespaces=())

    base_dir: Path = Path.cwd() / "git_ignore_folder" / "crypto_platform"
    workspace_data_dir: Path = Path.cwd() / "data"
    artifacts_data_dir: Path = workspace_data_dir / "artifacts"
    parquet_data_dir: Path = workspace_data_dir / "parquet"
    duckdb_data_dir: Path = workspace_data_dir / "duckdb"
    logs_data_dir: Path = workspace_data_dir / "logs"
    reports_data_dir: Path = workspace_data_dir / "reports"
    market_data_dir: Path = base_dir / "market_data"
    feature_dir: Path = base_dir / "features"
    backtest_dir: Path = base_dir / "backtests"
    strategy_dir: Path = base_dir / "strategies"
    execution_dir: Path = base_dir / "execution"
    metadata_dir: Path = base_dir / "metadata"
    implementation_source_dir: Path = base_dir / "implementation_source_data"
    implementation_source_dir_debug: Path = base_dir / "implementation_source_data_debug"
    qlib_dir: Path = base_dir / "qlib"
    qlib_provider_dir: Path = qlib_dir / "provider"
    qlib_dataset_dir: Path = qlib_dir / "dataset"

    binance_rest_base: str = "https://fapi.binance.com"
    binance_spot_rest_base: str = "https://api.binance.com"
    binance_spot_demo_rest_base: str = "https://demo-api.binance.com/api"
    binance_spot_testnet_rest_base: str = "https://testnet.binance.vision/api"
    binance_coinm_rest_base: str = "https://dapi.binance.com"
    binance_ws_base: str = "wss://fstream.binance.com/ws"
    binance_testnet_rest_base: str = "https://demo-fapi.binance.com"

    default_frequency: str = "15m"
    qlib_frequency: str = "15min"
    qlib_market_name: str = "crypto"
    qlib_benchmark_symbol: str = "BTCUSDT"
    qlib_region: str = "us"
    universe_top_n: int = 100
    min_listing_days: int = 30
    adv_lookback_days: int = 30

    maker_fee_bps: float = 2.0
    taker_fee_bps: float = 5.0
    default_slippage_bps: float = 3.0
    default_initial_capital: float = 100000.0
    max_leverage: float = 3.0
    min_order_notional: float = 5.0

    live_trading_enabled: bool = False
    research_with_knowledge: bool = False
    default_paper_mode: str = "local"
    api_host: str = "0.0.0.0"
    api_port: int = 18081
    worker_poll_seconds: int = 5
    postgres_url: str = "postgresql+psycopg://rdagent:rdagent@localhost:5432/rdagent_crypto"
    redis_url: str = "redis://localhost:6379/0"
    metadata_backend: str = "file"
    metadata_dual_write: bool = True
    metadata_explicit_namespaces: str = (
        "datasets,research_runs,model_runs,paper_jobs,tasks,artifact_manifests,event_records"
    )

    def ensure_directories(self) -> None:
        for path in (
            self.base_dir,
            self.workspace_data_dir,
            self.artifacts_data_dir,
            self.parquet_data_dir,
            self.duckdb_data_dir,
            self.logs_data_dir,
            self.reports_data_dir,
            self.market_data_dir,
            self.feature_dir,
            self.backtest_dir,
            self.strategy_dir,
            self.execution_dir,
            self.metadata_dir,
            self.implementation_source_dir,
            self.implementation_source_dir_debug,
            self.qlib_dir,
            self.qlib_provider_dir,
            self.qlib_dataset_dir,
        ):
            path.mkdir(parents=True, exist_ok=True)


CRYPTO_SETTINGS = CryptoSettings()
CRYPTO_SETTINGS.ensure_directories()
