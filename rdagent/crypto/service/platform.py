from __future__ import annotations

import importlib.util
import math
import os
from pathlib import Path
from typing import Any
from uuid import uuid4

import pandas as pd
import requests

from rdagent.crypto.backtest.bar_engine import BarPortfolioEngine
from rdagent.crypto.backtest.event_engine import EventExecutionEngine
from rdagent.crypto.config import CRYPTO_SETTINGS
from rdagent.crypto.contracts import (
    ApprovalBatch,
    DatasetSnapshot,
    ExecutionPlan,
    ModelRun,
    PaperResearchJob,
    ResearchRun,
    SignalSpec,
    StrategyRecord,
    utc_now_iso,
)
from rdagent.crypto.data.availability import (
    DEFAULT_DATA_TYPES,
    build_coverage_report,
    compute_availability,
    validate_dataset_coverage,
    validate_research_market_support,
    validate_time_splits,
)
from rdagent.crypto.data.binance import BinanceMarketDataAdapter
from rdagent.crypto.data.download import build_backfill_plan, clean_downloaded_data, download_tier_data
from rdagent.crypto.analysis.statistical import statistical_diagnostics
from rdagent.crypto.data.readiness import readiness_from_availability, readiness_summary
from rdagent.crypto.data.snapshot_storage import derive_snapshot_version, freeze_snapshot, materialization_record
from rdagent.crypto.data.storage import LocalCryptoDataStore
from rdagent.crypto.execution.adapters import (
    LiveExecutionAdapter,
    PaperExecutionAdapter,
    SpotDemoExecutionAdapter,
    SpotTestnetExecutionAdapter,
    TestnetExecutionAdapter,
)
from rdagent.crypto.execution.order_events import order_event
from rdagent.crypto.execution.order_state_machine import transition_order
from rdagent.crypto.execution.reconcile import execution_feedback_artifact
from rdagent.crypto.papers.runner import PaperJobRunner
from rdagent.crypto.risk.kill_switch import KillSwitch
from rdagent.crypto.service.artifacts import ArtifactRegistry
from rdagent.crypto.service.collaboration import CollaborationService
from rdagent.crypto.service.events import EventLogService
from rdagent.crypto.service.factor_lab import FactorLabService
from rdagent.crypto.service.ideas import IdeaResearchService
from rdagent.crypto.service.orchestrator import RunOrchestrator
from rdagent.crypto.service.research_setup import ResearchSetupService
from rdagent.crypto.service.run_runners import FactorRunRunner, ModelRunRunner
from rdagent.crypto.service.storage import MetadataStore, build_metadata_store, build_state_store
from rdagent.crypto.service.task_state import TaskStateManager
from rdagent.crypto.utils import read_json, write_json


class CryptoPlatformService:
    job_queue_name = "crypto:jobs"

    def __init__(
        self,
        metadata_store: MetadataStore | None = None,
        state_store=None,
    ) -> None:
        self.repo = metadata_store or build_metadata_store()
        self.state_store = state_store or build_state_store()
        self.store = LocalCryptoDataStore()
        self.bar_engine = BarPortfolioEngine()
        self.event_engine = EventExecutionEngine()
        self.event_log = EventLogService(self.repo)
        self.artifacts = ArtifactRegistry(self.repo)
        self.collaboration = CollaborationService(self.repo)
        self.ideas = IdeaResearchService(self)
        self.research_setup = ResearchSetupService(self)
        self.factor_lab = FactorLabService(self)
        self.task_state = TaskStateManager(self.repo, self.state_store, self.job_queue_name)
        self.orchestrator = RunOrchestrator(self.repo, self.task_state, self.event_log, self.artifacts)
        self.factor_runner = FactorRunRunner()
        self.model_runner = ModelRunRunner()
        self.paper_runner = PaperJobRunner()
        self.kill_switch = KillSwitch()

    @staticmethod
    def _new_trace_id() -> str:
        return f"trace_{uuid4().hex}"

    @staticmethod
    def _resolve_task_owner(task_type: str, payload: dict[str, Any]) -> tuple[str | None, str | None]:
        mapping = {
            "research_run": ("research_run", payload.get("research_run_id")),
            "model_run": ("model_run", payload.get("model_run_id")),
            "paper_job": ("paper_job", payload.get("paper_job_id")),
            "run": ("execution_plan", payload.get("plan_id")),
        }
        return mapping.get(task_type, (None, None))

    @staticmethod
    def _error_retryable_from_exception(exc: Exception) -> bool:
        text = repr(exc).lower()
        return any(token in text for token in ("timeout", "temporarily", "too many requests", "rate limit", "quota"))

    def _register_run_artifacts(self, *, owner_type: str, owner_id: str, record: dict[str, Any]) -> None:
        self.artifacts.register(
            artifact_type="run_summary",
            owner_type=owner_type,
            owner_id=owner_id,
            uri=f"metadata://{owner_type}s/{owner_id}",
            payload=record,
            trace_id=record.get("trace_id"),
            meta={"status": record.get("status"), "current_step": record.get("current_step")},
        )
        self.artifacts.register(
            artifact_type="run_report",
            owner_type=owner_type,
            owner_id=owner_id,
            uri=f"metadata://reports/{owner_type}/{owner_id}",
            payload={"summary": record.get("metadata", {}).get("result_summary"), "status": record.get("status")},
            trace_id=record.get("trace_id"),
            meta={"category": "report"},
        )

    def universe(self) -> dict:
        self.store.ensure_sample_market_data()
        payload = read_json(CRYPTO_SETTINGS.metadata_dir / "current_universe.json", None)
        if payload is not None:
            return payload
        bars = self.store.load_frame("market_data", "bars_15m")
        symbols = sorted(bars["symbol"].unique().tolist())[: CRYPTO_SETTINGS.universe_top_n]
        payload = {"symbols": symbols, "updated_at": utc_now_iso(), "source": "local-store"}
        write_json(CRYPTO_SETTINGS.metadata_dir / "current_universe.json", payload)
        return payload

    def health(self, live_llm: bool = False) -> dict:
        from rdagent.app.utils.health_check import health_snapshot

        return health_snapshot(check_env=True, check_docker=False, check_ports=True, live_llm=live_llm)

    def markets(self, use_cache: bool = True) -> list[dict]:
        if use_cache:
            cached = self.repo.load_records("markets")
            if cached:
                return cached
        markets = BinanceMarketDataAdapter().discover_markets()
        self.repo.save_records("markets", markets)
        return markets

    def _market_index(self) -> dict[tuple[str, str], dict]:
        return {(item["market_type"], item["symbol"]): item for item in self.markets() if item.get("symbol")}

    def probe_availability(self, payload: dict | None = None) -> dict:
        payload = payload or {}
        market_types = payload.get("market_types") or ["usdt_m_perp"]
        symbols = payload.get("symbols") or []
        data_types = payload.get("data_types") or DEFAULT_DATA_TYPES
        requested_start = payload.get("start")
        requested_end = payload.get("end")
        index = self._market_index()

        selected_markets = [
            market
            for (market_type, symbol), market in index.items()
            if market_type in set(market_types) and (not symbols or symbol in set(symbols))
        ]
        if not selected_markets:
            raise ValueError("No matching markets found for availability probe.")

        rows: list[dict] = []
        for market in selected_markets:
            for data_type in data_types:
                rows.append(compute_availability(market, data_type, requested_start, requested_end))
        for row in rows:
            self.repo.append_record("data_availability", row)
        coverage = build_coverage_report(rows, requested_start, requested_end)
        self.repo.append_record("coverage_reports", coverage)
        readiness = [readiness_from_availability(row) for row in rows]
        for record in readiness:
            self.repo.append_record("data_readiness", record)
        return {
            "availability": rows,
            "coverage": coverage,
            "readiness": readiness,
            "readiness_summary": readiness_summary(readiness),
        }

    def list_availability(self) -> list[dict]:
        return self.repo.load_records("data_availability")

    def list_readiness(self, dataset_id: str | None = None) -> dict:
        records = self.repo.load_records("data_readiness")
        if dataset_id:
            records = [record for record in records if str(record.get("dataset_id")) == str(dataset_id)]
        return {"readiness": records, "summary": readiness_summary(records)}

    def coverage(self, dataset_id: str | None = None) -> dict:
        reports = self.repo.load_records("coverage_reports")
        if dataset_id:
            reports = [report for report in reports if report.get("dataset_id") == dataset_id]
        if reports:
            return reports[-1]
        rows = self.repo.load_records("data_availability")
        return build_coverage_report(rows, None, None, dataset_id=dataset_id)

    def create_dataset(self, payload: dict) -> dict:
        dataset_id = payload.get("dataset_id") or uuid4().hex
        name = payload.get("name") or f"crypto-dataset-{dataset_id[:8]}"
        requested_start = payload.get("start")
        requested_end = payload.get("end")
        probe = self.probe_availability(
            {
                "market_types": payload.get("market_types") or ["usdt_m_perp"],
                "symbols": payload.get("symbols") or [],
                "data_types": payload.get("data_types") or ["bars", "funding", "open_interest"],
                "start": requested_start,
                "end": requested_end,
            }
        )
        coverage = build_coverage_report(
            probe["availability"],
            requested_start,
            requested_end,
            dataset_id=dataset_id,
        )
        self.repo.append_record("coverage_reports", coverage)
        readiness = [
            readiness_from_availability(row, dataset_id=dataset_id, downloaded=True, validated=True)
            for row in probe["availability"]
        ]
        for record in readiness:
            self.repo.append_record("data_readiness", record)
        dataset = DatasetSnapshot(
            dataset_id=dataset_id,
            name=name,
            venue="binance",
            market_types=payload.get("market_types") or ["usdt_m_perp"],
            symbols=payload.get("symbols") or sorted({row["symbol"] for row in probe["availability"]}),
            data_types=payload.get("data_types") or ["bars", "funding", "open_interest"],
            requested_range={"start": requested_start, "end": requested_end},
            actual_range=coverage["actual_range"],
            coverage_report=coverage,
            created_at=utc_now_iso(),
            status="frozen",
            metadata={**payload.get("metadata", {}), "frozen": True, "readiness_summary": readiness_summary(readiness)},
        ).to_dict()
        dataset = freeze_snapshot(dataset)
        return self.repo.append_record("datasets", dataset)

    def list_datasets(self) -> list[dict]:
        return sorted(self.repo.load_records("datasets"), key=lambda item: item.get("created_at") or "", reverse=True)

    def get_dataset(self, dataset_id: str) -> dict:
        return self.repo.get_record("datasets", "dataset_id", dataset_id)

    def derive_dataset(self, dataset_id: str, patch: dict[str, Any]) -> dict:
        return self.repo.append_record("datasets", derive_snapshot_version(self.get_dataset(dataset_id), patch))

    def materialize_feature_label(
        self,
        dataset_id: str,
        *,
        materialization_type: str,
        uri: str,
        columns: list[str],
        artifact_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict:
        self.get_dataset(dataset_id)
        record = materialization_record(
            snapshot_id=dataset_id,
            materialization_type=materialization_type,
            uri=uri,
            columns=columns,
            artifact_id=artifact_id,
            metadata=metadata,
        )
        return self.repo.append_record("feature_materializations", record)

    def list_materializations(self, dataset_id: str) -> list[dict]:
        self.get_dataset(dataset_id)
        return [
            record
            for record in self.repo.load_records("feature_materializations")
            if str(record.get("snapshot_id")) == str(dataset_id)
        ]

    def _write_strategy_code(self, strategy_id: str, code: str) -> Path:
        target = CRYPTO_SETTINGS.strategy_dir / f"{strategy_id}.py"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(code, encoding="utf-8")
        return target

    def register_strategy(self, payload: dict) -> dict:
        strategy_id = payload.get("strategy_id") or uuid4().hex
        signal_spec = SignalSpec(**payload["signal_spec"])
        code = payload.get("code") or self.default_strategy_code(signal_spec)
        code_path = self._write_strategy_code(strategy_id, code)
        record = StrategyRecord(
            strategy_id=strategy_id,
            name=payload["name"],
            version=payload.get("version", "v1"),
            signal_spec=signal_spec,
            code_path=str(code_path),
            status="registered",
            created_at=utc_now_iso(),
            metadata=payload.get("metadata", {}),
        ).to_dict()
        return self.repo.append_record("strategies", record)

    def list_strategies(self) -> list[dict]:
        return sorted(self.repo.load_records("strategies"), key=lambda item: item.get("created_at") or "", reverse=True)

    def get_strategy(self, strategy_id: str) -> dict:
        return self.repo.get_record("strategies", "strategy_id", strategy_id)

    def default_strategy_code(self, signal_spec: SignalSpec) -> str:
        return """import pandas as pd

def generate_signal(context):
    bars = context["bars"].copy()
    bars["datetime"] = pd.to_datetime(bars["datetime"], utc=True)
    bars = bars.sort_values(["symbol", "datetime"])
    bars["ret_4"] = bars.groupby("symbol")["close"].pct_change(4)
    bars["vol_16"] = bars.groupby("symbol")["close"].pct_change().rolling(16).std().reset_index(level=0, drop=True)
    bars["signal"] = bars["ret_4"] / (bars["vol_16"].replace(0, pd.NA))
    return bars[["datetime", "symbol", "signal"]].dropna()
"""

    def _load_strategy_callable(self, strategy: dict):
        code_path = Path(strategy["code_path"])
        module_name = f"crypto_strategy_{strategy['strategy_id']}"
        spec = importlib.util.spec_from_file_location(module_name, code_path)
        if spec is None or spec.loader is None:
            raise ImportError(f"Unable to load strategy code from {code_path}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        if not hasattr(module, "generate_signal"):
            raise AttributeError("Strategy code must define generate_signal(context).")
        return module.generate_signal

    def _filter_dataset_frame(self, frame: pd.DataFrame, dataset: dict | None) -> pd.DataFrame:
        if dataset is None or frame.empty:
            return frame
        result = frame.copy()
        symbols = set(dataset.get("symbols") or [])
        if symbols and "symbol" in result.columns:
            result = result[result["symbol"].isin(symbols)]
        start = dataset.get("actual_range", {}).get("start")
        end = dataset.get("actual_range", {}).get("end")
        if "datetime" in result.columns and (start or end):
            datetimes = pd.to_datetime(result["datetime"], utc=True)
            if start:
                result = result[datetimes >= pd.to_datetime(start, utc=True)]
                datetimes = pd.to_datetime(result["datetime"], utc=True)
            if end:
                result = result[datetimes <= pd.to_datetime(end, utc=True)]
        return result

    def _load_bundle_frame(
        self,
        *,
        dataset: dict | None,
        cleaned_name: str,
        raw_name: str,
        market_name: str,
    ) -> pd.DataFrame:
        candidates: list[pd.DataFrame | None] = []
        if dataset is not None:
            candidates.extend(
                [
                    self.store.try_load_frame("cleaned_data", cleaned_name),
                    self.store.try_load_frame("raw_data", raw_name),
                ]
            )
        candidates.append(self.store.try_load_frame("market_data", market_name))
        for frame in candidates:
            if frame is None or frame.empty:
                continue
            filtered = self._filter_dataset_frame(frame, dataset)
            if not filtered.empty:
                return filtered
        return pd.DataFrame()

    def _load_market_bundle(self, dataset_id: str | None = None) -> dict[str, pd.DataFrame]:
        self.store.ensure_sample_market_data()
        dataset = self.get_dataset(dataset_id) if dataset_id else None
        return {
            "bars": self._load_bundle_frame(
                dataset=dataset,
                cleaned_name="cleaned_bars",
                raw_name="raw_bars",
                market_name="bars_15m",
            ),
            "funding": self._load_bundle_frame(
                dataset=dataset,
                cleaned_name="cleaned_funding",
                raw_name="raw_funding",
                market_name="funding_15m",
            ),
            "open_interest": self._load_bundle_frame(
                dataset=dataset,
                cleaned_name="cleaned_open_interest",
                raw_name="raw_open_interest",
                market_name="open_interest_15m",
            ),
        }

    def _build_rebalance_orders(self, strategy: dict, signal_frame: pd.DataFrame) -> list[dict]:
        spec = SignalSpec(**strategy["signal_spec"])
        latest_ts = pd.to_datetime(signal_frame["datetime"], utc=True).max()
        latest = signal_frame[pd.to_datetime(signal_frame["datetime"], utc=True) == latest_ts].copy()
        latest = latest.sort_values("signal", ascending=False)
        bars = self._load_market_bundle()["bars"]
        latest_prices = (
            bars[pd.to_datetime(bars["datetime"], utc=True) == pd.to_datetime(latest_ts, utc=True)][["symbol", "close"]]
            .drop_duplicates("symbol")
            .set_index("symbol")["close"]
        )
        picks = latest.head(5)
        shorts = latest.tail(5)
        notional = CRYPTO_SETTINGS.default_initial_capital / 10
        orders: list[dict] = []

        for _, row in picks.iterrows():
            price = float(latest_prices.get(row["symbol"], 0.0))
            if price <= 0:
                continue
            orders.append(
                {
                    "order_id": uuid4().hex,
                    "strategy_id": strategy["strategy_id"],
                    "symbol": row["symbol"],
                    "side": "BUY",
                    "quantity": round(notional / price, 6),
                    "price": price,
                    "order_type": "MARKET",
                }
            )

        if spec.portfolio_mode == "market_neutral":
            for _, row in shorts.iterrows():
                price = float(latest_prices.get(row["symbol"], 0.0))
                if price <= 0:
                    continue
                orders.append(
                    {
                        "order_id": uuid4().hex,
                        "strategy_id": strategy["strategy_id"],
                        "symbol": row["symbol"],
                        "side": "SELL",
                        "quantity": round(notional / price, 6),
                        "price": price,
                        "order_type": "MARKET",
                    }
                )
        return orders

    @staticmethod
    def _spot_testnet_reference_price(symbol: str) -> float:
        response = requests.get(
            f"{CRYPTO_SETTINGS.binance_spot_testnet_rest_base.rstrip('/')}/v3/ticker/price",
            params={"symbol": symbol},
            timeout=10,
        )
        response.raise_for_status()
        return float(response.json()["price"])

    @staticmethod
    def _spot_testnet_symbol_rules(symbol: str) -> dict[str, float]:
        defaults = {
            "tick_size": 0.01,
            "step_size": 0.00001,
            "min_qty": 0.00001,
            "min_notional": float(CRYPTO_SETTINGS.min_order_notional),
            "bid_multiplier_down": 0.55,
            "bid_multiplier_up": 1.95,
            "ask_multiplier_down": 0.55,
            "ask_multiplier_up": 1.95,
        }
        try:
            response = requests.get(
                f"{CRYPTO_SETTINGS.binance_spot_testnet_rest_base.rstrip('/')}/v3/exchangeInfo",
                params={"symbol": symbol},
                timeout=10,
            )
            response.raise_for_status()
            symbol_info = (response.json().get("symbols") or [{}])[0]
            filters = {item.get("filterType"): item for item in symbol_info.get("filters", [])}
            percent_filter = filters.get("PERCENT_PRICE_BY_SIDE", {})
            notional_filter = filters.get("NOTIONAL") or filters.get("MIN_NOTIONAL", {})
            lot_filter = filters.get("LOT_SIZE", {})
            price_filter = filters.get("PRICE_FILTER", {})
            return {
                "tick_size": float(price_filter.get("tickSize") or defaults["tick_size"]),
                "step_size": float(lot_filter.get("stepSize") or defaults["step_size"]),
                "min_qty": float(lot_filter.get("minQty") or defaults["min_qty"]),
                "min_notional": float(notional_filter.get("minNotional") or defaults["min_notional"]),
                "bid_multiplier_down": float(percent_filter.get("bidMultiplierDown") or defaults["bid_multiplier_down"]),
                "bid_multiplier_up": float(percent_filter.get("bidMultiplierUp") or defaults["bid_multiplier_up"]),
                "ask_multiplier_down": float(percent_filter.get("askMultiplierDown") or defaults["ask_multiplier_down"]),
                "ask_multiplier_up": float(percent_filter.get("askMultiplierUp") or defaults["ask_multiplier_up"]),
            }
        except Exception:
            return defaults

    @staticmethod
    def _futures_testnet_symbol_rules(symbol: str) -> dict[str, float]:
        defaults = {
            "tick_size": 0.1,
            "step_size": 0.0001,
            "min_qty": 0.0001,
            "min_notional": 100.0,
            "multiplier_down": 0.955,
            "multiplier_up": 1.045,
        }
        try:
            response = requests.get(
                f"{CRYPTO_SETTINGS.binance_testnet_rest_base.rstrip('/')}/fapi/v1/exchangeInfo",
                params={"symbol": symbol},
                timeout=10,
            )
            response.raise_for_status()
            symbol_info = (response.json().get("symbols") or [{}])[0]
            filters = {item.get("filterType"): item for item in symbol_info.get("filters", [])}
            percent_filter = filters.get("PERCENT_PRICE", {})
            notional_filter = filters.get("MIN_NOTIONAL", {})
            lot_filter = filters.get("LOT_SIZE", {})
            price_filter = filters.get("PRICE_FILTER", {})
            return {
                "tick_size": float(price_filter.get("tickSize") or defaults["tick_size"]),
                "step_size": float(lot_filter.get("stepSize") or defaults["step_size"]),
                "min_qty": float(lot_filter.get("minQty") or defaults["min_qty"]),
                "min_notional": float(notional_filter.get("notional") or defaults["min_notional"]),
                "multiplier_down": float(percent_filter.get("multiplierDown") or defaults["multiplier_down"]),
                "multiplier_up": float(percent_filter.get("multiplierUp") or defaults["multiplier_up"]),
            }
        except Exception:
            return defaults

    @staticmethod
    def _increment_precision(increment: float) -> int:
        if increment <= 0:
            return 8
        text = f"{increment:.12f}".rstrip("0")
        if "." not in text:
            return 0
        return len(text.split(".", 1)[1])

    @staticmethod
    def _round_to_increment(value: float, increment: float, *, direction: str) -> float:
        if increment <= 0:
            return value
        scaled = value / increment
        if direction == "down":
            units = math.floor(scaled + 1e-12)
        elif direction == "up":
            units = math.ceil(scaled - 1e-12)
        else:
            units = round(scaled)
        return round(units * increment, CryptoPlatformService._increment_precision(increment))

    def _build_spot_testnet_minimal_orders(self, payload: dict) -> list[dict]:
        symbol = str(payload.get("symbol") or "BTCUSDT").upper()
        side = str(payload.get("side") or "BUY").upper()
        notional_usdt = float(payload.get("notional_usdt") or 15.0)
        rules = self._spot_testnet_symbol_rules(symbol)
        default_multiplier = 0.9 if side == "BUY" else 1.1
        requested_multiplier = payload.get("price_multiplier")
        price_multiplier = float(requested_multiplier if requested_multiplier is not None else default_multiplier)
        lower_bound = rules["bid_multiplier_down"] if side == "BUY" else rules["ask_multiplier_down"]
        upper_bound = rules["bid_multiplier_up"] if side == "BUY" else rules["ask_multiplier_up"]
        span = max(upper_bound - lower_bound, 0.02)
        cushion = min(0.05, span / 4)
        lower_safe = lower_bound + cushion
        upper_safe = upper_bound - cushion if upper_bound - lower_bound > cushion * 2 else upper_bound
        price_multiplier = min(max(price_multiplier, lower_safe), upper_safe)
        strategy_id = payload.get("strategy_id") or "spot_testnet_minimal"
        reference_price = self._spot_testnet_reference_price(symbol)
        raw_price = reference_price * price_multiplier
        limit_price = self._round_to_increment(
            raw_price,
            rules["tick_size"],
            direction="down" if side == "BUY" else "up",
        )
        min_quantity_for_notional = rules["min_notional"] / max(limit_price, 1e-9)
        target_quantity = max(notional_usdt / max(reference_price, 1e-9), rules["min_qty"], min_quantity_for_notional)
        quantity = self._round_to_increment(target_quantity, rules["step_size"], direction="up")
        return [
            {
                "order_id": uuid4().hex,
                "strategy_id": strategy_id,
                "symbol": symbol,
                "side": side,
                "quantity": quantity,
                "price": limit_price,
                "order_type": "LIMIT",
                "time_in_force": "GTC",
                "metadata": {
                    "reference_price": reference_price,
                    "notional_usdt": notional_usdt,
                    "applied_price_multiplier": price_multiplier,
                    "tick_size": rules["tick_size"],
                    "step_size": rules["step_size"],
                    "execution_channel": "spot_testnet_minimal",
                },
            }
        ]

    @staticmethod
    def _futures_testnet_reference_price(symbol: str) -> float:
        response = requests.get(
            f"{CRYPTO_SETTINGS.binance_testnet_rest_base.rstrip('/')}/fapi/v1/ticker/price",
            params={"symbol": symbol},
            timeout=10,
        )
        response.raise_for_status()
        return float(response.json()["price"])

    def _build_futures_testnet_minimal_orders(self, payload: dict) -> list[dict]:
        symbol = str(payload.get("symbol") or "BTCUSDT").upper()
        side = str(payload.get("side") or "BUY").upper()
        notional_usdt = float(payload.get("notional_usdt") or 120.0)
        rules = self._futures_testnet_symbol_rules(symbol)
        default_multiplier = 0.98 if side == "BUY" else 1.02
        requested_multiplier = payload.get("price_multiplier")
        price_multiplier = float(requested_multiplier if requested_multiplier is not None else default_multiplier)
        lower_bound = rules["multiplier_down"]
        upper_bound = rules["multiplier_up"]
        span = max(upper_bound - lower_bound, 0.002)
        cushion = min(0.005, span / 4)
        lower_safe = lower_bound + cushion
        upper_safe = upper_bound - cushion if upper_bound - lower_bound > cushion * 2 else upper_bound
        price_multiplier = min(max(price_multiplier, lower_safe), upper_safe)
        strategy_id = payload.get("strategy_id") or "futures_testnet_minimal"
        reference_price = self._futures_testnet_reference_price(symbol)
        raw_price = reference_price * price_multiplier
        limit_price = self._round_to_increment(
            raw_price,
            rules["tick_size"],
            direction="down" if side == "BUY" else "up",
        )
        min_quantity_for_notional = rules["min_notional"] / max(limit_price, 1e-9)
        target_quantity = max(notional_usdt / max(reference_price, 1e-9), rules["min_qty"], min_quantity_for_notional)
        quantity = self._round_to_increment(target_quantity, rules["step_size"], direction="up")
        return [
            {
                "order_id": uuid4().hex,
                "strategy_id": strategy_id,
                "symbol": symbol,
                "side": side,
                "quantity": quantity,
                "price": limit_price,
                "order_type": "LIMIT",
                "time_in_force": "GTC",
                "metadata": {
                    "reference_price": reference_price,
                    "notional_usdt": notional_usdt,
                    "applied_price_multiplier": price_multiplier,
                    "tick_size": rules["tick_size"],
                    "step_size": rules["step_size"],
                    "execution_channel": "futures_testnet_minimal",
                },
            }
        ]

    def _risk_checks(self, orders: list[dict]) -> dict:
        total_notional = sum(float(order["price"]) * float(order["quantity"]) for order in orders)
        per_symbol_ok = all(
            float(order["price"]) * float(order["quantity"]) >= CRYPTO_SETTINGS.min_order_notional for order in orders
        )
        leverage_ok = total_notional <= CRYPTO_SETTINGS.default_initial_capital * CRYPTO_SETTINGS.max_leverage
        return {
            "pass": bool(per_symbol_ok and leverage_ok),
            "max_strategy_notional": CRYPTO_SETTINGS.default_initial_capital * CRYPTO_SETTINGS.max_leverage,
            "total_notional": total_notional,
            "per_symbol_ok": per_symbol_ok,
            "leverage_ok": leverage_ok,
            "kill_switch": False,
        }

    def _adapter_for_mode(self, mode: str):
        if mode == "paper":
            bars = self._load_market_bundle()["bars"]
            latest_ts = pd.to_datetime(bars["datetime"], utc=True).max()
            latest_prices = (
                bars[pd.to_datetime(bars["datetime"], utc=True) == latest_ts][["symbol", "close"]]
                .drop_duplicates("symbol")
                .set_index("symbol")["close"]
            )
            return PaperExecutionAdapter(latest_prices=latest_prices)

        if mode == "testnet":
            api_key = os.environ.get("BINANCE_TESTNET_API_KEY", "")
            api_secret = os.environ.get("BINANCE_TESTNET_API_SECRET", "")
            if not api_key or not api_secret:
                raise EnvironmentError("BINANCE_TESTNET_API_KEY and BINANCE_TESTNET_API_SECRET are required.")
            return TestnetExecutionAdapter(
                api_key=api_key,
                api_secret=api_secret,
                base_url=CRYPTO_SETTINGS.binance_testnet_rest_base,
            )

        if mode == "spot_demo":
            api_key = os.environ.get("BINANCE_SPOT_DEMO_API_KEY", "")
            api_secret = os.environ.get("BINANCE_SPOT_DEMO_API_SECRET", "")
            if not api_key or not api_secret:
                raise EnvironmentError("BINANCE_SPOT_DEMO_API_KEY and BINANCE_SPOT_DEMO_API_SECRET are required.")
            return SpotDemoExecutionAdapter(
                api_key=api_key,
                api_secret=api_secret,
                base_url=os.environ.get("CRYPTO_BINANCE_SPOT_DEMO_REST_BASE", CRYPTO_SETTINGS.binance_spot_demo_rest_base),
            )

        if mode == "spot_testnet":
            api_key = os.environ.get("BINANCE_SPOT_TESTNET_API_KEY", "") or os.environ.get("BINANCE_SPOT_DEMO_API_KEY", "")
            api_secret = os.environ.get("BINANCE_SPOT_TESTNET_API_SECRET", "") or os.environ.get("BINANCE_SPOT_DEMO_API_SECRET", "")
            if not api_key or not api_secret:
                raise EnvironmentError("BINANCE_SPOT_TESTNET_API_KEY and BINANCE_SPOT_TESTNET_API_SECRET are required.")
            return SpotTestnetExecutionAdapter(
                api_key=api_key,
                api_secret=api_secret,
                base_url=os.environ.get("CRYPTO_BINANCE_SPOT_TESTNET_REST_BASE", CRYPTO_SETTINGS.binance_spot_testnet_rest_base),
            )

        api_key = os.environ.get("BINANCE_API_KEY", "")
        api_secret = os.environ.get("BINANCE_API_SECRET", "")
        if not api_key or not api_secret:
            raise EnvironmentError("BINANCE_API_KEY and BINANCE_API_SECRET are required.")
        return LiveExecutionAdapter(api_key=api_key, api_secret=api_secret, base_url=CRYPTO_SETTINGS.binance_rest_base)

    def _sync_backfill(self, payload: dict) -> dict:
        adapter = BinanceMarketDataAdapter()
        return adapter.backfill_usdt_perpetual(
            days=int(payload.get("days", 30)),
            universe_top_n=payload.get("top_n"),
            debug_snapshot=bool(payload.get("debug_snapshot", True)),
        )

    def _sync_run_backtest(self, payload: dict) -> dict:
        strategy = self.get_strategy(payload["strategy_id"])
        signal_spec = SignalSpec(**strategy["signal_spec"])
        market_bundle = self._load_market_bundle(payload.get("dataset_id"))
        generate_signal = self._load_strategy_callable(strategy)
        signal_frame = generate_signal(market_bundle)
        if not isinstance(signal_frame, pd.DataFrame):
            raise TypeError("generate_signal(context) must return a pandas DataFrame.")

        if signal_spec.family == "microstructure":
            report = self.event_engine.run(
                signal_frame=signal_frame,
                trades=payload.get("trades"),
                order_book=payload.get("order_book"),
                signal_spec=signal_spec,
                strategy_id=strategy["strategy_id"],
            )
        else:
            report = self.bar_engine.run(
                signal_frame=signal_frame,
                bars=market_bundle["bars"],
                funding=market_bundle["funding"],
                open_interest=market_bundle["open_interest"],
                signal_spec=signal_spec,
                strategy_id=strategy["strategy_id"],
            )
        record = report.to_dict()
        if payload.get("dataset_id"):
            record["dataset_id"] = payload["dataset_id"]
        self.repo.append_record("backtests", record)
        return record

    def _sync_create_run(self, payload: dict, mode: str) -> dict:
        if mode == "testnet" and not payload.get("strategy_id"):
            strategy_id = payload.get("strategy_id") or "futures_testnet_minimal"
            orders = self._build_futures_testnet_minimal_orders({**payload, "strategy_id": strategy_id})
            risk_checks = self._risk_checks(orders)
            plan = ExecutionPlan(
                plan_id=uuid4().hex,
                strategy_id=strategy_id,
                mode=mode,
                rebalance_ts=utc_now_iso(),
                orders=orders,
                risk_checks=risk_checks,
                created_at=utc_now_iso(),
            )
            approval = ApprovalBatch(
                approval_id=uuid4().hex,
                plan_id=plan.plan_id,
                strategy_id=strategy_id,
                mode=mode,
                payload=plan.to_dict(),
                created_at=utc_now_iso(),
            )
            self.repo.append_record("execution_plans", plan.to_dict())
            self.repo.append_record("approvals", approval.to_dict())
            return {"plan": plan.to_dict(), "approval": approval.to_dict()}

        if mode == "spot_testnet":
            strategy_id = payload.get("strategy_id") or "spot_testnet_minimal"
            orders = self._build_spot_testnet_minimal_orders({**payload, "strategy_id": strategy_id})
            risk_checks = self._risk_checks(orders)
            plan = ExecutionPlan(
                plan_id=uuid4().hex,
                strategy_id=strategy_id,
                mode=mode,
                rebalance_ts=utc_now_iso(),
                orders=orders,
                risk_checks=risk_checks,
                created_at=utc_now_iso(),
            )
            approval = ApprovalBatch(
                approval_id=uuid4().hex,
                plan_id=plan.plan_id,
                strategy_id=strategy_id,
                mode=mode,
                payload=plan.to_dict(),
                created_at=utc_now_iso(),
            )
            self.repo.append_record("execution_plans", plan.to_dict())
            self.repo.append_record("approvals", approval.to_dict())
            return {"plan": plan.to_dict(), "approval": approval.to_dict()}

        strategy = self.get_strategy(payload["strategy_id"])
        generate_signal = self._load_strategy_callable(strategy)
        signal_frame = generate_signal(self._load_market_bundle(payload.get("dataset_id")))
        orders = self._build_rebalance_orders(strategy, signal_frame)
        risk_checks = self._risk_checks(orders)
        plan = ExecutionPlan(
            plan_id=uuid4().hex,
            strategy_id=strategy["strategy_id"],
            mode=mode,
            rebalance_ts=utc_now_iso(),
            orders=orders,
            risk_checks=risk_checks,
            created_at=utc_now_iso(),
        )
        approval = ApprovalBatch(
            approval_id=uuid4().hex,
            plan_id=plan.plan_id,
            strategy_id=strategy["strategy_id"],
            mode=mode,
            payload=plan.to_dict(),
            created_at=utc_now_iso(),
        )
        self.repo.append_record("execution_plans", plan.to_dict())
        self.repo.append_record("approvals", approval.to_dict())
        return {"plan": plan.to_dict(), "approval": approval.to_dict()}

    def _create_task(self, task_type: str, payload: dict) -> dict:
        owner_type, owner_id = self._resolve_task_owner(task_type, payload)
        trace_id = payload.get("trace_id")
        return self.orchestrator.queue_task(
            task_type=task_type,
            payload=payload,
            owner_type=owner_type,
            owner_id=owner_id,
            trace_id=trace_id,
            fallback_execute=self.execute_task,
        )

    @staticmethod
    def _looks_rate_limited(exc: Exception) -> bool:
        message = repr(exc).lower()
        markers = (
            "ratelimit",
            "rate limit",
            "quota exceeded",
            "hour allocated quota exceeded",
            "too many requests",
        )
        return any(marker in message for marker in markers)

    def _mark_run_status(
        self,
        task_type: str,
        payload: dict,
        status: str,
        failure_reason: str | None = None,
    ) -> None:
        mapping = {
            "research_run": ("research_runs", "research_run_id", payload.get("research_run_id")),
            "model_run": ("model_runs", "model_run_id", payload.get("model_run_id")),
            "paper_job": ("paper_jobs", "paper_job_id", payload.get("paper_job_id")),
        }
        if task_type not in mapping:
            return
        namespace, id_key, record_id = mapping[task_type]
        if not record_id:
            return
        patch = {"status": status, "updated_at": utc_now_iso()}
        if failure_reason is not None:
            patch["failure_reason"] = failure_reason
        patch["current_step"] = status
        updated = self.repo.update_record(namespace, id_key, record_id, patch)
        self.event_log.emit(
            entity_type=namespace[:-1] if namespace.endswith("s") else namespace,
            entity_id=str(record_id),
            event_type=f"run.{status}",
            payload={"failure_reason": failure_reason},
            trace_id=updated.get("trace_id"),
        )

    def list_tasks(self, task_type: str | None = None, status: str | None = None) -> list[dict]:
        tasks = self.repo.load_records("tasks")
        if task_type:
            tasks = [task for task in tasks if str(task.get("task_type")) == str(task_type)]
        if status:
            tasks = [task for task in tasks if str(task.get("status")) == str(status)]
        return sorted(tasks, key=lambda item: item.get("updated_at") or item.get("created_at") or "", reverse=True)

    def get_task(self, task_id: str) -> dict:
        return self.repo.get_record("tasks", "task_id", task_id)

    def retry_task(self, task_id: str) -> dict:
        task = self.get_task(task_id)
        updated = self.repo.update_record(
            "tasks",
            "task_id",
            task_id,
            {"status": "queued", "error": None, "next_retry_at": None, "updated_at": utc_now_iso()},
        )
        self.state_store.enqueue_task(self.job_queue_name, task_id)
        self.event_log.emit(
            entity_type="task",
            entity_id=task_id,
            event_type="task.retry_queued",
            payload={"previous_status": task.get("status")},
            trace_id=task.get("trace_id"),
        )
        return updated

    def resume_task(self, task_id: str) -> dict:
        task = self.get_task(task_id)
        updated = self.repo.update_record("tasks", "task_id", task_id, {"status": "queued", "updated_at": utc_now_iso()})
        self.state_store.enqueue_task(self.job_queue_name, task_id)
        self.event_log.emit(
            entity_type="task",
            entity_id=task_id,
            event_type="task.resume_queued",
            payload={"checkpoint": task.get("checkpoint")},
            trace_id=task.get("trace_id"),
        )
        return updated

    def backfill(self, payload: dict | None = None) -> dict:
        payload = payload or {}
        if payload.get("async"):
            return self._create_task("backfill", payload)
        return self._sync_backfill(payload)

    def run_backtest(self, payload: dict) -> dict:
        if payload.get("async"):
            return self._create_task("backtest", payload)
        return self._sync_run_backtest(payload)

    def get_backtest(self, backtest_id: str) -> dict:
        return self.repo.get_record("backtests", "backtest_id", backtest_id)

    def list_backtests(self, dataset_id: str | None = None, strategy_id: str | None = None) -> list[dict]:
        records = self.repo.load_records("backtests")
        if dataset_id:
            records = [record for record in records if str(record.get("dataset_id")) == str(dataset_id)]
        if strategy_id:
            records = [record for record in records if str(record.get("strategy_id")) == str(strategy_id)]
        return sorted(records, key=lambda item: item.get("created_at") or "", reverse=True)

    def create_run(self, payload: dict, mode: str) -> dict:
        if payload.get("async"):
            async_payload = {**payload, "mode": mode}
            return self._create_task("run", async_payload)
        return self._sync_create_run(payload, mode=mode)

    def list_approvals(self) -> list[dict]:
        return self.repo.load_records("approvals")

    def list_execution_plans(self) -> list[dict]:
        return sorted(self.repo.load_records("execution_plans"), key=lambda item: item.get("created_at") or "", reverse=True)

    def get_execution_plan(self, plan_id: str) -> dict:
        return self.repo.get_record("execution_plans", "plan_id", plan_id)

    def approve(self, approval_id: str) -> dict:
        approval = self.repo.get_record("approvals", "approval_id", approval_id)
        plan = self.repo.get_record("execution_plans", "plan_id", approval["plan_id"])
        if approval["status"] == "approved":
            return approval
        if not plan["risk_checks"]["pass"]:
            raise PermissionError("Risk checks failed; approval cannot continue.")
        if approval.get("mode") == "live" and self.current_kill_switch()["status"] != "inactive":
            raise PermissionError("Live execution is blocked by kill switch.")

        adapter = self._adapter_for_mode(approval["mode"])
        venue_orders = [order.to_dict() for order in adapter.place_orders(plan["orders"])]
        position_snapshot = adapter.reconcile_positions(plan["strategy_id"]).to_dict()
        queried_orders: list[dict[str, Any]] = []
        for order in venue_orders:
            if order.get("venue_order_id"):
                try:
                    queried = adapter.query_order(order["symbol"], order["venue_order_id"])
                    queried_orders.append(queried)
                    order["status"] = adapter._normalize_order_status(queried.get("status", order.get("status"))) if hasattr(adapter, "_normalize_order_status") else order.get("status")
                    self.repo.append_record("order_events", order_event(order["order_id"], "order.queried", queried, trace_id=approval.get("trace_id")))
                except Exception as exc:  # noqa: BLE001
                    self.repo.append_record("order_events", order_event(order["order_id"], "order.query_failed", {"error": str(exc)}, trace_id=approval.get("trace_id")))
        self.repo.append_records("orders", venue_orders)
        for order in venue_orders:
            self.repo.append_record("order_events", order_event(order["order_id"], "order.placed", order, trace_id=approval.get("trace_id")))
        self.repo.append_record("positions", position_snapshot)
        feedback = execution_feedback_artifact(
            plan_id=plan["plan_id"],
            orders=plan["orders"],
            fills=venue_orders,
            positions=position_snapshot.get("positions") or [],
            expected_positions=[],
        )
        self.artifacts.register(
            artifact_type="execution_feedback_report",
            owner_type="execution_plan",
            owner_id=plan["plan_id"],
            uri=f"metadata://execution_plans/{plan['plan_id']}/feedback",
                payload=feedback,
                trace_id=approval.get("trace_id"),
                meta={"strategy_id": plan["strategy_id"], "mode": approval["mode"], "queried_orders": len(queried_orders)},
            )
        approval = self.repo.update_record(
            "approvals",
            "approval_id",
            approval_id,
            {"status": "approved", "approved_at": utc_now_iso()},
        )
        self.repo.update_record("execution_plans", "plan_id", plan["plan_id"], {"approved": True})
        return approval

    def reject_approval(self, approval_id: str) -> dict:
        approval = self.repo.update_record(
            "approvals",
            "approval_id",
            approval_id,
            {"status": "rejected", "updated_at": utc_now_iso()},
        )
        self.event_log.emit(
            entity_type="approval",
            entity_id=approval_id,
            event_type="approval.rejected",
            payload={"plan_id": approval.get("plan_id")},
            trace_id=approval.get("trace_id"),
        )
        return approval

    def list_orders(self) -> list[dict]:
        return self.repo.load_records("orders")

    def cancel_order(self, order_id: str) -> dict:
        order = self.repo.get_record("orders", "order_id", order_id)
        remote_response: dict[str, Any] | None = None
        if order.get("venue_order_id") and order.get("mode") in {"testnet", "spot_demo", "spot_testnet", "live"}:
            adapter = self._adapter_for_mode(str(order["mode"]))
            remote_response = adapter.cancel_order(order["symbol"], order["venue_order_id"])
        status = str(order.get("status") or "created").lower()
        if status not in {"created", "validated", "submitted", "acknowledged", "partially_filled", "cancel_requested", "filled", "canceled", "rejected", "expired", "reconcile_pending"}:
            status = "acknowledged"
        updated = transition_order({**order, "status": status}, "cancel_requested")
        final_status = "canceled" if remote_response is not None else updated["status"]
        updated = self.repo.update_record("orders", "order_id", order_id, {**updated, "status": final_status, "updated_at": utc_now_iso()})
        self.repo.append_record("order_events", order_event(order_id, "order.cancel_requested", updated, trace_id=order.get("trace_id")))
        if remote_response is not None:
            self.repo.append_record("order_events", order_event(order_id, "order.canceled", remote_response, trace_id=order.get("trace_id")))
        return updated

    def list_positions(self) -> list[dict]:
        return self.repo.load_records("positions")

    def current_kill_switch(self) -> dict:
        records = [row for row in self.repo.load_records("risk_events") if row.get("event_type") == "kill_switch"]
        if not records:
            return self.kill_switch.to_dict()
        return records[-1].get("payload") or self.kill_switch.to_dict()

    def set_kill_switch(self, payload: dict[str, Any]) -> dict:
        state = self.kill_switch.transition(payload.get("status") or "manual_hold", reason=payload.get("reason"))
        event = {
            "risk_event_id": uuid4().hex,
            "event_type": "kill_switch",
            "payload": state,
            "trace_id": payload.get("trace_id") or self._new_trace_id(),
            "created_at": utc_now_iso(),
        }
        self.repo.append_record("risk_events", event)
        return state

    def list_risk_events(self) -> list[dict]:
        return sorted(self.repo.load_records("risk_events"), key=lambda item: item.get("created_at") or "", reverse=True)

    def list_workers(self) -> list[dict]:
        return self.state_store.load_worker_statuses()

    def execute_task(self, task_id: str) -> dict:
        task = self.get_task(task_id)

        def _execute(payload: dict[str, Any]) -> dict[str, Any]:
            if task["task_type"] == "backfill":
                return self._sync_backfill(payload)
            if task["task_type"] == "backtest":
                return self._sync_run_backtest(payload)
            if task["task_type"] == "run":
                return self._sync_create_run(payload, mode=payload["mode"])
            if task["task_type"] == "data_backfill":
                return self._sync_data_backfill(payload)
            if task["task_type"] == "research_run":
                return self._sync_research_run(payload)
            if task["task_type"] == "model_run":
                return self._sync_model_run(payload)
            if task["task_type"] == "paper_job":
                return self._sync_paper_job(payload)
            raise ValueError(f"Unsupported task_type={task['task_type']!r}")

        return self.orchestrator.execute_task(
            task,
            execute_fn=_execute,
            on_owner_status=self._mark_run_status,
            worker_id="crypto-worker",
        )

    def process_next_task(self, worker_name: str = "crypto-worker", timeout: int = 1) -> dict:
        heartbeat = {
            "worker_name": worker_name,
            "timestamp": utc_now_iso(),
            "queue_depth": self.state_store.queue_length(self.job_queue_name),
        }
        self.state_store.publish_worker_status(
            worker_name,
            heartbeat,
            ttl_seconds=max(CRYPTO_SETTINGS.worker_poll_seconds * 3, 15),
        )

        task_id = self.state_store.dequeue_task(self.job_queue_name, timeout=timeout)
        if task_id is None:
            return {"status": "idle", **heartbeat}

        result = self.execute_task(task_id)
        return {"status": "processed", "task_id": task_id, "task": result, **heartbeat}

    def data_backfill(self, payload: dict | None = None) -> dict:
        payload = payload or {}
        if payload.get("async", True):
            return self._create_task("data_backfill", payload)
        return self._sync_data_backfill(payload)

    def data_backfill_plan(self, payload: dict) -> dict:
        plan = build_backfill_plan(payload)
        return self.repo.append_record("backfill_jobs", {"job_id": plan["plan_id"], **plan})

    def data_download(self, payload: dict) -> dict:
        result = download_tier_data(payload, store=self.store)
        for artifact in result.get("artifacts", []):
            self.artifacts.register(
                artifact_type=f"raw_{artifact['data_type']}",
                owner_type="data_download",
                owner_id=payload.get("plan_id") or "manual",
                uri=artifact["uri"],
                fmt="parquet",
                payload={"rows": artifact["rows"], "tier": artifact["tier"]},
                trace_id=payload.get("trace_id"),
                meta={"data_type": artifact["data_type"], "stage": "raw"},
            )
        return result

    def data_clean(self, payload: dict) -> dict:
        result = clean_downloaded_data(payload, store=self.store)
        for artifact in result.get("artifacts", []):
            self.artifacts.register(
                artifact_type=f"cleaned_{artifact['data_type']}",
                owner_type="data_clean",
                owner_id=payload.get("plan_id") or "manual",
                uri=artifact["uri"],
                fmt="parquet",
                payload={"rows": artifact["rows"], "tier": artifact["tier"]},
                trace_id=payload.get("trace_id"),
                meta={"data_type": artifact["data_type"], "stage": "cleaned"},
            )
        for report in result.get("quality_reports", []):
            self.repo.append_record("data_quality_reports", report)
        return result

    def list_data_quality(self, data_type: str | None = None) -> list[dict]:
        reports = self.repo.load_records("data_quality_reports")
        if data_type:
            reports = [report for report in reports if str(report.get("data_type")) == str(data_type)]
        return sorted(reports, key=lambda item: item.get("created_at") or "", reverse=True)

    def list_data_artifacts(self, stage: str | None = None) -> list[dict]:
        artifacts = [
            artifact
            for artifact in self.repo.load_records("artifact_manifests")
            if artifact.get("owner_type") in {"data_download", "data_clean"}
        ]
        if stage:
            artifacts = [artifact for artifact in artifacts if (artifact.get("meta") or {}).get("stage") == stage]
        return sorted(artifacts, key=lambda item: item.get("created_at") or "", reverse=True)

    def promote_cleaned_dataset(self, dataset_id: str, payload: dict[str, Any]) -> dict:
        dataset = self.get_dataset(dataset_id)
        quality_reports = self.list_data_quality()
        metadata = {
            **(dataset.get("metadata") or {}),
            "promoted_from_cleaned": True,
            "quality_report_ids": [report.get("quality_id") for report in quality_reports[:20]],
        }
        return self.derive_dataset(dataset_id, {**payload, "metadata": metadata, "status": "ready"})

    def _sync_data_backfill(self, payload: dict) -> dict:
        # The current production downloader fully supports the core USDT-M research bundle.
        # Extra market/data combinations are represented in availability and coverage so the
        # UI can guide users without pretending unsupported historical data was downloaded.
        probe = self.probe_availability(payload)
        selected_types = set(payload.get("data_types") or ["bars", "funding", "open_interest"])
        selected_markets = set(payload.get("market_types") or ["usdt_m_perp"])
        backfill_result = None
        if "usdt_m_perp" in selected_markets and selected_types.intersection({"bars", "funding", "open_interest"}):
            backfill_result = BinanceMarketDataAdapter().backfill_usdt_perpetual(
                days=int(payload.get("days", 365)),
                universe_top_n=payload.get("top_n"),
                debug_snapshot=bool(payload.get("debug_snapshot", True)),
            )
        readiness = [
            readiness_from_availability(row, downloaded=backfill_result is not None, validated=backfill_result is not None)
            for row in probe["availability"]
        ]
        for record in readiness:
            self.repo.append_record("data_readiness", record)
        return {
            "status": "completed",
            "availability": probe["availability"],
            "readiness": readiness,
            "readiness_summary": readiness_summary(readiness),
            "coverage": probe["coverage"],
            "backfill": backfill_result,
            "warnings": probe["coverage"].get("warnings", []),
        }

    def create_research_run(self, payload: dict) -> dict:
        if payload.get("async"):
            run = self._sync_research_run({**payload, "async": False})
            self.repo.update_record(
                "research_runs",
                "research_run_id",
                run["research_run_id"],
                {"status": "queued", "current_step": "queued", "updated_at": utc_now_iso()},
            )
            queued = self._create_task(
                "research_run",
                {
                    **payload,
                    "research_run_id": run["research_run_id"],
                    "trace_id": run.get("trace_id"),
                    "_precreated": True,
                },
            )
            self.event_log.emit(
                entity_type="research_run",
                entity_id=run["research_run_id"],
                event_type="run.queued",
                payload={"task_id": queued.get("task_id")},
                trace_id=run.get("trace_id"),
            )
            return queued
        return self._sync_research_run(payload)

    @staticmethod
    def _budget_summary(loop_n: int, budget_mode: str, max_llm_calls: int | None) -> dict:
        multiplier = {"low": 8, "balanced": 16, "full": 24}.get(budget_mode, 8)
        estimated = int(loop_n) * multiplier
        if max_llm_calls is not None:
            estimated = min(estimated, int(max_llm_calls))
        return {
            "budget_mode": budget_mode,
            "estimated_llm_calls": estimated,
            "max_llm_calls": max_llm_calls,
            "quota_sensitive": True,
        }

    def _sync_research_run(self, payload: dict) -> dict:
        if payload.get("_precreated") and payload.get("research_run_id"):
            existing = self.get_research_run(payload["research_run_id"])
            runner_result = self.factor_runner.execute(existing)
            updated = self.repo.update_record(
                "research_runs",
                "research_run_id",
                existing["research_run_id"],
                {
                    "status": "completed",
                    "current_step": "validated_offline" if existing["run_mode"] == "offline_validation" else "validated_async",
                    "updated_at": utc_now_iso(),
                    "metadata": {
                        **(existing.get("metadata") or {}),
                        "result_summary": runner_result["summary"],
                        "runner_result": runner_result,
                    },
                },
            )
            self.event_log.emit(
                entity_type="research_run",
                entity_id=updated["research_run_id"],
                event_type="run.completed",
                payload={"status": updated["status"], "step": updated["current_step"]},
                trace_id=updated.get("trace_id"),
            )
            self._register_run_artifacts(owner_type="research_run", owner_id=updated["research_run_id"], record=updated)
            return updated
        dataset = self.get_dataset(payload["dataset_id"])
        train_range = payload["train_range"]
        valid_range = payload["valid_range"]
        test_range = payload["test_range"]
        embargo_days = int(payload.get("embargo_days", 1))
        validate_time_splits(train_range, valid_range, test_range, embargo_days=embargo_days)
        validate_dataset_coverage(dataset, [train_range, valid_range, test_range])
        requested_market_types = payload.get("market_types") or dataset.get("market_types") or []
        supported_markets, warnings = validate_research_market_support(requested_market_types)
        symbols = payload.get("symbols") or dataset.get("symbols") or []
        run_mode = payload.get("run_mode") or "offline_validation"
        budget_mode = payload.get("budget_mode") or "low"
        max_llm_calls = payload.get("max_llm_calls")
        research_run = ResearchRun(
            research_run_id=uuid4().hex,
            dataset_id=dataset["dataset_id"],
            train_range=train_range,
            valid_range=valid_range,
            test_range=test_range,
            embargo_days=embargo_days,
            market_types=supported_markets,
            symbols=symbols,
            data_types=payload.get("data_types") or dataset.get("data_types") or [],
            loop_n=int(payload.get("loop_n", 10)),
            run_mode=run_mode,
            budget_mode=budget_mode,
            max_llm_calls=max_llm_calls,
            status="ready" if run_mode != "real_llm_run" else "queued",
            current_loop=0,
            current_step="configured",
            warnings=warnings,
            budget_summary=self._budget_summary(int(payload.get("loop_n", 10)), budget_mode, max_llm_calls),
            failure_reason=None,
            trace_id=payload.get("trace_id") or self._new_trace_id(),
            created_at=utc_now_iso(),
            updated_at=utc_now_iso(),
            metadata={
                "excluded_market_types": sorted(set(requested_market_types) - set(supported_markets)),
                "command": f"python -m rdagent.app.cli crypto_factor --loop-n {int(payload.get('loop_n', 10))}",
                "env": {
                    "CRYPTO_DATASET_ID": dataset["dataset_id"],
                    "CRYPTO_DATASET_START": train_range["start"],
                    "CRYPTO_DATASET_END": train_range["end"],
                },
            },
        ).to_dict()
        saved = self.repo.append_record("research_runs", research_run)
        self.event_log.emit(
            entity_type="research_run",
            entity_id=saved["research_run_id"],
            event_type="run.created",
            payload={"status": saved["status"], "step": saved["current_step"]},
            trace_id=saved.get("trace_id"),
        )
        return saved

    def _sync_model_run(self, payload: dict) -> dict:
        if payload.get("_precreated") and payload.get("model_run_id"):
            existing = self.get_model_run(payload["model_run_id"])
            runner_result = self.model_runner.execute(existing)
            updated = self.repo.update_record(
                "model_runs",
                "model_run_id",
                existing["model_run_id"],
                {
                    "status": "completed",
                    "current_step": "validated_offline" if existing["run_mode"] == "offline_validation" else "validated_async",
                    "updated_at": utc_now_iso(),
                    "metadata": {
                        **(existing.get("metadata") or {}),
                        "result_summary": runner_result["summary"],
                        "runner_result": runner_result,
                    },
                },
            )
            self.event_log.emit(
                entity_type="model_run",
                entity_id=updated["model_run_id"],
                event_type="run.completed",
                payload={"status": updated["status"], "step": updated["current_step"]},
                trace_id=updated.get("trace_id"),
            )
            self._register_run_artifacts(owner_type="model_run", owner_id=updated["model_run_id"], record=updated)
            return updated
        model_run = self.create_model_run({**payload, "async": False})
        return model_run

    def list_research_runs(self, dataset_id: str | None = None, status: str | None = None) -> list[dict]:
        runs = self.repo.load_records("research_runs")
        if dataset_id:
            runs = [run for run in runs if str(run.get("dataset_id")) == str(dataset_id)]
        if status:
            runs = [run for run in runs if str(run.get("status")) == str(status)]
        return sorted(runs, key=lambda item: item.get("created_at") or "", reverse=True)

    def get_research_run(self, research_run_id: str) -> dict:
        return self.repo.get_record("research_runs", "research_run_id", research_run_id)

    def resume_research_run(self, research_run_id: str) -> dict:
        run = self.get_research_run(research_run_id)
        metadata = dict(run.get("metadata") or {})
        metadata["resume_count"] = int(metadata.get("resume_count", 0)) + 1
        metadata["last_resume_at"] = utc_now_iso()
        patch = {
            "status": "queued",
            "current_step": "resumed",
            "failure_reason": None,
            "metadata": metadata,
            "updated_at": utc_now_iso(),
        }
        run = self.repo.update_record("research_runs", "research_run_id", research_run_id, patch)
        self.event_log.emit(
            entity_type="research_run",
            entity_id=research_run_id,
            event_type="run.resumed",
            payload={"resume_count": metadata["resume_count"]},
            trace_id=run.get("trace_id"),
        )
        if run.get("run_mode") != "offline_validation":
            self._create_task(
                "research_run",
                {
                    "research_run_id": research_run_id,
                    "dataset_id": run.get("dataset_id"),
                    "train_range": run.get("train_range"),
                    "valid_range": run.get("valid_range"),
                    "test_range": run.get("test_range"),
                    "embargo_days": run.get("embargo_days"),
                    "market_types": run.get("market_types"),
                    "symbols": run.get("symbols"),
                    "data_types": run.get("data_types"),
                    "loop_n": run.get("loop_n"),
                    "run_mode": run.get("run_mode"),
                    "budget_mode": run.get("budget_mode"),
                    "max_llm_calls": run.get("max_llm_calls"),
                    "trace_id": run.get("trace_id"),
                    "_precreated": True,
                },
            )
        return run

    def create_model_run(self, payload: dict) -> dict:
        if payload.get("async"):
            run = self.create_model_run({**payload, "async": False})
            self.repo.update_record(
                "model_runs",
                "model_run_id",
                run["model_run_id"],
                {"status": "queued", "current_step": "queued", "updated_at": utc_now_iso()},
            )
            queued = self._create_task(
                "model_run",
                {
                    **payload,
                    "model_run_id": run["model_run_id"],
                    "trace_id": run.get("trace_id"),
                    "_precreated": True,
                },
            )
            self.event_log.emit(
                entity_type="model_run",
                entity_id=run["model_run_id"],
                event_type="run.queued",
                payload={"task_id": queued.get("task_id")},
                trace_id=run.get("trace_id"),
            )
            return queued
        dataset = self.get_dataset(payload["dataset_id"])
        train_range = payload["train_range"]
        valid_range = payload["valid_range"]
        test_range = payload["test_range"]
        embargo_days = int(payload.get("embargo_days", 1))
        validate_time_splits(train_range, valid_range, test_range, embargo_days=embargo_days)
        validate_dataset_coverage(dataset, [train_range, valid_range, test_range])
        requested_market_types = payload.get("market_types") or dataset.get("market_types") or []
        supported_markets, warnings = validate_research_market_support(requested_market_types)
        loop_n = int(payload.get("loop_n", 6))
        run_mode = payload.get("run_mode") or "offline_validation"
        budget_mode = payload.get("budget_mode") or "low"
        max_llm_calls = payload.get("max_llm_calls")
        model_run = ModelRun(
            model_run_id=uuid4().hex,
            dataset_id=dataset["dataset_id"],
            train_range=train_range,
            valid_range=valid_range,
            test_range=test_range,
            embargo_days=embargo_days,
            market_types=supported_markets,
            symbols=payload.get("symbols") or dataset.get("symbols") or [],
            data_types=payload.get("data_types") or dataset.get("data_types") or [],
            loop_n=loop_n,
            run_mode=run_mode,
            budget_mode=budget_mode,
            max_llm_calls=max_llm_calls,
            status="ready" if run_mode != "real_llm_run" else "queued",
            current_loop=0,
            current_step="configured",
            warnings=warnings,
            budget_summary=self._budget_summary(loop_n, budget_mode, max_llm_calls),
            failure_reason=None,
            trace_id=payload.get("trace_id") or self._new_trace_id(),
            created_at=utc_now_iso(),
            updated_at=utc_now_iso(),
            metadata={
                "command": f"python -m rdagent.app.cli crypto_quant --loop-n {loop_n}",
                "family": payload.get("family"),
                "target": payload.get("target"),
                "horizon": payload.get("horizon"),
                "feature_profile": payload.get("feature_profile"),
                "note": payload.get("note"),
                "env": {
                    "CRYPTO_DATASET_ID": dataset["dataset_id"],
                    "CRYPTO_DATASET_START": train_range["start"],
                    "CRYPTO_DATASET_END": train_range["end"],
                },
            },
        ).to_dict()
        saved = self.repo.append_record("model_runs", model_run)
        self.event_log.emit(
            entity_type="model_run",
            entity_id=saved["model_run_id"],
            event_type="run.created",
            payload={"status": saved["status"], "step": saved["current_step"]},
            trace_id=saved.get("trace_id"),
        )
        return saved

    def list_model_runs(self, dataset_id: str | None = None, status: str | None = None) -> list[dict]:
        runs = self.repo.load_records("model_runs")
        if dataset_id:
            runs = [run for run in runs if str(run.get("dataset_id")) == str(dataset_id)]
        if status:
            runs = [run for run in runs if str(run.get("status")) == str(status)]
        return sorted(runs, key=lambda item: item.get("created_at") or "", reverse=True)

    def get_model_run(self, model_run_id: str) -> dict:
        return self.repo.get_record("model_runs", "model_run_id", model_run_id)

    @staticmethod
    def _validate_report_source(payload: dict) -> tuple[str | None, str | None]:
        report_file_path = payload.get("report_file_path")
        report_url = payload.get("report_url")
        if bool(report_file_path) == bool(report_url):
            raise ValueError("Provide exactly one of report_file_path or report_url.")
        if report_file_path and not Path(str(report_file_path)).exists():
            raise ValueError(f"Report file does not exist: {report_file_path}")
        if report_url:
            report_url_str = str(report_url)
            lowered = report_url_str.lower()
            if lowered.endswith(".pdf"):
                return report_file_path, report_url
            if "arxiv.org/" in lowered and ("/abs/" in lowered or "/pdf/" in lowered):
                return report_file_path, report_url
            raise ValueError("report_url must point to a PDF or arXiv paper URL.")
        return report_file_path, report_url

    def create_paper_job(self, payload: dict) -> dict:
        if payload.get("async"):
            job = self.create_paper_job({**payload, "async": False})
            self.repo.update_record(
                "paper_jobs",
                "paper_job_id",
                job["paper_job_id"],
                {"status": "queued", "updated_at": utc_now_iso()},
            )
            queued = self._create_task(
                "paper_job",
                {
                    **payload,
                    "paper_job_id": job["paper_job_id"],
                    "trace_id": job.get("trace_id"),
                    "_precreated": True,
                },
            )
            self.event_log.emit(
                entity_type="paper_job",
                entity_id=job["paper_job_id"],
                event_type="run.queued",
                payload={"task_id": queued.get("task_id")},
                trace_id=job.get("trace_id"),
            )
            return queued
        target_type = payload.get("target_type") or "factor"
        if target_type not in {"factor", "model"}:
            raise ValueError("target_type must be 'factor' or 'model'.")
        report_file_path, report_url = self._validate_report_source(payload)
        warnings: list[str] = []
        metadata: dict[str, Any] = {}
        train_range = payload.get("train_range") or {}
        valid_range = payload.get("valid_range") or {}
        test_range = payload.get("test_range") or {}
        embargo_days = int(payload.get("embargo_days", 1))
        dataset_id = payload.get("dataset_id")
        if dataset_id:
            dataset = self.get_dataset(dataset_id)
            validate_time_splits(train_range, valid_range, test_range, embargo_days=embargo_days)
            validate_dataset_coverage(dataset, [train_range, valid_range, test_range])
            metadata["dataset_name"] = dataset.get("name")
        else:
            warnings.append("No dataset linked. Paper extraction will not be able to start a crypto backtest automatically.")
        run_mode = payload.get("run_mode") or "offline_validation"
        budget_mode = payload.get("budget_mode") or "low"
        max_llm_calls = payload.get("max_llm_calls")
        command = "rdagent crypto_factor" if target_type == "factor" else "rdagent crypto_quant"
        paper_job = PaperResearchJob(
            paper_job_id=uuid4().hex,
            target_type=target_type,
            report_file_path=report_file_path,
            report_url=report_url,
            dataset_id=dataset_id,
            train_range=train_range,
            valid_range=valid_range,
            test_range=test_range,
            embargo_days=embargo_days,
            run_mode=run_mode,
            budget_mode=budget_mode,
            max_llm_calls=max_llm_calls,
            status="ready" if run_mode != "real_llm_run" else "queued",
            warnings=warnings,
            budget_summary=self._budget_summary(1, budget_mode, max_llm_calls),
            failure_reason=None,
            trace_id=payload.get("trace_id") or self._new_trace_id(),
            created_at=utc_now_iso(),
            updated_at=utc_now_iso(),
            metadata={**metadata, "command": command},
        ).to_dict()
        paper_job["metadata"] = {
            **paper_job["metadata"],
            "source_type": payload.get("source_type"),
            "target_type": target_type,
            "report_source": report_url or report_file_path,
        }
        saved = self.repo.append_record("paper_jobs", paper_job)
        self.event_log.emit(
            entity_type="paper_job",
            entity_id=saved["paper_job_id"],
            event_type="run.created",
            payload={"status": saved["status"], "target_type": saved.get("target_type")},
            trace_id=saved.get("trace_id"),
        )
        return saved

    def _sync_paper_job(self, payload: dict) -> dict:
        if payload.get("_precreated") and payload.get("paper_job_id"):
            existing = self.get_paper_job(payload["paper_job_id"])
            runner_result = self.paper_runner.execute(existing)
            updated = self.repo.update_record(
                "paper_jobs",
                "paper_job_id",
                existing["paper_job_id"],
                {
                    "status": "completed",
                    "current_step": "validated_offline" if existing["run_mode"] == "offline_validation" else "validated_async",
                    "updated_at": utc_now_iso(),
                    "metadata": {
                        **(existing.get("metadata") or {}),
                        "result_summary": runner_result["summary"],
                        "runner_result": runner_result,
                    },
                },
            )
            self.event_log.emit(
                entity_type="paper_job",
                entity_id=updated["paper_job_id"],
                event_type="run.completed",
                payload={"status": updated["status"], "target_type": updated.get("target_type")},
                trace_id=updated.get("trace_id"),
            )
            self._register_run_artifacts(owner_type="paper_job", owner_id=updated["paper_job_id"], record=updated)
            self.artifacts.register(
                artifact_type="paper_provenance",
                owner_type="paper_job",
                owner_id=updated["paper_job_id"],
                uri=f"metadata://paper_jobs/{updated['paper_job_id']}/provenance",
                payload=runner_result,
                trace_id=updated.get("trace_id"),
                meta={"source": updated.get("report_url") or updated.get("report_file_path")},
            )
            return updated
        paper_job = self.create_paper_job({**payload, "async": False})
        runner_result = self.paper_runner.execute(paper_job)
        updated = self.repo.update_record(
            "paper_jobs",
            "paper_job_id",
            paper_job["paper_job_id"],
            {
                "status": "completed",
                "current_step": "validated_offline" if paper_job["run_mode"] == "offline_validation" else "validated_async",
                "updated_at": utc_now_iso(),
                "metadata": {
                    **(paper_job.get("metadata") or {}),
                    "result_summary": runner_result["summary"],
                    "runner_result": runner_result,
                },
            },
        )
        self.event_log.emit(
            entity_type="paper_job",
            entity_id=updated["paper_job_id"],
            event_type="run.completed",
            payload={"status": updated["status"], "target_type": updated.get("target_type")},
            trace_id=updated.get("trace_id"),
        )
        self._register_run_artifacts(owner_type="paper_job", owner_id=updated["paper_job_id"], record=updated)
        self.artifacts.register(
            artifact_type="paper_provenance",
            owner_type="paper_job",
            owner_id=updated["paper_job_id"],
            uri=f"metadata://paper_jobs/{updated['paper_job_id']}/provenance",
            payload=runner_result,
            trace_id=updated.get("trace_id"),
            meta={"source": updated.get("report_url") or updated.get("report_file_path")},
        )
        return updated

    def list_paper_jobs(self, target_type: str | None = None, status: str | None = None) -> list[dict]:
        jobs = self.repo.load_records("paper_jobs")
        if target_type:
            jobs = [job for job in jobs if str(job.get("target_type")) == str(target_type)]
        if status:
            jobs = [job for job in jobs if str(job.get("status")) == str(status)]
        return sorted(jobs, key=lambda item: item.get("created_at") or "", reverse=True)

    def get_paper_job(self, paper_job_id: str) -> dict:
        return self.repo.get_record("paper_jobs", "paper_job_id", paper_job_id)

    def get_research_run_events(self, research_run_id: str) -> list[dict]:
        self.get_research_run(research_run_id)
        return self.event_log.list_events(entity_type="research_run", entity_id=research_run_id)

    def get_model_run_events(self, model_run_id: str) -> list[dict]:
        self.get_model_run(model_run_id)
        return self.event_log.list_events(entity_type="model_run", entity_id=model_run_id)

    def get_paper_job_events(self, paper_job_id: str) -> list[dict]:
        self.get_paper_job(paper_job_id)
        return self.event_log.list_events(entity_type="paper_job", entity_id=paper_job_id)

    def list_artifacts(self, owner_type: str, owner_id: str) -> list[dict]:
        return self.artifacts.list_artifacts(owner_type=owner_type, owner_id=owner_id)

    def list_reports(self, owner_type: str, owner_id: str) -> list[dict]:
        return self.artifacts.list_reports(owner_type=owner_type, owner_id=owner_id)

    def data_quality_visuals(self) -> dict:
        reports = self.list_data_quality()
        return {
            "missingness_heatmap": [
                {"data_type": report.get("data_type"), "missing_segments": report.get("missing_segment_count", 0)}
                for report in reports
            ],
            "row_count_trend": [
                {"data_type": report.get("data_type"), "raw_rows": report.get("raw_rows", 0), "cleaned_rows": report.get("cleaned_rows", 0)}
                for report in reports
            ],
            "outlier_distribution": [
                {"data_type": report.get("data_type"), "invalid_rows": report.get("invalid_row_count", 0)}
                for report in reports
            ],
        }

    def snapshot_lineage(self, dataset_id: str) -> dict:
        self.get_dataset(dataset_id)
        datasets = self.list_datasets()
        nodes = []
        edges = []
        for dataset in datasets:
            nodes.append({"id": dataset.get("dataset_id"), "label": dataset.get("name") or dataset.get("dataset_id"), "status": dataset.get("status")})
            parent = (dataset.get("metadata") or {}).get("parent_dataset_id")
            if parent:
                edges.append({"source": parent, "target": dataset.get("dataset_id")})
        return {"dataset_id": dataset_id, "nodes": nodes, "edges": edges}

    def analysis_factor(self, run_id: str) -> dict:
        run = self.get_research_run(run_id)
        return {"run": run, "artifacts": self.list_artifacts("research_run", run_id), "reports": self.list_reports("research_run", run_id)}

    def analysis_model(self, run_id: str) -> dict:
        run = self.get_model_run(run_id)
        return {"run": run, "artifacts": self.list_artifacts("model_run", run_id), "reports": self.list_reports("model_run", run_id)}

    def analysis_strategy(self, strategy_id: str) -> dict:
        strategy = self.get_strategy(strategy_id)
        return {"strategy": strategy, "backtests": self.list_backtests(strategy_id=strategy_id), "orders": self.list_orders(), "positions": self.list_positions()}

    def analysis_execution(self, plan_id: str) -> dict:
        plan = self.get_execution_plan(plan_id)
        return {"plan": plan, "artifacts": self.list_artifacts("execution_plan", plan_id), "orders": self.list_orders(), "positions": self.list_positions()}

    def analysis_statistical(self, owner_type: str, owner_id: str) -> dict:
        sample = self._statistical_sample(owner_type, owner_id)
        if not sample:
            return {"status": "insufficient_data", "owner_type": owner_type, "owner_id": owner_id, "reason": "No numeric artifact or metrics series found.", **statistical_diagnostics([])}
        return {"owner_type": owner_type, "owner_id": owner_id, **statistical_diagnostics(sample, max_lag=20)}

    def _statistical_sample(self, owner_type: str, owner_id: str) -> list[float]:
        values: list[float] = []
        records: list[dict[str, Any]] = []
        try:
            if owner_type == "research_run":
                records.append(self.get_research_run(owner_id))
            elif owner_type == "model_run":
                records.append(self.get_model_run(owner_id))
            elif owner_type == "backtest":
                records.append(self.get_backtest(owner_id))
            elif owner_type == "execution_plan":
                records.append(self.get_execution_plan(owner_id))
        except KeyError:
            raise
        artifacts = self.list_artifacts(owner_type, owner_id)
        records.extend(artifacts)

        def collect(obj: Any) -> None:
            if isinstance(obj, dict):
                for key, value in obj.items():
                    if key.lower() in {"id", "trace_id", "dataset_id", "strategy_id", "owner_id", "plan_id"}:
                        continue
                    collect(value)
            elif isinstance(obj, list):
                for value in obj:
                    collect(value)
            else:
                try:
                    number = float(obj)
                except Exception:
                    return
                if pd.notna(number) and abs(number) < 1e9:
                    values.append(number)

        for record in records:
            collect(record.get("metrics", record))
            collect((record.get("metadata") or {}).get("runner_result", {}))
            collect(record.get("payload", {}))
        return values[:500]

    def create_memo(self, payload: dict[str, Any]) -> dict:
        return self.collaboration.create_memo(payload)

    def get_memo(self, memo_id: str) -> dict:
        return self.collaboration.get_memo(memo_id)

    def list_memos(self, owner_type: str | None = None, owner_id: str | None = None) -> list[dict]:
        return self.collaboration.list_memos(owner_type=owner_type, owner_id=owner_id)

    def create_review(self, payload: dict[str, Any]) -> dict:
        return self.collaboration.create_review(payload)

    def list_reviews(self, target_type: str | None = None, target_id: str | None = None) -> list[dict]:
        return self.collaboration.list_reviews(target_type=target_type, target_id=target_id)

    def create_comparison(self, payload: dict[str, Any]) -> dict:
        return self.collaboration.create_comparison(payload)

    def get_comparison(self, comparison_id: str) -> dict:
        return self.collaboration.get_comparison(comparison_id)

    def create_shortlist(self, payload: dict[str, Any]) -> dict:
        return self.collaboration.create_shortlist(payload)

    def create_research_session(self, payload: dict[str, Any]) -> dict:
        return self.collaboration.create_session(payload)

    def get_research_session(self, session_id: str) -> dict:
        return self.collaboration.get_session(session_id)

    def create_idea_job(self, payload: dict[str, Any]) -> dict:
        return self.ideas.create_job(payload)

    def list_idea_jobs(self, status: str | None = None) -> list[dict]:
        return self.ideas.list_jobs(status=status)

    def get_idea_job(self, idea_job_id: str) -> dict:
        return self.ideas.get_job(idea_job_id)

    def run_idea_job(self, idea_job_id: str) -> dict:
        return self.ideas.run_job(idea_job_id)

    def list_idea_candidates(self, idea_job_id: str) -> list[dict]:
        return self.ideas.list_candidates(idea_job_id)

    def refresh_idea_job(self, idea_job_id: str) -> dict:
        return self.ideas.refresh_job(idea_job_id)

    def list_idea_linked_runs(self, idea_job_id: str) -> list[dict]:
        return self.ideas.linked_runs(idea_job_id)

    def promote_idea_candidate(self, idea_job_id: str, candidate_id: str) -> dict:
        return self.ideas.promote_candidate(idea_job_id, candidate_id)

    def create_experiment_template(self, payload: dict[str, Any]) -> dict:
        return self.research_setup.create_template(payload)

    def list_experiment_templates(self, template_type: str | None = None) -> list[dict]:
        return self.research_setup.list_templates(template_type=template_type)

    def research_preview(self, payload: dict[str, Any]) -> dict:
        return self.research_setup.research_preview(payload)

    def create_factor_proposal(self, payload: dict[str, Any]) -> dict:
        return self.factor_lab.create_proposal(payload)

    def list_factor_proposals(self) -> list[dict]:
        return self.factor_lab.list_proposals()

    def factor_orthogonalization(self, payload: dict[str, Any]) -> dict:
        return self.factor_lab.orthogonalization(payload)


SERVICE = CryptoPlatformService()
