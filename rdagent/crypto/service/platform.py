from __future__ import annotations

import importlib.util
import json
import math
import os
from pathlib import Path
from typing import Any
from uuid import uuid4

import numpy as np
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
from rdagent.crypto.analysis.core import (
    build_backtest_report,
    build_execution_report,
    build_factor_report,
    build_model_report,
    model_diagnostics as core_model_diagnostics,
    slice_market_regimes,
    strategy_analytics as core_strategy_analytics,
    trade_quality as core_trade_quality,
)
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

    @staticmethod
    def _workbench_card(key: str, label: str, value: Any, *, detail: str = "", tone: str = "neutral", why: str = "") -> dict[str, Any]:
        return {"key": key, "label": label, "value": value, "detail": detail, "tone": tone, "why": why}

    @staticmethod
    def _metric_value(record: dict[str, Any], key: str, default: float | None = None) -> float | None:
        value = record.get(key)
        try:
            return round(float(value), 8)
        except Exception:
            return default

    @staticmethod
    def _runner_metrics(record: dict[str, Any]) -> dict[str, Any]:
        metadata = record.get("metadata") or {}
        runner_result = metadata.get("runner_result") or {}
        metrics = runner_result.get("metrics") or metadata.get("metrics") or {}
        return metrics if isinstance(metrics, dict) else {}

    @staticmethod
    def _drawdown_episode_rows(curve_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not curve_rows:
            return []
        frame = pd.DataFrame(curve_rows)
        value_column = "curve" if "curve" in frame.columns else "value"
        if value_column not in frame.columns:
            return []
        values = pd.to_numeric(frame[value_column], errors="coerce").fillna(0.0)
        running_max = values.cummax()
        drawdown = values - running_max
        episodes: list[dict[str, Any]] = []
        start_idx: int | None = None
        trough_idx: int | None = None
        trough_value = 0.0
        for idx, amount in enumerate(drawdown.tolist()):
            if amount < 0 and start_idx is None:
                start_idx = idx
                trough_idx = idx
                trough_value = amount
            elif amount < 0 and amount <= trough_value:
                trough_idx = idx
                trough_value = amount
            elif amount >= 0 and start_idx is not None:
                episodes.append(
                    {
                        "start": frame.iloc[start_idx].get("datetime") or frame.iloc[start_idx].get("index"),
                        "trough": frame.iloc[trough_idx].get("datetime") if trough_idx is not None else None,
                        "end": frame.iloc[idx].get("datetime") or frame.iloc[idx].get("index"),
                        "drawdown": round(float(trough_value), 8),
                        "duration": idx - start_idx,
                    }
                )
                start_idx = None
                trough_idx = None
                trough_value = 0.0
        if start_idx is not None:
            episodes.append(
                {
                    "start": frame.iloc[start_idx].get("datetime") or frame.iloc[start_idx].get("index"),
                    "trough": frame.iloc[trough_idx].get("datetime") if trough_idx is not None else None,
                    "end": None,
                    "drawdown": round(float(trough_value), 8),
                    "duration": len(frame) - start_idx,
                }
            )
        return episodes

    @staticmethod
    def _rows_table(title: str, rows: list[dict[str, Any]], *, why: str = "") -> dict[str, Any]:
        return {"title": title, "columns": list(rows[0].keys()) if rows else [], "rows": rows, "why": why}

    @staticmethod
    def _assistant_summary(
        *,
        conclusion: str = "",
        conclusion_detail: str = "",
        risk: str = "",
        risk_detail: str = "",
        suspicion: str = "",
        suspicion_detail: str = "",
        next_step: str = "",
        next_step_detail: str = "",
        confidence: str = "mixed",
    ) -> dict[str, Any]:
        return {
            "conclusion": conclusion,
            "conclusion_detail": conclusion_detail,
            "risk": risk,
            "risk_detail": risk_detail,
            "suspicion": suspicion,
            "suspicion_detail": suspicion_detail,
            "next_step": next_step,
            "next_step_detail": next_step_detail,
            "confidence": confidence,
        }

    def _linked_contexts(
        self,
        *,
        dataset_id: str | None = None,
        strategy_id: str | None = None,
        research_run_id: str | None = None,
        model_run_id: str | None = None,
        execution_plan_ids: list[str] | None = None,
    ) -> dict[str, Any]:
        resolved_dataset = str(dataset_id) if dataset_id else None
        resolved_strategy = str(strategy_id) if strategy_id else None
        resolved_research = str(research_run_id) if research_run_id else None
        resolved_model = str(model_run_id) if model_run_id else None
        resolved_plan_ids = [str(item) for item in (execution_plan_ids or []) if item]

        if resolved_dataset and not resolved_research:
            resolved_research = next(
                (
                    item.get("research_run_id")
                    for item in self.list_research_runs(dataset_id=resolved_dataset)
                    if item.get("research_run_id")
                ),
                None,
            )
        if resolved_dataset and not resolved_model:
            resolved_model = next(
                (
                    item.get("model_run_id")
                    for item in self.list_model_runs(dataset_id=resolved_dataset)
                    if item.get("model_run_id")
                ),
                None,
            )
        if resolved_strategy and not resolved_plan_ids:
            resolved_plan_ids = [
                item.get("plan_id")
                for item in self.list_execution_plans()
                if item.get("strategy_id") == resolved_strategy and item.get("plan_id")
            ][:6]

        return {
            "dataset_id": resolved_dataset,
            "strategy_id": resolved_strategy,
            "research_run_id": resolved_research,
            "model_run_id": resolved_model,
            "execution_plan_ids": resolved_plan_ids,
        }

    @staticmethod
    def _read_artifact_frame(path_value: str | None) -> pd.DataFrame:
        if not path_value:
            return pd.DataFrame()
        normalized = str(path_value)
        if normalized.startswith("file://"):
            normalized = normalized[7:]
        path = Path(normalized)
        if not path.exists():
            return pd.DataFrame()
        try:
            frame = pd.read_parquet(path)
        except Exception:
            return pd.DataFrame()
        if "datetime" in frame.columns:
            frame["datetime"] = pd.to_datetime(frame["datetime"], utc=True).dt.tz_localize(None)
        return frame

    def _market_regime_frame(self, dataset_id: str | None) -> pd.DataFrame:
        if not dataset_id:
            return pd.DataFrame()
        bundle = self._load_market_bundle(dataset_id)
        bars = bundle.get("bars")
        funding = bundle.get("funding")
        if bars is None or bars.empty:
            return pd.DataFrame()
        frame = bars.copy()
        if "close" in frame.columns:
            frame = frame.sort_values(["symbol", "datetime"])
            frame["return"] = frame.groupby("symbol")["close"].pct_change().fillna(0.0)
        if "quote_volume" not in frame.columns:
            frame["quote_volume"] = frame["volume"] if "volume" in frame.columns else 0.0
        if funding is not None and not funding.empty:
            join_cols = [column for column in ("datetime", "symbol") if column in frame.columns and column in funding.columns]
            funding_column = "funding_rate" if "funding_rate" in funding.columns else (funding.columns[-1] if len(funding.columns) else None)
            if join_cols and funding_column:
                frame = frame.merge(funding[join_cols + [funding_column]], on=join_cols, how="left")
                if funding_column != "funding_rate":
                    frame = frame.rename(columns={funding_column: "funding_rate"})
        return frame

    def _comparison_member_summary(self, member: dict[str, Any], comparison_type: str) -> tuple[dict[str, Any], dict[str, float], list[str]]:
        member_type = str(member.get("type") or comparison_type or "generic")
        member_id = str(member.get("id") or member.get("owner_id") or "")
        warnings: list[str] = []
        if not member_id:
            return {"id": member_id, "type": member_type, "label": "unknown"}, {}, ["Comparison member is missing an id."]
        metrics: dict[str, float] = {}
        label = member.get("label") or member_id
        status = None
        try:
            if member_type == "backtest":
                record = self.get_backtest(member_id)
                metrics = {key: self._metric_value(record.get("metrics") or {}, key) for key in ("rank_ic", "icir", "sharpe", "annualized_return_net", "turnover")}
                label = record.get("strategy_id") or member_id
                status = record.get("created_at")
            elif member_type == "research_run":
                record = self.get_research_run(member_id)
                runner_metrics = self._runner_metrics(record)
                metrics = {key: self._metric_value(runner_metrics, key) for key in ("ic", "rank_ic", "turnover", "stability")}
                label = record.get("name") or member_id
                status = record.get("status")
            elif member_type == "model_run":
                record = self.get_model_run(member_id)
                runner_metrics = self._runner_metrics(record)
                metrics = {key: self._metric_value(runner_metrics, key) for key in ("validation_metric", "test_metric", "calibration_error")}
                label = record.get("name") or member_id
                status = record.get("status")
            elif member_type == "strategy":
                record = self.get_strategy(member_id)
                latest_backtest = next(iter(self.list_backtests(strategy_id=member_id)), None)
                metrics = {key: self._metric_value((latest_backtest or {}).get("metrics") or {}, key) for key in ("rank_ic", "sharpe", "annualized_return_net", "turnover")}
                label = record.get("name") or member_id
                status = record.get("status")
            elif member_type == "execution_plan":
                record = self.get_execution_plan(member_id)
                plan_ids = {str(order.get("order_id")) for order in record.get("orders") or []}
                orders = [order for order in self.list_orders() if str(order.get("order_id")) in plan_ids]
                order_count = float(len(orders))
                fill_count = float(sum(1 for order in orders if str(order.get("status") or "").lower() == "filled"))
                cancel_count = float(sum(1 for order in orders if "cancel" in str(order.get("status") or "").lower()))
                metrics = {
                    "order_count": order_count,
                    "fill_ratio": round(fill_count / order_count, 8) if order_count else 0.0,
                    "cancel_ratio": round(cancel_count / order_count, 8) if order_count else 0.0,
                }
                label = record.get("strategy_id") or member_id
                status = record.get("mode")
            else:
                warnings.append(f"Unsupported comparison member type: {member_type}")
        except KeyError:
            warnings.append(f"Comparison member not found: {member_type}:{member_id}")
        resolved = {"id": member_id, "type": member_type, "label": label, "status": status, "metrics": {key: value for key, value in metrics.items() if value is not None}}
        return resolved, resolved["metrics"], warnings

    def analysis_factor(self, run_id: str) -> dict:
        run = self.get_research_run(run_id)
        artifacts = self.list_artifacts("research_run", run_id)
        reports = self.list_reports("research_run", run_id)
        backtests = self.list_backtests(dataset_id=run.get("dataset_id"))
        metric_rows = [
            {
                "backtest_id": item.get("backtest_id"),
                "strategy_id": item.get("strategy_id"),
                "dataset_id": item.get("dataset_id"),
                "rank_ic": self._metric_value(item.get("metrics") or {}, "rank_ic"),
                "sharpe": self._metric_value(item.get("metrics") or {}, "sharpe"),
                "annualized_return_net": self._metric_value(item.get("metrics") or {}, "annualized_return_net"),
                "turnover": self._metric_value(item.get("metrics") or {}, "turnover"),
                "created_at": item.get("created_at"),
            }
            for item in backtests
        ]
        latest = backtests[0] if backtests else {}
        rank_ic_values = [row["rank_ic"] for row in metric_rows if row.get("rank_ic") is not None]
        turnover_values = [row["turnover"] for row in metric_rows if row.get("turnover") is not None]
        best_rank_ic = max(rank_ic_values) if rank_ic_values else None
        mean_turnover = float(np.nanmean(turnover_values)) if turnover_values else None
        windows = [
            {
                "window": window.get("name"),
                "start": window.get("start"),
                "end": window.get("end"),
                "rank_ic": self._metric_value(window.get("metrics") or {}, "rank_ic"),
                "sharpe": self._metric_value(window.get("metrics") or {}, "sharpe"),
                "annualized_return_net": self._metric_value(window.get("metrics") or {}, "annualized_return_net"),
            }
            for window in (latest.get("windows") or [])
        ]
        regime_frame = self._market_regime_frame(run.get("dataset_id"))
        regime = slice_market_regimes(regime_frame) if not regime_frame.empty else {"labels": [], "regime_summary": [], "metric_summary": {}}
        warnings = [] if metric_rows else ["No backtests are currently linked to this research dataset."]
        insights = []
        next_actions = ["Compare rank IC, turnover, and window stability before promoting a factor candidate."]
        if rank_ic_values and best_rank_ic and best_rank_ic > 0.03:
            insights.append("At least one linked backtest shows positive cross-sectional signal quality.")
        if turnover_values and mean_turnover and mean_turnover > 0.35:
            warnings.append("Average turnover is elevated and may reduce deployable alpha after costs.")
            next_actions.append("Inspect rebalance cadence or holding period to reduce unnecessary churn.")
        assistant_summary = self._assistant_summary(
            conclusion=(
                "Factor signal is positive across linked backtests."
                if best_rank_ic and best_rank_ic > 0.03
                else "Factor signal is still marginal and needs broader confirmation."
                if metric_rows
                else "No linked factor backtests are available yet."
            ),
            conclusion_detail=(
                f"Best RankIC is {best_rank_ic:.4f} across {len(metric_rows)} linked backtests."
                if best_rank_ic is not None
                else "The research context has not produced enough linked backtests to assess signal quality."
            ),
            risk=(
                "Turnover pressure is elevated."
                if mean_turnover and mean_turnover > 0.35
                else "Turnover is not the dominant deployment risk in the current sample."
            ),
            risk_detail=(
                f"Mean turnover is {mean_turnover:.4f}, which can erode net alpha after costs."
                if mean_turnover is not None
                else "Turnover metrics are not yet available."
            ),
            suspicion=(
                "Window stability is thin."
                if metric_rows and len(windows) < 2
                else "Regime sensitivity should still be checked before promotion."
                if regime.get("regime_summary")
                else "The signal still lacks regime-conditioned evidence."
            ),
            suspicion_detail=(
                "Linked backtests have limited window-level evidence, so apparent IC may not be persistent."
                if metric_rows and len(windows) < 2
                else "Multiple market states are present, but the factor still needs explicit regime review."
                if regime.get("regime_summary")
                else "No regime summary is available from the linked dataset."
            ),
            next_step=next_actions[0],
            next_step_detail="Use peer comparison and window diagnostics before promoting the candidate into a live research loop.",
            confidence="strong" if len(metric_rows) >= 3 and (best_rank_ic or 0) > 0.03 else "mixed" if metric_rows else "weak",
        )
        return {
            "context": {"owner_type": "research_run", "owner_id": run_id, "dataset_id": run.get("dataset_id"), "label": run.get("name") or run_id},
            "run": run,
            "artifacts": artifacts,
            "reports": reports,
            "summary_cards": [
                self._workbench_card("backtests", "Backtests", len(metric_rows), tone="neutral", why="Linked backtest observations for this research context."),
                self._workbench_card("best_rank_ic", "Best RankIC", best_rank_ic, tone="success" if rank_ic_values and (best_rank_ic or 0) > 0 else "warn", why="Use the best linked RankIC as a quick upper bound on signal quality."),
                self._workbench_card("mean_turnover", "Mean Turnover", mean_turnover, tone="warn" if turnover_values and (mean_turnover or 0) > 0.35 else "neutral", why="Turnover is often the fastest way a promising factor becomes undeployable."),
                self._workbench_card("latest_sharpe", "Latest Sharpe", self._metric_value(latest.get("metrics") or {}, "sharpe"), tone="success" if (self._metric_value(latest.get("metrics") or {}, "sharpe") or 0) > 1 else "warn"),
            ],
            "charts": [
                {"key": "rank_ic_vs_sharpe", "title": "RankIC vs Sharpe", "kind": "scatter", "why": "Check whether signal quality translates into portfolio quality.", "rows": metric_rows},
                {"key": "turnover_distribution", "title": "Turnover Distribution", "kind": "bar", "why": "Turnover pressure often explains why high gross IC does not survive costs.", "rows": [{"label": row["backtest_id"], "value": row["turnover"]} for row in metric_rows]},
                {"key": "window_metrics", "title": "Window Metrics", "kind": "series", "why": "Window-level stability matters more than one aggregate score.", "rows": windows},
                {"key": "regime_conditioning", "title": "Regime Conditioning", "kind": "table", "why": "Regime slicing shows whether the factor depends on a narrow market state.", "rows": regime.get("regime_summary", [])},
            ],
            "tables": {
                "backtest_leaderboard": self._rows_table("Backtest Leaderboard", metric_rows, why="Compare peer backtests before trusting a single candidate."),
                "window_metrics": self._rows_table("Window Metrics", windows, why="Window stability matters more than one aggregate Sharpe or RankIC."),
                "regime_summary": self._rows_table("Regime Conditioned Summary", regime.get("regime_summary", []), why="Review which market states carry the factor and which ones break it."),
            },
            "insights": insights,
            "warnings": warnings,
            "next_actions": next_actions,
            "assistant_summary": assistant_summary,
            "linked_contexts": self._linked_contexts(
                dataset_id=run.get("dataset_id"),
                strategy_id=latest.get("strategy_id"),
                research_run_id=run_id,
            ),
            "default_table_key": "window_metrics" if windows else "backtest_leaderboard",
            "report": build_factor_report({"summary": {"backtest_count": len(metric_rows)}, "factor_reports": metric_rows}, {"owner_id": run_id}),
        }

    def analysis_model(self, run_id: str) -> dict:
        run = self.get_model_run(run_id)
        artifacts = self.list_artifacts("model_run", run_id)
        reports = self.list_reports("model_run", run_id)
        peers = self.list_model_runs(dataset_id=run.get("dataset_id"))
        rows = []
        for item in peers:
            metrics = self._runner_metrics(item)
            feature_importance = metrics.get("feature_importance") if isinstance(metrics, dict) else {}
            rows.append(
                {
                    "model_run_id": item.get("model_run_id"),
                    "name": item.get("name") or item.get("model_run_id"),
                    "status": item.get("status"),
                    "validation_metric": self._metric_value(metrics, "validation_metric"),
                    "test_metric": self._metric_value(metrics, "test_metric"),
                    "calibration_error": self._metric_value(metrics, "calibration_error"),
                    "top_feature": feature_importance.get("top_feature") if isinstance(feature_importance, dict) else None,
                    "updated_at": item.get("updated_at"),
                    }
                )
        selected_metrics = self._runner_metrics(run)
        diagnostic_frame = self._read_artifact_frame(run.get("artifact_path"))
        if diagnostic_frame.empty:
            for artifact in artifacts:
                for key in ("path", "artifact_path", "uri"):
                    diagnostic_frame = self._read_artifact_frame(artifact.get(key))
                    if not diagnostic_frame.empty:
                        break
                if not diagnostic_frame.empty:
                    break

        diagnostic_payload: dict[str, Any] = {}
        if not diagnostic_frame.empty and {"prediction", "target"}.issubset(diagnostic_frame.columns):
            regime_value: pd.Series | None = None
            if "regime" in diagnostic_frame.columns:
                regime_value = diagnostic_frame["regime"]
            elif {"volatility", "funding_rate", "quote_volume"}.intersection(diagnostic_frame.columns):
                regime_value = diagnostic_frame
            diagnostic_payload = core_model_diagnostics(
                diagnostic_frame,
                prediction_column="prediction",
                target_column="target",
                feature_importance=selected_metrics.get("feature_importance"),
                regime=regime_value,
                calibration_buckets=5,
            )

        validation_metric = self._metric_value(selected_metrics, "validation_metric")
        test_metric = self._metric_value(selected_metrics, "test_metric")
        calibration_error = self._metric_value(selected_metrics, "calibration_error")
        validation_gap = None
        if validation_metric is not None and test_metric is not None:
            validation_gap = round(float(validation_metric - test_metric), 8)

        if diagnostic_payload.get("feature_importance", {}).get("rows"):
            feature_rows = diagnostic_payload.get("feature_importance", {}).get("rows", [])
        else:
            feature_rows = []
            feature_meta = selected_metrics.get("feature_importance")
            if isinstance(feature_meta, dict):
                feature_rows.append({"feature": feature_meta.get("top_feature"), "importance": feature_meta.get("importance")})

        calibration_rows = diagnostic_payload.get("calibration_buckets") or []
        if not calibration_rows:
            ranked_rows = [row for row in rows if row.get("validation_metric") is not None or row.get("test_metric") is not None]
            calibration_rows = [
                {
                    "bucket": f"peer_{index + 1}",
                    "count": 1,
                    "prediction_mean": row.get("validation_metric"),
                    "target_mean": row.get("test_metric"),
                    "residual_mean": (
                        round(float((row.get("validation_metric") or 0) - (row.get("test_metric") or 0)), 8)
                        if row.get("validation_metric") is not None and row.get("test_metric") is not None
                        else None
                    ),
                    "mae": (
                        round(abs(float((row.get("validation_metric") or 0) - (row.get("test_metric") or 0))), 8)
                        if row.get("validation_metric") is not None and row.get("test_metric") is not None
                        else None
                    ),
                    "directional_hit_rate": 1.0 if (row.get("validation_metric") or 0) * (row.get("test_metric") or 0) >= 0 else 0.0,
                }
                for index, row in enumerate(ranked_rows[:5])
            ]

        residual_histogram_rows = []
        histogram = diagnostic_payload.get("residual_analysis", {}).get("histogram", {})
        bins = histogram.get("bins") or []
        counts = histogram.get("counts") or []
        if bins and counts:
            for index, count in enumerate(counts):
                left = bins[index] if index < len(bins) else None
                right = bins[index + 1] if index + 1 < len(bins) else None
                residual_histogram_rows.append({"bucket": f"{left} → {right}", "count": count})
        elif rows:
            residual_histogram_rows = [
                {
                    "bucket": row.get("name") or row.get("model_run_id"),
                    "count": abs(round(float((row.get("validation_metric") or 0) - (row.get("test_metric") or 0)), 8)),
                }
                for row in rows
                if row.get("validation_metric") is not None and row.get("test_metric") is not None
            ]

        scatter_rows = [
            {
                "label": row.get("name") or row.get("model_run_id"),
                "prediction": row.get("validation_metric"),
                "realized": row.get("test_metric"),
                "calibration_error": row.get("calibration_error"),
            }
            for row in rows
        ]
        rolling_quality_rows = [
            {
                "step": index + 1,
                "updated_at": row.get("updated_at"),
                "validation_metric": row.get("validation_metric"),
                "test_metric": row.get("test_metric"),
                "calibration_error": row.get("calibration_error"),
            }
            for index, row in enumerate(rows)
        ]
        warnings = []
        if diagnostic_frame.empty:
            warnings.append("Prediction-level artifacts are limited; model diagnostics currently rely on runner summaries.")
        if validation_gap is not None and validation_gap > 0.1:
            warnings.append("Validation quality is materially above test quality, which may indicate optimistic in-sample fit.")
        insights = []
        if (validation_metric or 0) > 0.3:
            insights.append("Validation quality is strong enough to justify deeper stability and robustness review.")
        if diagnostic_payload.get("residual_analysis", {}).get("summary", {}).get("mae") is not None:
            insights.append("Residual diagnostics are available from prediction-level artifacts for this model run.")
        next_actions = ["Compare validation, test, and calibration error against peer model runs before promotion."]
        assistant_summary = self._assistant_summary(
            conclusion=(
                "Model quality is directionally promising."
                if (validation_metric or 0) > 0.3
                else "Model quality is still too weak for confident promotion."
            ),
            conclusion_detail=(
                f"Validation is {validation_metric:.4f}, test is {test_metric:.4f}, and calibration error is {calibration_error:.4f}."
                if validation_metric is not None and test_metric is not None and calibration_error is not None
                else "Only partial runner metrics are available for this model run."
            ),
            risk=(
                "Generalization gap is elevated."
                if validation_gap is not None and validation_gap > 0.1
                else "Generalization gap is not the dominant risk in the current summary."
            ),
            risk_detail=(
                f"Validation minus test is {validation_gap:.4f}; re-check robustness before deployment."
                if validation_gap is not None
                else "Gap metrics are incomplete because one or more runner metrics are missing."
            ),
            suspicion=(
                "Diagnostics are summary-based rather than sample-based."
                if diagnostic_frame.empty
                else "Feature importance concentration may create fragility."
                if feature_rows
                else "No concentrated feature dependency is visible from current artifacts."
            ),
            suspicion_detail=(
                "Without prediction-level artifacts, the bench relies on peer summaries and may miss calibration failure modes."
                if diagnostic_frame.empty
                else f"Top feature is {feature_rows[0].get('feature') or '-'} and should be checked for stability over time."
                if feature_rows
                else "No feature importance rows are available."
            ),
            next_step=next_actions[0],
            next_step_detail="Review peer ranking, calibration buckets, and statistical diagnostics together before promotion.",
            confidence="strong" if (validation_metric or 0) > 0.3 and diagnostic_payload else "mixed" if rows else "weak",
        )
        return {
            "context": {"owner_type": "model_run", "owner_id": run_id, "dataset_id": run.get("dataset_id"), "label": run.get("name") or run_id},
            "run": run,
            "artifacts": artifacts,
            "reports": reports,
            "summary_cards": [
                self._workbench_card("validation_metric", "Validation", validation_metric, tone="success", why="Use validation quality as the first screen, not the final decision."),
                self._workbench_card("test_metric", "Test", test_metric, tone="warn", why="Out-of-sample performance matters more than leaderboard rank."),
                self._workbench_card("validation_gap", "Val/Test Gap", validation_gap, tone="danger" if (validation_gap or 0) > 0.1 else "neutral", why="A wide gap often signals fragile fitting."),
                self._workbench_card("calibration_error", "Calibration Error", calibration_error, tone="neutral", why="Calibration matters when forecasts drive sizing and conviction."),
                self._workbench_card("peer_runs", "Peer Runs", len(rows), tone="neutral", why="Peer ranking prevents overconfidence in a single run."),
            ],
            "charts": [
                {"key": "prediction_scatter", "title": "Prediction vs Realized", "kind": "scatter", "why": "Check whether the ranking of forecasts survives in realized targets.", "rows": scatter_rows},
                {"key": "residual_histogram", "title": "Residual Histogram", "kind": "bar", "why": "Residual shape reveals whether error is symmetric or dominated by tails.", "rows": residual_histogram_rows},
                {"key": "calibration_by_decile", "title": "Calibration by Decile", "kind": "bar", "why": "Calibration should be monotone if model scores carry information.", "rows": calibration_rows},
                {"key": "rolling_quality", "title": "Rolling Validation/Test", "kind": "series", "why": "Quality should be stable across updates, not only in one point estimate.", "rows": rolling_quality_rows},
                {"key": "feature_importance", "title": "Feature Importance", "kind": "bar", "why": "Concentrated feature importance can indicate fragility.", "rows": feature_rows},
            ],
            "tables": {
                "model_peer_table": self._rows_table("Peer Model Table", rows, why="Peer runs provide the simplest guardrail against overfitting to one run."),
                "calibration_proxy": self._rows_table("Calibration / Decile Table", calibration_rows, why="Compare forecast buckets against realized outcomes or peer-level proxies."),
                "feature_importance": self._rows_table("Feature Importance", feature_rows, why="Feature concentration can be useful, but it is often where fragility hides."),
                "residual_histogram": self._rows_table("Residual Histogram", residual_histogram_rows, why="Tail-heavy residuals warrant caution even if average error looks acceptable."),
            },
            "insights": insights,
            "warnings": warnings,
            "next_actions": next_actions,
            "assistant_summary": assistant_summary,
            "linked_contexts": self._linked_contexts(
                dataset_id=run.get("dataset_id"),
                research_run_id=next((item.get("research_run_id") for item in self.list_research_runs(dataset_id=run.get("dataset_id")) if item.get("research_run_id")), None),
                model_run_id=run_id,
            ),
            "default_table_key": "calibration_proxy" if calibration_rows else "model_peer_table",
            "report": build_model_report(
                diagnostic_payload or {"summary": {"count": len(rows), "pearson": validation_metric}, "feature_importance": {"rows": feature_rows}},
                {"owner_id": run_id},
            ),
        }

    def analysis_strategy(self, strategy_id: str) -> dict:
        strategy = self.get_strategy(strategy_id)
        backtests = self.list_backtests(strategy_id=strategy_id)
        latest = backtests[0] if backtests else {}
        artifact_frame = self._read_artifact_frame(latest.get("artifact_path"))
        if not artifact_frame.empty:
            strategy_frame = artifact_frame.copy()
            if "datetime" in strategy_frame.columns:
                strategy_frame["datetime"] = pd.to_datetime(strategy_frame["datetime"], utc=True).dt.tz_localize(None)
            if "symbol" not in strategy_frame.columns:
                strategy_frame["symbol"] = strategy_id
            if {"datetime", "symbol"}.issubset(strategy_frame.columns):
                strategy_frame = strategy_frame.set_index(["datetime", "symbol"]).sort_index()
            if "return" in strategy_frame.columns:
                strategy_frame["pnl"] = strategy_frame["return"]
            if "net_exposure" in strategy_frame.columns:
                strategy_frame["position"] = strategy_frame["net_exposure"]
            if "turnover" in strategy_frame.columns:
                strategy_frame["rebalance"] = strategy_frame["turnover"].fillna(0.0) > 0
            analytics = core_strategy_analytics(strategy_frame, pnl_column="pnl", position_column="position", rebalance_column="rebalance")
        else:
            analytics = {"pnl_curve_summary": {"series": [], "summary": {}, "drawdown": {}}, "long_short_attribution": {"summary": {}, "top_contributors": []}, "exposure_decomposition": {"series": [], "summary": {}}, "turnover_rebalance_impact": {"series": [], "summary": {}}, "capacity_proxy": {"summary": {}}}
        regime_frame = self._market_regime_frame(latest.get("dataset_id"))
        regime = slice_market_regimes(regime_frame) if not regime_frame.empty else {"labels": [], "regime_summary": [], "metric_summary": {}}
        drawdown_rows = self._drawdown_episode_rows(analytics.get("pnl_curve_summary", {}).get("series", []))
        summary = analytics.get("pnl_curve_summary", {}).get("summary", {})
        turnover_rows = analytics.get("turnover_rebalance_impact", {}).get("series", [])
        warnings = [] if not artifact_frame.empty else ["No backtest artifact is available for this strategy yet."]
        insights = []
        if (summary.get("sharpe") or 0) > 1:
            insights.append("The latest strategy artifact shows acceptable risk-adjusted performance on a simple Sharpe basis.")
        next_actions = ["Inspect drawdown episodes and regime-conditioned behavior before promoting the strategy."]
        assistant_summary = self._assistant_summary(
            conclusion=(
                "Strategy quality is investable on a simple risk-adjusted basis."
                if (summary.get("sharpe") or 0) > 1
                else "Strategy quality is still too weak or too unstable for promotion."
            ),
            conclusion_detail=(
                f"Sharpe is {(summary.get('sharpe') or 0):.4f} with total PnL {(summary.get('total') or 0):.4f}."
                if backtests
                else "No backtest artifact is linked to this strategy yet."
            ),
            risk=(
                "Drawdown is the dominant deployment risk."
                if abs(analytics.get('pnl_curve_summary', {}).get('drawdown', {}).get('max_drawdown') or 0) > 0.05
                else "Drawdown is not the dominant visible risk in the current artifact."
            ),
            risk_detail=(
                f"Max drawdown is {analytics.get('pnl_curve_summary', {}).get('drawdown', {}).get('max_drawdown') or 0:.4f}."
                if backtests
                else "Risk cannot be assessed without a backtest artifact."
            ),
            suspicion=(
                "Regime dependence needs review."
                if regime.get("regime_summary")
                else "Regime evidence is missing from the current dataset."
            ),
            suspicion_detail=(
                "Strategy behavior should be checked across market states, not only on aggregate Sharpe."
                if regime.get("regime_summary")
                else "No regime slice is available from the current linked dataset."
            ),
            next_step=next_actions[0],
            next_step_detail="Review drawdown episodes, contributors, and regime slices together before promotion.",
            confidence="strong" if backtests and (summary.get("sharpe") or 0) > 1 else "mixed" if backtests else "weak",
        )
        return {
            "context": {"owner_type": "strategy", "owner_id": strategy_id, "dataset_id": latest.get("dataset_id"), "label": strategy.get("name") or strategy_id},
            "strategy": strategy,
            "backtests": backtests,
            "summary_cards": [
                self._workbench_card("latest_total", "Latest Total", summary.get("total"), tone="success" if (summary.get("total") or 0) > 0 else "warn"),
                self._workbench_card("latest_sharpe", "Sharpe", summary.get("sharpe"), tone="success" if (summary.get("sharpe") or 0) > 1 else "warn"),
                self._workbench_card("max_drawdown", "Max Drawdown", analytics.get("pnl_curve_summary", {}).get("drawdown", {}).get("max_drawdown"), tone="danger"),
                self._workbench_card("mean_turnover", "Mean Turnover", analytics.get("turnover_rebalance_impact", {}).get("summary", {}).get("mean_turnover"), tone="warn", why="Turnover converts paper alpha into implementation cost."),
                self._workbench_card("regimes", "Regimes", len(regime.get("regime_summary", [])), tone="neutral"),
            ],
            "charts": [
                {"key": "pnl_curve", "title": "PnL Curve", "kind": "series", "why": "Cumulative PnL highlights persistence and breakdown points.", "rows": analytics.get("pnl_curve_summary", {}).get("series", [])},
                {"key": "exposure", "title": "Exposure", "kind": "series", "why": "Gross and net exposure reveal leverage concentration over time.", "rows": analytics.get("exposure_decomposition", {}).get("series", [])},
                {"key": "turnover_profile", "title": "Turnover / Rebalance Profile", "kind": "series", "why": "Turnover clusters often explain why gross backtests degrade in production.", "rows": turnover_rows},
                {"key": "regime_summary", "title": "Regime Summary", "kind": "table", "why": "Market-state slicing explains where the strategy works and where it degrades.", "rows": regime.get("regime_summary", [])},
            ],
            "tables": {
                "drawdown_episodes": self._rows_table("Drawdown Episodes", drawdown_rows, why="Drawdown episodes explain whether pain is fast, deep, or persistent."),
                "contributors": self._rows_table("Top Contributors", analytics.get("long_short_attribution", {}).get("top_contributors", []), why="A small set of contributors can make apparent diversification illusory."),
                "turnover_profile": self._rows_table("Turnover / Rebalance Profile", turnover_rows, why="Inspect how often the strategy rotates and whether rebalances dominate turnover."),
                "regimes": self._rows_table("Regime Summary", regime.get("regime_summary", []), why="A strategy that only works in one regime should not be treated as generally robust."),
            },
            "insights": insights,
            "warnings": warnings,
            "next_actions": next_actions,
            "analytics": analytics,
            "regime": regime,
            "assistant_summary": assistant_summary,
            "linked_contexts": self._linked_contexts(
                dataset_id=latest.get("dataset_id"),
                strategy_id=strategy_id,
            ),
            "default_table_key": "drawdown_episodes" if drawdown_rows else "contributors",
            "report": build_backtest_report(analytics, {"owner_id": strategy_id, "latest_backtest_id": latest.get("backtest_id")}),
        }

    def analysis_execution(self, plan_id: str) -> dict:
        plan = self.get_execution_plan(plan_id)
        artifacts = self.list_artifacts("execution_plan", plan_id)
        latest_backtest = next(iter(self.list_backtests(strategy_id=plan.get("strategy_id"))), None)
        order_ids = {str(item.get("order_id")) for item in plan.get("orders") or []}
        orders = [item for item in self.list_orders() if str(item.get("order_id")) in order_ids]
        fills = [item for item in orders if str(item.get("status") or "").lower() == "filled"]
        quality = core_trade_quality(pd.DataFrame(orders), pd.DataFrame(fills))
        lifecycle_buckets = []
        if orders:
            bucket_frame = pd.DataFrame(orders).fillna("")
            for status_value, group in bucket_frame.groupby(bucket_frame.get("status", pd.Series("UNKNOWN", index=bucket_frame.index)).astype(str), sort=True):
                lifecycle_buckets.append(
                    {
                        "status": str(status_value),
                        "count": int(group.shape[0]),
                        "quantity": round(float(pd.to_numeric(group.get("quantity", 0), errors="coerce").fillna(0.0).sum()), 8),
                    }
                )
        delay_summary = quality.get("delay", {}).get("summary", {})
        outlier_rows = sorted(
            quality.get("order_fill_timeline", []),
            key=lambda row: abs(float(row.get("event_qty") or row.get("quantity") or 0)),
            reverse=True,
        )[:8]
        warnings = []
        if (quality.get("cancel_ratio", {}).get("count") or 0) > 0.2:
            warnings.append("Cancel ratio is elevated and may indicate poor order placement quality.")
        next_actions = ["Inspect lifecycle outliers and cancellation clusters before changing execution parameters."]
        assistant_summary = self._assistant_summary(
            conclusion=(
                "Execution quality is stable."
                if (quality.get("fill_ratio", {}).get("quantity") or 0) >= 0.9 and (quality.get("cancel_ratio", {}).get("count") or 0) < 0.2
                else "Execution quality still has visible friction."
            ),
            conclusion_detail=(
                f"Fill ratio is {(quality.get('fill_ratio', {}).get('quantity') or 0):.4f}, cancel ratio is {(quality.get('cancel_ratio', {}).get('count') or 0):.4f}."
            ),
            risk=(
                "Cancellation pressure is elevated."
                if (quality.get("cancel_ratio", {}).get("count") or 0) > 0.2
                else "Cancellation pressure is not the dominant execution risk."
            ),
            risk_detail=(
                f"Mean slippage is {(quality.get('slippage_breakdown', {}).get('summary', {}).get('mean_bps') or 0):.4f} bps and p95 delay is {(delay_summary.get('p95_seconds') or 0):.4f} seconds."
            ),
            suspicion=(
                "Lifecycle outliers deserve review."
                if outlier_rows
                else "No lifecycle outlier table is available."
            ),
            suspicion_detail=(
                "Large or repeated outliers can indicate execution parameter mismatch rather than one-off noise."
                if outlier_rows
                else "There are no lifecycle rows to review."
            ),
            next_step=next_actions[0],
            next_step_detail="Review status buckets, outliers, and slippage side-by-side before changing order logic.",
            confidence="strong" if orders and (quality.get("fill_ratio", {}).get("quantity") or 0) >= 0.9 else "mixed" if orders else "weak",
        )
        return {
            "context": {"owner_type": "execution_plan", "owner_id": plan_id, "label": plan.get("strategy_id") or plan_id},
            "plan": plan,
            "artifacts": artifacts,
            "summary_cards": [
                self._workbench_card("orders", "Orders", len(orders), tone="neutral"),
                self._workbench_card("fill_ratio", "Fill Ratio", quality.get("fill_ratio", {}).get("quantity"), tone="success" if (quality.get("fill_ratio", {}).get("quantity") or 0) >= 0.9 else "warn"),
                self._workbench_card("cancel_ratio", "Cancel Ratio", quality.get("cancel_ratio", {}).get("count"), tone="warn"),
                self._workbench_card("slippage_mean", "Mean Slippage", quality.get("slippage_breakdown", {}).get("summary", {}).get("mean_bps"), tone="danger" if abs(quality.get("slippage_breakdown", {}).get("summary", {}).get("mean_bps") or 0) > 10 else "neutral"),
                self._workbench_card("delay_p95", "P95 Delay", delay_summary.get("p95_seconds"), tone="warn", why="Tail latency often hurts realized execution more than mean delay."),
            ],
            "charts": [
                {"key": "timeline", "title": "Order Timeline", "kind": "table", "why": "Lifecycle order shows where execution breaks down.", "rows": quality.get("order_fill_timeline", [])},
                {"key": "slippage", "title": "Slippage by Side", "kind": "bar", "why": "Signed slippage isolates execution asymmetry by side.", "rows": quality.get("slippage_breakdown", {}).get("by_side", [])},
                {"key": "lifecycle_buckets", "title": "Lifecycle Buckets", "kind": "bar", "why": "Status buckets show whether the strategy mainly fills, cancels, or stalls.", "rows": lifecycle_buckets},
            ],
            "tables": {
                "timeline": self._rows_table("Order Timeline", quality.get("order_fill_timeline", []), why="Inspect the exact lifecycle sequence when fills, cancels, and delays diverge."),
                "lifecycle_buckets": self._rows_table("Lifecycle Buckets", lifecycle_buckets, why="Compare status composition before changing execution logic."),
                "outliers": self._rows_table("Lifecycle Outliers", outlier_rows, why="Large or repeated outliers can reveal parameter mismatch and venue friction."),
                "mismatches": self._rows_table("Reconcile Mismatch Summary", [quality.get("reconcile_mismatch_summary", {}).get("summary", {})] if quality.get("reconcile_mismatch_summary", {}).get("summary") else [], why="Mismatch summary is the fastest way to spot missing fills or quantity drift."),
            },
            "insights": ["Execution quality should be judged jointly on fill ratio, delay, slippage, and cancel behavior."],
            "warnings": warnings,
            "next_actions": next_actions,
            "quality": quality,
            "assistant_summary": assistant_summary,
            "linked_contexts": self._linked_contexts(
                dataset_id=(latest_backtest or {}).get("dataset_id"),
                strategy_id=plan.get("strategy_id"),
                execution_plan_ids=[plan_id],
            ),
            "default_table_key": "timeline",
            "report": build_execution_report(quality, {"owner_id": plan_id}),
        }

    def analysis_statistical(self, owner_type: str, owner_id: str) -> dict:
        sample = self._statistical_sample(owner_type, owner_id)
        payload = statistical_diagnostics(sample, max_lag=20)
        sample_count = int(payload.get("summary_cards", [{}])[0].get("value") or 0) if payload.get("summary_cards") else len(sample)
        warnings = list(payload.get("warnings") or [])
        if sample_count < 20:
            warnings.append("Sample is small; distribution and significance tests should be treated as directional only.")
        payload["warnings"] = warnings
        payload["next_actions"] = payload.get("next_actions") or [
            "Check significance, dependence, and tail shape together before trusting the average."
        ]
        payload["assistant_summary"] = self._assistant_summary(
            conclusion=(
                "Distribution diagnostics are usable."
                if payload.get("status") != "insufficient_data"
                else "Statistical diagnostics are not reliable yet."
            ),
            conclusion_detail=(
                f"Sample count is {sample_count} and the current mean is {payload.get('confidence_interval', {}).get('mean', 0):.5f}."
                if payload.get("status") != "insufficient_data"
                else payload.get("reason", "Insufficient data for statistical diagnostics.")
            ),
            risk=warnings[0] if warnings else "No explicit statistical risk warning is active.",
            risk_detail=(
                "Tail shape, dependence, and robust mean significance should be reviewed jointly."
                if payload.get("status") != "insufficient_data"
                else "There are not enough observations to form a stable distributional view."
            ),
            suspicion=(
                "Tail shape is non-normal."
                if any("tail" in str(item).lower() or "jarque" in str(item).lower() for item in warnings + payload.get("insights", []))
                else "No dominant suspicious statistical pattern is highlighted."
            ),
            suspicion_detail=(
                "Heavy tails or unstable mean estimates can invalidate naive expectation-driven decisions."
                if payload.get("status") != "insufficient_data"
                else "Suspicion assessment is blocked by insufficient sample size."
            ),
            next_step=(payload.get("next_actions") or ["Collect more observations before making a distributional claim."])[0],
            next_step_detail="Use these diagnostics to decide whether average performance, dependence structure, and tails support the current hypothesis.",
            confidence="strong" if sample_count >= 50 else "mixed" if sample_count >= 20 else "weak",
        )
        payload["linked_contexts"] = self._linked_contexts(
            research_run_id=owner_id if owner_type == "research_run" else None,
            model_run_id=owner_id if owner_type == "model_run" else None,
            strategy_id=owner_id if owner_type == "strategy" else None,
            execution_plan_ids=[owner_id] if owner_type == "execution_plan" else None,
        )
        payload["default_table_key"] = "diagnostics"
        return {"owner_type": owner_type, "owner_id": owner_id, **payload}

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

    def import_factor_verification(self, payload: dict[str, Any]) -> dict[str, Any]:
        result_path = Path(payload.get("result_path") or "output/crypto-factor-test/factor_ic_results.json")
        panel_path = Path(payload.get("panel_path") or "output/crypto-factor-test/qlib_compatible_factor_panel.parquet")
        if not result_path.is_absolute():
            result_path = Path.cwd() / result_path
        if not panel_path.is_absolute():
            panel_path = Path.cwd() / panel_path
        if not result_path.exists():
            raise ValueError(f"Factor result file not found: {result_path}")
        factors = json.loads(result_path.read_text(encoding="utf-8"))
        if not isinstance(factors, list) or not factors:
            raise ValueError("Factor result file does not contain factor rows.")
        factors = sorted(factors, key=lambda item: float(item.get("sharpe") or 0), reverse=True)
        primary = payload.get("primary_factor") or factors[0]["name"]
        diagnostics_path = Path(payload.get("diagnostics_path") or result_path.parent / "promotion_diagnostics.json")
        if not diagnostics_path.is_absolute():
            diagnostics_path = Path.cwd() / diagnostics_path
        diagnostics = json.loads(diagnostics_path.read_text(encoding="utf-8")) if diagnostics_path.exists() else {}
        dataset_id = payload.get("dataset_id") or f"factor-verification-{utc_now_iso()[:10]}"
        symbols_path = result_path.parent / "symbols.json"
        symbols = json.loads(symbols_path.read_text(encoding="utf-8")) if symbols_path.exists() else []
        dataset = {
            "dataset_id": dataset_id,
            "name": payload.get("dataset_name") or "Top100 Crypto Factor Verification 2023-2025",
            "venue": "binance",
            "market_types": ["usdt_m_perp"],
            "symbols": symbols,
            "data_types": ["bars", "funding"],
            "requested_range": {"start": "2023-01-01", "end": "2025-12-31"},
            "actual_range": {"start": "2023-01-01", "end": "2025-12-31"},
            "coverage_report": {
                "coverage_pct": 100.0,
                "warnings": ["Open-interest historical endpoint does not support the requested historical window."],
            },
            "status": "ready",
            "created_at": utc_now_iso(),
            "metadata": {
                "source": "crypto_factor_frontend_test",
                "panel_path": str(panel_path),
                "result_path": str(result_path),
                "train_range": {"start": "2023-01-01", "end": "2024-12-31"},
                "test_range": {"start": "2025-01-01", "end": "2025-12-31"},
            },
        }
        try:
            self.repo.get_record("datasets", "dataset_id", dataset_id)
            self.repo.update_record("datasets", "dataset_id", dataset_id, dataset)
        except KeyError:
            self.repo.append_record("datasets", dataset)

        vectors = []
        labels = []
        proposals = []
        for item in factors:
            proposals.append(
                self.factor_lab.create_proposal(
                    {
                        "proposal_id": f"factor-{item['name']}",
                        "title": item["name"],
                        "idea_text": item.get("description") or item["name"],
                        "symbolic_text": item.get("formula") or item["name"],
                        "source": "factor_verification_import",
                        "review_state": "review" if item["name"] == primary else "candidate",
                        "shortlist_state": "shortlisted" if item["name"] == primary else "candidate",
                        "quality_score": max(0.0, min(1.0, 0.5 + float(item.get("sharpe") or 0) / 6.0)),
                        "metadata": {"dataset_id": dataset_id, "metrics": item, "primary": item["name"] == primary},
                    }
                )
            )
            labels.append(item["name"])
            vectors.append(
                [
                    float(item.get("train_ic") or 0),
                    float(item.get("train_rank_ic") or 0),
                    float(item.get("test_ic") or 0),
                    float(item.get("test_rank_ic") or 0),
                    float(item.get("sharpe") or 0),
                    float(item.get("annualized_return") or 0),
                    float(item.get("turnover") or 0),
                ]
            )

        members = [{"type": "factor", "id": item["name"], "label": item["name"], "metrics": item} for item in factors]
        comparison = self.collaboration.create_comparison(
            {
                "comparison_type": "factor_verification",
                "members": members,
                "metrics": {"member_count": len(members), "aligned_metric_count": 6, "primary_factor": primary, "winner_by_sharpe": factors[0]["name"]},
                "resolved_members": members,
                "aligned_metrics": ["train_ic", "train_rank_ic", "test_ic", "test_rank_ic", "sharpe", "turnover"],
                "differences": [
                    {
                        "metric": metric,
                        "spread": round(max(float(item.get(metric) or 0) for item in factors) - min(float(item.get(metric) or 0) for item in factors), 8),
                        "rows": [{"member_id": item["name"], "label": item["name"], "metric": metric, "value": item.get(metric)} for item in factors],
                    }
                    for metric in ["train_rank_ic", "test_ic", "sharpe", "turnover"]
                ],
                "winner_by_metric": {
                    metric: {
                        "member_id": max(factors, key=lambda item: float(item.get(metric) or 0))["name"],
                        "value": max(float(item.get(metric) or 0) for item in factors),
                    }
                    for metric in ["train_ic", "train_rank_ic", "test_ic", "test_rank_ic", "sharpe"]
                },
                "warnings": [
                    "mom_20d_lowvol has strong 2025 backtest Sharpe but weak 2023-2024 RankIC stability.",
                    "Open-interest historical coverage is unavailable for the requested 2023-2024 window.",
                    (diagnostics.get("recommendation") or {}).get("reason") or "Rolling/regime diagnostics are required before promotion.",
                ],
                "metadata": {"dataset_id": dataset_id, "primary_factor": primary},
            }
        )
        orthogonalization = self.factor_lab.orthogonalization({"labels": labels, "vectors": vectors})
        memo = self.create_memo(
            {
                "owner_type": "factor_verification",
                "owner_id": comparison["comparison_id"],
                "title": f"{primary} / factor promotion memo",
                "summary": f"{primary} is the 2025 Sharpe winner, but promotion requires rolling IC and regime validation.",
                "body_markdown": (
                    f"Conclusion: {primary} has the strongest 2025 backtest Sharpe among the five generated factors.\n"
                    "Risk: 2023-2024 RankIC stability is weak, so this should not be promoted without rolling IC and regime checks.\n"
                    "Next: run cost sensitivity, factor correlation, and regime-conditioned IC before production use."
                ),
                "review_state": "draft",
                "metadata": {"primary_factor": primary, "dataset_id": dataset_id},
            }
        )
        record = {
            "verification_id": f"factor-verification-{uuid4().hex}",
            "dataset_id": dataset_id,
            "primary_factor": primary,
            "factors": factors,
            "comparison": comparison,
            "memo": memo,
            "orthogonalization": orthogonalization,
            "proposals": proposals,
            "diagnostics": diagnostics,
            "result_path": str(result_path),
            "panel_path": str(panel_path),
            "diagnostics_path": str(diagnostics_path) if diagnostics_path.exists() else None,
            "created_at": utc_now_iso(),
        }
        return self.repo.append_record("factor_verifications", record)

    def list_factor_verifications(self) -> list[dict[str, Any]]:
        return sorted(self.repo.load_records("factor_verifications"), key=lambda item: item.get("created_at") or "", reverse=True)

    def get_factor_verification(self, verification_id: str) -> dict[str, Any]:
        return self.repo.get_record("factor_verifications", "verification_id", verification_id)

    def analysis_factor_verification(self, verification_id: str) -> dict[str, Any]:
        record = self.get_factor_verification(verification_id)
        factors = record.get("factors") or []
        primary = record.get("primary_factor")
        primary_row = next((item for item in factors if item.get("name") == primary), factors[0] if factors else {})
        diagnostics = record.get("diagnostics") or {}
        cost_rows = diagnostics.get("cost_sensitivity") or []
        if not cost_rows:
            for cost in [0, 2, 5, 10, 20]:
                turnover = float(primary_row.get("turnover") or 0)
                annualized = float(primary_row.get("annualized_return") or 0) - turnover * cost / 10000.0 * 365
                cost_rows.append({"cost_bps": cost, "annualized_return": annualized, "turnover": turnover})
        rolling_rows = diagnostics.get("rolling_ic_63d") or []
        regime_rows = diagnostics.get("regime_ic_2025") or []
        corr = diagnostics.get("factor_correlation") or {}
        corr_rows = []
        labels = corr.get("labels") or []
        matrix = corr.get("matrix") or []
        for row_idx, label in enumerate(labels):
            for col_idx, other in enumerate(labels):
                if row_idx <= col_idx:
                    continue
                corr_rows.append({"factor_a": label, "factor_b": other, "spearman_corr": matrix[row_idx][col_idx] if row_idx < len(matrix) and col_idx < len(matrix[row_idx]) else None})
        recommendation = diagnostics.get("recommendation") or {}
        return {
            "context": {"owner_type": "factor_verification", "owner_id": verification_id, "dataset_id": record.get("dataset_id"), "label": primary},
            "summary_cards": [
                self._workbench_card("factor_count", "Factors", len(factors), tone="neutral", why="Number of candidate factors in this verification set."),
                self._workbench_card("primary_test_ic", "2025 IC", primary_row.get("test_ic"), tone="success", why="Out-of-sample 2025 Pearson IC."),
                self._workbench_card("primary_train_rank_ic", "Train RankIC", primary_row.get("train_rank_ic"), tone="warn", why="2023-2024 RankIC stability screen."),
                self._workbench_card("primary_sharpe", "2025 Sharpe", primary_row.get("sharpe"), tone="success", why="Qlib-style long-short backtest Sharpe."),
                self._workbench_card("primary_turnover", "Turnover", primary_row.get("turnover"), tone="warn", why="Turnover determines cost sensitivity."),
            ],
            "charts": [
                {"key": "factor_rank_ic", "title": "RankIC by Factor", "kind": "bar", "why": "Compare train and test rank IC stability.", "rows": factors},
                {"key": "rolling_ic_63d", "title": "63D Rolling IC / RankIC", "kind": "series", "why": "Rolling IC separates persistent edge from one-off annual performance.", "rows": rolling_rows},
                {"key": "regime_ic_2025", "title": "2025 Regime-Conditioned RankIC", "kind": "bar", "why": "Regime slicing checks whether 2025 performance depends on a narrow state.", "rows": regime_rows},
                {"key": "cost_sensitivity", "title": "Cost Sensitivity", "kind": "series", "why": "Check if the candidate survives plausible fee/slippage assumptions.", "rows": cost_rows},
                {"key": "orthogonalization", "title": "Factor Correlation / Orthogonalization", "kind": "matrix", "why": "Reject redundant factors before ensemble construction.", "rows": record.get("orthogonalization", {}).get("scree_points", [])},
            ],
            "tables": {
                "factor_results": self._rows_table("Factor Results", factors, why="Review IC, RankIC, Sharpe, return, drawdown, and turnover together."),
                "rolling_ic_63d": self._rows_table("63D Rolling IC", rolling_rows[-20:], why="Latest rolling IC values show whether the factor was decaying or improving into 2025."),
                "regime_ic_2025": self._rows_table("2025 Regime IC", regime_rows, why="A factor that only works in one regime should stay on watchlist."),
                "cost_sensitivity": self._rows_table("Cost Sensitivity", cost_rows, why="High-turnover factors can lose most of their edge under realistic costs."),
                "factor_correlation": self._rows_table("Factor Correlation Matrix", corr_rows, why="Highly correlated factors should be orthogonalized before ensemble use."),
                "correlation_scree": self._rows_table("Correlation Scree", record.get("orthogonalization", {}).get("scree_points", []), why="Scree concentration indicates redundant factor directions."),
            },
            "insights": [f"{primary} is the 2025 Sharpe winner in this five-factor verification set."],
            "warnings": [
                "The primary factor's 2023-2024 RankIC is not stable enough for immediate promotion.",
                "Historical open-interest coverage was unavailable from Binance for the requested window.",
                recommendation.get("reason") or "Rolling and regime confirmation are required.",
            ],
            "next_actions": [recommendation.get("promote_if") or "Run rolling IC, regime-conditioned IC, and cost sensitivity before promotion."],
            "assistant_summary": self._assistant_summary(
                conclusion=f"{primary} is the leading candidate but not yet production-ready.",
                conclusion_detail=f"2025 IC={primary_row.get('test_ic')}, Sharpe={primary_row.get('sharpe')}, train RankIC={primary_row.get('train_rank_ic')}.",
                risk="Cross-period stability is weak.",
                risk_detail="The 2025 backtest is strong, but 2023-2024 RankIC does not confirm persistent monotonic ranking.",
                suspicion="2025 may be a favorable regime rather than durable alpha.",
                suspicion_detail="Regime and rolling IC checks are required before promotion.",
                next_step="Run rolling IC, regime-conditioned IC, and cost sensitivity before promotion.",
                next_step_detail=recommendation.get("promote_if") or "Only promote if the factor remains useful after cost and regime stress tests.",
                confidence="mixed",
            ),
            "linked_contexts": {"dataset_id": record.get("dataset_id"), "strategy_id": None, "research_run_id": None, "model_run_id": None, "execution_plan_ids": []},
            "default_table_key": "factor_results",
            "comparison": record.get("comparison"),
            "memo": record.get("memo"),
            "orthogonalization": record.get("orthogonalization"),
            "diagnostics": diagnostics,
        }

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
        comparison_type = payload.get("comparison_type", "generic")
        members = payload.get("members") or []
        resolved_members: list[dict[str, Any]] = []
        metric_maps: list[dict[str, float]] = []
        warnings: list[str] = []
        for member in members:
            resolved, metrics, member_warnings = self._comparison_member_summary(member, comparison_type)
            resolved_members.append(resolved)
            metric_maps.append(metrics)
            warnings.extend(member_warnings)
        candidate_keys = ("rank_ic", "ic", "sharpe", "annualized_return_net", "turnover", "validation_metric", "test_metric", "calibration_error", "fill_ratio", "cancel_ratio")
        aligned_metrics = [key for key in candidate_keys if sum(1 for metric_map in metric_maps if metric_map.get(key) is not None) >= 2]
        lower_is_better = {"calibration_error", "cancel_ratio"}
        differences = []
        winner_by_metric: dict[str, Any] = {}
        for key in aligned_metrics:
            rows = []
            numeric_values: list[tuple[str, float]] = []
            for member_payload, metrics in zip(resolved_members, metric_maps, strict=False):
                value = metrics.get(key)
                rows.append({"member_id": member_payload["id"], "label": member_payload["label"], "metric": key, "value": value})
                if value is not None:
                    numeric_values.append((member_payload["id"], float(value)))
            if numeric_values:
                sorted_values = sorted(numeric_values, key=lambda item: item[1], reverse=key not in lower_is_better)
                winner_by_metric[key] = {"member_id": sorted_values[0][0], "value": round(sorted_values[0][1], 8)}
                differences.append({"metric": key, "spread": round(max(value for _, value in numeric_values) - min(value for _, value in numeric_values), 8), "rows": rows})
        enriched = {
            **payload,
            "members": resolved_members,
            "metrics": {
                "member_count": len(resolved_members),
                "aligned_metric_count": len(aligned_metrics),
                "member_ids": [item.get("id") for item in resolved_members],
            },
            "resolved_members": resolved_members,
            "aligned_metrics": aligned_metrics,
            "differences": differences,
            "winner_by_metric": winner_by_metric,
            "warnings": warnings,
        }
        return self.collaboration.create_comparison(enriched)

    def get_comparison(self, comparison_id: str) -> dict:
        return self.collaboration.get_comparison(comparison_id)

    def list_comparisons(self, comparison_type: str | None = None) -> list[dict]:
        return self.collaboration.list_comparisons(comparison_type=comparison_type)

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
