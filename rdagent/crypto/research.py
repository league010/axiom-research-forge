from __future__ import annotations

import asyncio
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any
from uuid import uuid4

import fire
import pandas as pd
from pydantic_settings import SettingsConfigDict

from rdagent.components.coder.CoSTEER import CoSTEER
from rdagent.components.coder.CoSTEER.evaluators import CoSTEERMultiEvaluator
from rdagent.components.coder.factor_coder.config import FACTOR_COSTEER_SETTINGS
from rdagent.components.coder.factor_coder.evaluators import FactorEvaluatorForCoder
from rdagent.components.coder.factor_coder.evolving_strategy import FactorMultiProcessEvolvingStrategy
from rdagent.components.coder.factor_coder.factor import FactorTask
from rdagent.components.proposal import FactorHypothesis2Experiment, FactorHypothesisGen
from rdagent.components.runner import CachedRunner
from rdagent.components.workflow.conf import BasePropSetting
from rdagent.components.workflow.rd_loop import RDLoop
from rdagent.core.exception import CoderError, FactorEmptyError
from rdagent.core.experiment import Experiment, FBWorkspace
from rdagent.core.proposal import Hypothesis, HypothesisFeedback, Trace
from rdagent.core.scenario import Scenario, Task
from rdagent.core.utils import cache_with_pickle
from rdagent.crypto.backtest.event_engine import EventExecutionEngine
from rdagent.crypto.config import CRYPTO_SETTINGS
from rdagent.crypto.contracts import BacktestReport, SignalSpec, utc_now_iso
from rdagent.crypto.data.qlib_adapter import CryptoQlibArtifacts, CryptoQlibDataAdapter
from rdagent.crypto.data.storage import LocalCryptoDataStore
from rdagent.crypto.features import default_feature_pool
from rdagent.crypto.utils import cross_sectional_zscore, ensure_panel_index, safe_float
from rdagent.log import rdagent_logger as logger
from rdagent.oai.llm_utils import APIBackend
from rdagent.scenarios.qlib.experiment.workspace import QlibFBWorkspace
from rdagent.utils.agent.tpl import T


RUNTIME_HELPER = """from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent

def _normalize_datetime_index(obj):
    if not isinstance(obj.index, pd.MultiIndex) or "datetime" not in obj.index.names:
        return obj
    arrays = []
    for name in obj.index.names:
        values = obj.index.get_level_values(name)
        if name == "datetime":
            values = pd.to_datetime(values, utc=True).tz_localize(None)
        arrays.append(values)
    obj = obj.copy()
    obj.index = pd.MultiIndex.from_arrays(arrays, names=obj.index.names)
    return obj

def _load_frame(name: str) -> pd.DataFrame:
    path = ROOT / name
    if not path.exists():
        raise FileNotFoundError(path)
    frame = pd.read_parquet(path)
    if {"datetime", "symbol"}.issubset(frame.columns):
        frame = frame.copy()
        frame["datetime"] = pd.to_datetime(frame["datetime"], utc=True).dt.tz_localize(None)
        frame = frame.set_index(["datetime", "symbol"]).sort_index()
    elif isinstance(frame.index, pd.MultiIndex):
        frame = _normalize_datetime_index(frame.sort_index())
        frame.index = frame.index.set_names(["datetime", "symbol"])
    if name == "bars_15m.parquet" and "trades" in frame.columns and "trade_count" not in frame.columns:
        frame = frame.copy()
        frame["trade_count"] = frame["trades"]
    return frame

def _as_panel_series(obj, column: str | None = None) -> pd.Series:
    if isinstance(obj, pd.DataFrame):
        if column is not None:
            if column not in obj.columns:
                raise KeyError(column)
            series = obj[column]
        elif obj.shape[1] == 1:
            series = obj.iloc[:, 0]
        else:
            raise ValueError("A column name is required when passing a multi-column DataFrame.")
    elif isinstance(obj, pd.Series):
        series = obj
    else:
        raise TypeError("Expected a pandas Series or DataFrame.")
    if not isinstance(series.index, pd.MultiIndex):
        raise ValueError("The input must use a MultiIndex with datetime and symbol.")
    series = series.copy()
    series.index = series.index.set_names(["datetime", "symbol"])
    return _normalize_datetime_index(series.sort_index())

def align_to_panel(obj, reference, column: str | None = None) -> pd.Series:
    if isinstance(reference, pd.DataFrame):
        if not isinstance(reference.index, pd.MultiIndex):
            raise ValueError("The reference DataFrame must use a MultiIndex with datetime and symbol.")
        ref = reference.copy()
        ref.index = ref.index.set_names(["datetime", "symbol"])
        ref_index = _normalize_datetime_index(ref.sort_index()).index
    else:
        ref_index = _as_panel_series(reference).index
    return _as_panel_series(obj, column=column).reindex(ref_index).sort_index()

def by_symbol_shift(obj, periods: int = 1, column: str | None = None) -> pd.Series:
    series = _as_panel_series(obj, column)
    return series.groupby(level="symbol").shift(periods).sort_index()

def by_symbol_diff(obj, periods: int = 1, column: str | None = None) -> pd.Series:
    series = _as_panel_series(obj, column)
    return series.groupby(level="symbol").diff(periods).sort_index()

def by_symbol_pct_change(obj, periods: int = 1, column: str | None = None) -> pd.Series:
    series = _as_panel_series(obj, column)
    return series.groupby(level="symbol").pct_change(periods=periods).sort_index()

def _empty_like(series: pd.Series) -> pd.Series:
    return pd.Series(index=series.index, dtype="float64", name=series.name)

def _by_symbol_rolling(obj, window: int, method: str, min_periods: int | None = None, column: str | None = None, **kwargs) -> pd.Series:
    series = _as_panel_series(obj, column)
    min_periods = window if min_periods is None else min_periods
    pieces = []
    for symbol, part in series.groupby(level="symbol", sort=False):
        datetimes = part.index.get_level_values("datetime")
        values = pd.Series(part.to_numpy(), index=datetimes, name=series.name)
        rolling = values.rolling(window=window, min_periods=min_periods)
        result = getattr(rolling, method)(**kwargs)
        index = pd.MultiIndex.from_arrays([datetimes, [symbol] * len(result)], names=["datetime", "symbol"])
        pieces.append(pd.Series(result.to_numpy(), index=index, name=series.name))
    return pd.concat(pieces).sort_index() if pieces else _empty_like(series)

def by_symbol_rolling_mean(obj, window: int, min_periods: int | None = None, column: str | None = None) -> pd.Series:
    return _by_symbol_rolling(obj, window, "mean", min_periods=min_periods, column=column)

def by_symbol_rolling_std(obj, window: int, min_periods: int | None = None, column: str | None = None) -> pd.Series:
    return _by_symbol_rolling(obj, window, "std", min_periods=min_periods, column=column)

def by_symbol_rolling_sum(obj, window: int, min_periods: int | None = None, column: str | None = None) -> pd.Series:
    return _by_symbol_rolling(obj, window, "sum", min_periods=min_periods, column=column)

def by_symbol_rolling_median(obj, window: int, min_periods: int | None = None, column: str | None = None) -> pd.Series:
    return _by_symbol_rolling(obj, window, "median", min_periods=min_periods, column=column)

def by_symbol_rolling_quantile(obj, window: int, q: float, min_periods: int | None = None, column: str | None = None) -> pd.Series:
    return _by_symbol_rolling(obj, window, "quantile", min_periods=min_periods, column=column, quantile=q)

def by_symbol_ewm_mean(
    obj,
    span: int | None = None,
    halflife: float | None = None,
    alpha: float | None = None,
    adjust: bool = False,
    min_periods: int = 1,
    column: str | None = None,
) -> pd.Series:
    series = _as_panel_series(obj, column)
    pieces = []
    for symbol, part in series.groupby(level="symbol", sort=False):
        datetimes = part.index.get_level_values("datetime")
        values = pd.Series(part.to_numpy(), index=datetimes, name=series.name)
        result = values.ewm(span=span, halflife=halflife, alpha=alpha, adjust=adjust, min_periods=min_periods).mean()
        index = pd.MultiIndex.from_arrays([datetimes, [symbol] * len(result)], names=["datetime", "symbol"])
        pieces.append(pd.Series(result.to_numpy(), index=index, name=series.name))
    return pd.concat(pieces).sort_index() if pieces else _empty_like(series)

def cross_sectional_rank(obj, pct: bool = True, ascending: bool = True, column: str | None = None) -> pd.Series:
    series = _as_panel_series(obj, column)
    return series.groupby(level="datetime").rank(pct=pct, ascending=ascending).sort_index()

def cross_sectional_zscore(obj, column: str | None = None) -> pd.Series:
    series = _as_panel_series(obj, column)
    mean = series.groupby(level="datetime").transform("mean")
    std = series.groupby(level="datetime").transform("std").replace(0, pd.NA)
    return ((series - mean) / std).fillna(0.0).sort_index()

def cross_sectional_quantile(obj, q: float, column: str | None = None) -> pd.Series:
    series = _as_panel_series(obj, column)
    return series.groupby(level="datetime").transform(lambda values: values.quantile(q)).sort_index()

def safe_divide(numerator, denominator, fill_value: float = 0.0) -> pd.Series:
    numerator = _as_panel_series(numerator)
    denominator = _as_panel_series(denominator).reindex(numerator.index)
    result = numerator / denominator.where(denominator != 0)
    return result.replace([float("inf"), float("-inf")], pd.NA).fillna(fill_value).sort_index()

def load_bars() -> pd.DataFrame:
    return _load_frame("bars_15m.parquet")

def load_funding() -> pd.DataFrame:
    path = ROOT / "funding_15m.parquet"
    return _load_frame("funding_15m.parquet") if path.exists() else pd.DataFrame()

def load_open_interest() -> pd.DataFrame:
    path = ROOT / "open_interest_15m.parquet"
    return _load_frame("open_interest_15m.parquet") if path.exists() else pd.DataFrame()

def write_factor(obj, column_name: str = "signal") -> None:
    if isinstance(obj, pd.Series):
        frame = obj.to_frame(column_name)
    elif isinstance(obj, pd.DataFrame):
        frame = obj.copy()
    else:
        raise TypeError("write_factor expects a pandas Series or DataFrame.")
    if {"datetime", "symbol"}.issubset(frame.columns):
        frame["datetime"] = pd.to_datetime(frame["datetime"], utc=True).dt.tz_localize(None)
        frame = frame.set_index(["datetime", "symbol"])
    if not isinstance(frame.index, pd.MultiIndex):
        raise ValueError("The output must use a MultiIndex with datetime and symbol.")
    frame.index = frame.index.set_names(["datetime", "symbol"])
    frame = _normalize_datetime_index(frame.sort_index())
    frame.to_parquet(ROOT / "result.parquet")
"""

RUNTIME_CONTRACT = """Allowed runtime interface:
- Import helpers only from crypto_factor_runtime.py.
- Allowed helper functions:
  - load_bars() -> pandas.DataFrame indexed by ['datetime', 'symbol']
    - columns: open, high, low, close, volume, quote_volume, trades, trade_count
  - load_funding() -> pandas.DataFrame indexed by ['datetime', 'symbol']
    - columns: funding_rate
  - load_open_interest() -> pandas.DataFrame indexed by ['datetime', 'symbol']
    - columns: open_interest, oi_value
  - write_factor(obj, column_name=\"signal\") -> None
  - by_symbol_shift(series, periods=1), by_symbol_diff(...), by_symbol_pct_change(...)
  - by_symbol_rolling_mean/std/sum/median(series, window, min_periods=None)
  - by_symbol_rolling_quantile(series, window, q, min_periods=None)
  - by_symbol_ewm_mean(series, span=None, halflife=None, alpha=None, adjust=False, min_periods=1)
  - cross_sectional_rank(series, pct=True, ascending=True)
  - cross_sectional_zscore(series)
  - cross_sectional_quantile(series, q)
  - align_to_panel(series, reference)
  - safe_divide(numerator, denominator, fill_value=0.0)
- Do not call or assume any other dataset helper such as load_data, get_data, get_universe, load_df, or custom storage clients.
- Your final output must be a pandas Series/DataFrame indexed by ['datetime', 'symbol'] and persisted by calling write_factor(...).
- The data frequency is 15m, not daily. Do not resample to daily or drop intraday timestamps.
- Prefer the by_symbol_* and cross_sectional_* helpers for rolling, ewm, pct_change, ranking, quantiles and z-scores.
- Avoid raw groupby().rolling(), groupby().ewm(), reset_index(), droplevel(), and swaplevel() unless there is no helper for the operation.
- Keep generated factor.py UTF-8 compatible and avoid non-ASCII comments or symbols.
"""


class CryptoSignalTask(FactorTask):
    def __init__(
        self,
        factor_name: str,
        factor_description: str,
        factor_formulation: str,
        *,
        variables: dict | None = None,
        family: str = "cross_sectional",
        frequency: str = CRYPTO_SETTINGS.default_frequency,
        required_inputs: list[str] | None = None,
        output_type: str = "score",
        portfolio_mode: str = "market_neutral",
        **kwargs,
    ) -> None:
        kwargs.setdefault("version", 3)
        self.family = family
        self.frequency = frequency
        self.required_inputs = required_inputs or ["bars", "funding", "open_interest"]
        self.output_type = output_type
        self.portfolio_mode = portfolio_mode
        super().__init__(
            factor_name=factor_name,
            factor_description=factor_description,
            factor_formulation=factor_formulation,
            variables=variables or {},
            **kwargs,
        )

    @property
    def signal_spec(self) -> SignalSpec:
        return SignalSpec(
            family=self.family,
            frequency=self.frequency,
            required_inputs=self.required_inputs,
            output_type=self.output_type,
            portfolio_mode=self.portfolio_mode,
        )

    def get_task_information(self):
        return (
            super().get_task_information()
            + f"\nfamily: {self.family}\nfrequency: {self.frequency}\nrequired_inputs: {self.required_inputs}"
            + f"\noutput_type: {self.output_type}\nportfolio_mode: {self.portfolio_mode}"
            + f"\n{RUNTIME_CONTRACT}"
        )

    def get_task_brief_information(self):
        return f"{self.factor_name} | {self.family} | {self.portfolio_mode} | {self.frequency}"

    def get_task_information_and_implementation_result(self):
        payload = super().get_task_information_and_implementation_result()
        payload.update(
            {
                "family": self.family,
                "frequency": self.frequency,
                "required_inputs": str(self.required_inputs),
                "output_type": self.output_type,
                "portfolio_mode": self.portfolio_mode,
            }
        )
        return payload


class CryptoFactorExperiment(Experiment[CryptoSignalTask, FBWorkspace, FBWorkspace]):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.stdout = ""
        self.base_features: dict[str, str] = {}
        self.base_feature_codes: dict[str, str] = {}
        self.feature_frames: dict[str, pd.DataFrame] = {}
        self.backtest_report: dict[str, Any] | None = None
        self.experiment_workspace = QlibFBWorkspace(template_folder_path=Path(__file__).parent / "experiment" / "factor_template")

    @property
    def metric_summary(self) -> str:
        if isinstance(self.result, pd.Series):
            return self.result.to_string()
        if isinstance(self.result, pd.DataFrame):
            return self.result.to_string()
        if self.backtest_report is not None:
            return json.dumps(self.backtest_report.get("metrics", {}), ensure_ascii=False)
        return "No backtest metrics available."


class _CryptoScenarioBase(Scenario):
    scenario_name = "Crypto Factor Mining"
    scenario_focus = "cross-sectional and time-series crypto signal research"

    @property
    def background(self) -> str:
        return (
            "You are researching Binance USDT-M perpetual futures. "
            "The platform defaults to Top100 liquid contracts, 15m bars, market-neutral long/short as the primary ranking view, "
            "and long-only rotation as a parallel report."
        )

    @property
    def rich_style_description(self) -> str:
        return "Use precise quantitative language, mention market microstructure when relevant, and stay statistically testable."

    def get_source_data_desc(self, task: Task | None = None) -> str:
        return (
            "Available datasets include standardized 15m bars with OHLCV, quote_volume and trade count, "
            "funding rates, open interest, and optionally trade/order-book event data for microstructure strategies."
        )

    @property
    def experiment_setting(self) -> str:
        return (
            f"Universe: Binance USDT-M perpetual, Top{CRYPTO_SETTINGS.universe_top_n} by liquidity; "
            f"Frequency: {CRYPTO_SETTINGS.default_frequency}; "
            "Costs: maker/taker fee, slippage, funding, min notional, leverage cap, partial fill modeling."
        )

    def get_scenario_all_desc(
        self,
        task: Task | None = None,
        filtered_tag: str | None = None,
        simple_background: bool | None = None,
    ) -> str:
        interface = (
            "Implement a Python file named factor.py. It may import helper functions from crypto_factor_runtime.py. "
            "Your code must produce a pandas DataFrame or Series indexed by ['datetime', 'symbol'] and persist it with write_factor(...)."
        )
        return (
            f"Scenario: {self.scenario_name}\n"
            f"Focus: {self.scenario_focus}\n"
            f"Background: {self.background}\n"
            f"Source data: {self.get_source_data_desc(task)}\n"
            f"Interface: {interface}\n"
            f"Runtime contract:\n{RUNTIME_CONTRACT}\n"
            f"Experiment settings: {self.experiment_setting}\n"
        )

    def get_runtime_environment(self) -> str:
        return "Python with pandas, numpy and local parquet files copied from the Binance crypto data store."


class CryptoFactorMiningScenario(_CryptoScenarioBase):
    scenario_name = "Crypto Factor Mining"
    scenario_focus = "cross-sectional factor mining with optional time-series and microstructure exploration"


class CryptoStrategyLabScenario(_CryptoScenarioBase):
    scenario_name = "Crypto Strategy Lab"
    scenario_focus = "strategy formulation across cross-sectional, time-series CTA and microstructure signal families"


class CryptoFactorHypothesisGen(FactorHypothesisGen):
    def prepare_context(self, trace: Trace):
        hypothesis_and_feedback = (
            T("crypto.prompts:hypothesis_and_feedback").r(trace=trace)
            if len(trace.hist) > 0
            else "No previous hypothesis and feedback available since this is the first round."
        )
        last_hypothesis_and_feedback = (
            T("crypto.prompts:last_hypothesis_and_feedback").r(experiment=trace.hist[-1][0], feedback=trace.hist[-1][1])
            if len(trace.hist) > 0
            else "No previous hypothesis and feedback available."
        )
        return {
            "hypothesis_and_feedback": hypothesis_and_feedback,
            "last_hypothesis_and_feedback": last_hypothesis_and_feedback,
            "RAG": (
                "Prefer simple, orthogonal factors across momentum, reversal, funding carry, open-interest and liquidity first."
                if len(trace.hist) < 8
                else "Search for orthogonal ensembles, regime-aware signals, and microstructure edges with explicit data requirements."
            ),
            "hypothesis_output_format": T("crypto.prompts:factor_hypothesis_output_format").r(),
            "hypothesis_specification": T("crypto.prompts:factor_hypothesis_specification").r(),
        }, True

    def convert_response(self, response: str) -> Hypothesis:
        response_dict = json.loads(response)
        return Hypothesis(
            hypothesis=response_dict.get("hypothesis", ""),
            reason=response_dict.get("reason", ""),
            concise_reason=response_dict.get("reason", ""),
            concise_observation=response_dict.get("reason", ""),
            concise_justification=response_dict.get("reason", ""),
            concise_knowledge=response_dict.get("reason", ""),
        )


class CryptoFactorHypothesis2Experiment(FactorHypothesis2Experiment):
    def prepare_context(self, hypothesis: Hypothesis, trace: Trace):
        return {
            "target_hypothesis": str(hypothesis),
            "scenario": trace.scen.get_scenario_all_desc(),
            "hypothesis_and_feedback": (
                T("crypto.prompts:hypothesis_and_feedback").r(trace=trace)
                if len(trace.hist) > 0
                else "No previous trace."
            ),
            "experiment_output_format": T("crypto.prompts:factor_experiment_output_format").r(),
            "target_list": [],
            "RAG": "Each task should specify its signal family and required inputs explicitly.",
        }, True

    def convert_response(self, response: str, hypothesis: Hypothesis, trace: Trace) -> CryptoFactorExperiment:
        response_dict = json.loads(response)
        tasks: list[CryptoSignalTask] = []
        for factor_name, payload in response_dict.items():
            signal_spec = payload.get("signal_spec", {})
            tasks.append(
                CryptoSignalTask(
                    factor_name=factor_name,
                    factor_description=payload["description"],
                    factor_formulation=payload["formulation"],
                    variables=payload.get("variables", {}),
                    family=signal_spec.get("family", "cross_sectional"),
                    frequency=signal_spec.get("frequency", CRYPTO_SETTINGS.default_frequency),
                    required_inputs=signal_spec.get("required_inputs", ["bars", "funding", "open_interest"]),
                    output_type=signal_spec.get("output_type", "score"),
                    portfolio_mode=signal_spec.get("portfolio_mode", "market_neutral"),
                )
            )
        based = [CryptoFactorExperiment(sub_tasks=[])] + [
            experiment
            for experiment, feedback in trace.hist
            if feedback and isinstance(experiment, CryptoFactorExperiment) and feedback.decision
        ]
        return CryptoFactorExperiment(tasks, hypothesis=hypothesis, based_experiments=based)


class CryptoFactorWorkspace(FBWorkspace):
    def __init__(self, *args, raise_exception: bool = False, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.raise_exception = raise_exception
        self.file_dict.setdefault("crypto_factor_runtime.py", RUNTIME_HELPER)

    def execute(self, data_type: str = "Debug"):
        self.before_execute()
        source_data_path = (
            CRYPTO_SETTINGS.implementation_source_dir_debug
            if data_type == "Debug"
            else CRYPTO_SETTINGS.implementation_source_dir
        )
        LocalCryptoDataStore().refresh_implementation_source(
            debug=(data_type == "Debug"),
            dataset_id=os.environ.get("CRYPTO_DATASET_ID") or None,
            start=os.environ.get("CRYPTO_DATASET_START") or None,
            end=os.environ.get("CRYPTO_DATASET_END") or None,
        )
        for source_file in source_data_path.iterdir():
            target_file = self.workspace_path / source_file.name
            shutil.copy2(source_file, target_file)

        if "factor.py" not in self.file_dict:
            return "factor.py is missing.", None

        try:
            output = subprocess.check_output(
                f"{FACTOR_COSTEER_SETTINGS.python_bin} factor.py",
                shell=True,
                cwd=self.workspace_path,
                stderr=subprocess.STDOUT,
                timeout=FACTOR_COSTEER_SETTINGS.file_based_execution_timeout,
            )
            execution_feedback = output.decode("utf-8", errors="ignore")
        except subprocess.CalledProcessError as exc:
            execution_feedback = exc.output.decode("utf-8", errors="ignore")
            return execution_feedback[-4000:], None
        except subprocess.TimeoutExpired:
            return "Factor execution timed out.", None

        result_h5 = self.workspace_path / "result.h5"
        result_parquet = self.workspace_path / "result.parquet"
        if result_h5.exists():
            result = pd.read_hdf(result_h5)
        elif result_parquet.exists():
            result = pd.read_parquet(result_parquet)
        else:
            return execution_feedback + "\nExpected result.h5 or result.parquet was not produced.", None
        if isinstance(result, pd.Series):
            result = result.to_frame("signal")
        result = ensure_panel_index(result)
        return execution_feedback[-4000:], result


class CryptoFactorEvolvingStrategy(FactorMultiProcessEvolvingStrategy):
    def assign_code_list_to_evo(self, code_list, evo):
        for index in range(len(evo.sub_tasks)):
            if code_list[index] is None:
                continue
            if evo.sub_workspace_list[index] is None:
                evo.sub_workspace_list[index] = CryptoFactorWorkspace(target_task=evo.sub_tasks[index])
            if isinstance(code_list[index], dict):
                evo.sub_workspace_list[index].inject_files(**code_list[index])
            else:
                evo.sub_workspace_list[index].inject_files(**{"factor.py": code_list[index]})
        return evo


class CryptoFactorCoSTEER(CoSTEER):
    def __init__(self, scen: Scenario, *args, **kwargs) -> None:
        evaluator = CoSTEERMultiEvaluator(FactorEvaluatorForCoder(scen=scen), scen=scen)
        strategy = CryptoFactorEvolvingStrategy(scen=scen, settings=FACTOR_COSTEER_SETTINGS)
        super().__init__(
            *args,
            settings=FACTOR_COSTEER_SETTINGS,
            eva=evaluator,
            es=strategy,
            evolving_version=2,
            scen=scen,
            **kwargs,
        )

    def develop(self, exp: Experiment) -> Experiment:
        try:
            exp = super().develop(exp)
        finally:
            if hasattr(self, "evolve_agent") and self.evolve_agent.evolving_trace:
                exp.prop_dev_feedback = self.evolve_agent.evolving_trace[-1].feedback
        return exp


class CryptoFactorRunner(CachedRunner[CryptoFactorExperiment]):
    def __init__(self, scen: Scenario) -> None:
        super().__init__(scen)
        self.store = LocalCryptoDataStore()
        self.event_engine = EventExecutionEngine()
        self.qlib_adapter = CryptoQlibDataAdapter(self.store)

    def _file_md5(self, path: Path) -> str:
        digest = hashlib.md5()
        with path.open("rb") as file_obj:
            for chunk in iter(lambda: file_obj.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def _write_workspace_manifest(self, exp: CryptoFactorExperiment, extra: dict[str, str] | None = None) -> None:
        manifest = {}
        if extra:
            manifest.update(extra)
        payload = "\n".join(f"{key}: {value}" for key, value in sorted(manifest.items()))
        (exp.experiment_workspace.workspace_path / "crypto_dataset_manifest.yaml").write_text(payload, encoding="utf-8")

    def _build_run_env(self, artifacts: CryptoQlibArtifacts, workspace_path: Path) -> dict[str, str]:
        open_close_cost = str(CRYPTO_SETTINGS.taker_fee_bps / 10000.0)
        runtime_tmp = workspace_path / "runtime_tmp"
        runtime_tmp.mkdir(parents=True, exist_ok=True)
        mlruns_dir = workspace_path / "mlruns"
        mlruns_dir.mkdir(parents=True, exist_ok=True)
        repo_root = Path(__file__).resolve().parents[2]
        return {
            "PYTHONPATH": os.pathsep.join(["./", str(repo_root)]),
            "provider_uri": "./qlib_provider",
            "region": CRYPTO_SETTINGS.qlib_region,
            "market": artifacts.market_name,
            "benchmark": artifacts.benchmark_symbol,
            "qlib_frequency": artifacts.qlib_frequency,
            "train_start": artifacts.train_start,
            "train_end": artifacts.train_end,
            "valid_start": artifacts.valid_start,
            "valid_end": artifacts.valid_end,
            "test_start": artifacts.test_start,
            "test_end": artifacts.test_end,
            "account": str(CRYPTO_SETTINGS.default_initial_capital),
            "open_cost": open_close_cost,
            "close_cost": open_close_cost,
            "min_cost": "0",
            "topk": "10",
            "n_drop": "2",
            "TMP": str(runtime_tmp),
            "TEMP": str(runtime_tmp),
            "TMPDIR": str(runtime_tmp),
            "MLFLOW_TRACKING_URI": mlruns_dir.resolve().as_uri(),
            "GIT_PYTHON_REFRESH": "quiet",
            "PATH": os.environ.get("PATH", ""),
        }

    def _dir_signature(self, path: Path) -> str:
        digest = hashlib.md5()
        for file_path in sorted(item for item in path.rglob("*") if item.is_file()):
            digest.update(str(file_path.relative_to(path)).encode("utf-8"))
            digest.update(self._file_md5(file_path).encode("utf-8"))
        return digest.hexdigest()

    def _collect_signals(self, exp: CryptoFactorExperiment, data_type: str = "Full") -> dict[str, pd.DataFrame]:
        signals: dict[str, pd.DataFrame] = {}
        for task, workspace in zip(exp.sub_tasks, exp.sub_workspace_list):
            if workspace is None:
                continue
            stdout, frame = workspace.execute(data_type=data_type)
            if stdout:
                exp.stdout += f"\n[{task.factor_name}]\n{stdout}\n"
            if frame is None or frame.empty:
                task.factor_implementation = False
                continue
            task.factor_implementation = True
            frame = ensure_panel_index(frame)
            renamed = frame.iloc[:, [0]].rename(columns={frame.columns[0]: task.factor_name}).reset_index()
            signals[task.factor_name] = renamed
        return signals

    def _combine_signals(self, signal_frames: dict[str, pd.DataFrame]) -> pd.DataFrame:
        if not signal_frames:
            raise FactorEmptyError("No valid crypto signals were generated in this round.")
        merged = None
        kept_frames: list[pd.DataFrame] = []
        for name, frame in signal_frames.items():
            panel = ensure_panel_index(frame)
            column = panel.columns[0]
            series = cross_sectional_zscore(panel[column]).rename(name).to_frame()
            series.index = series.index.set_names(["datetime", "instrument"])
            series.columns = pd.MultiIndex.from_product([["feature"], [name]])
            if merged is None:
                merged = series
                kept_frames.append(series)
                continue
            high_corr = False
            for existing in kept_frames:
                aligned = existing.join(series, how="inner").dropna()
                if aligned.empty:
                    continue
                corr = aligned.iloc[:, 0].corr(aligned.iloc[:, 1])
                if corr is not None and corr >= 0.98:
                    high_corr = True
                    break
            if not high_corr:
                merged = merged.join(series, how="outer")
                kept_frames.append(series)
        return merged.fillna(0.0).sort_index()

    def _copy_workspace_input(self, exp: CryptoFactorExperiment, artifacts: CryptoQlibArtifacts) -> None:
        target = exp.experiment_workspace.workspace_path / "base_features_df.parquet"
        shutil.copy2(artifacts.base_dataset_path, target)
        provider_target = exp.experiment_workspace.workspace_path / "qlib_provider"
        if provider_target.exists():
            shutil.rmtree(provider_target)
        shutil.copytree(artifacts.provider_uri, provider_target)
        shutil.copy2(
            Path(__file__).parent / "qlib_records.py",
            exp.experiment_workspace.workspace_path / "crypto_qlib_records.py",
        )
        self._write_workspace_manifest(
            exp,
            {
                "base_features_df_parquet_md5": self._file_md5(target),
                "qlib_provider_md5": self._dir_signature(provider_target),
                "crypto_qlib_records_py_md5": self._file_md5(exp.experiment_workspace.workspace_path / "crypto_qlib_records.py"),
            },
        )

    def _report_from_qlib(
        self,
        metrics: pd.Series,
        signal_spec: SignalSpec,
        workspace_path: Path,
    ) -> BacktestReport:
        ret_path = workspace_path / "ret.pkl"
        if not ret_path.exists():
            raise FactorEmptyError(f"Qlib execution completed but no return artifact was written at {ret_path}.")
        ret_df = pd.read_pickle(ret_path)
        artifact_path = CRYPTO_SETTINGS.backtest_dir / f"{uuid4().hex}.parquet"
        ret_df.reset_index().to_parquet(artifact_path, index=False)

        qlib_freq = CRYPTO_SETTINGS.qlib_frequency
        normalized_metrics = {
            "rank_ic": safe_float(metrics.get("Rank IC"), 0.0),
            "icir": safe_float(metrics.get("Rank ICIR"), 0.0),
            "annualized_return_net": safe_float(
                metrics.get(f"{qlib_freq}.excess_return_with_cost.annualized_return"),
                0.0,
            ),
            "sharpe": safe_float(metrics.get(f"{qlib_freq}.excess_return_with_cost.information_ratio"), 0.0),
            "max_drawdown": safe_float(metrics.get(f"{qlib_freq}.excess_return_with_cost.max_drawdown"), 0.0),
            "turnover": safe_float(ret_df["turnover"].mean() if "turnover" in ret_df else 0.0, 0.0),
            "hit_rate": safe_float(
                ((ret_df["return"] - ret_df.get("bench", 0.0) - ret_df.get("cost", 0.0)) > 0).mean()
                if "return" in ret_df
                else 0.0,
                0.0,
            ),
            "funding_pnl": 0.0,
            "fee_pnl": -safe_float(ret_df["cost"].sum() if "cost" in ret_df else 0.0, 0.0),
            "slippage_pnl": 0.0,
            "capacity_proxy": 0.0,
            "gross_exposure": 0.0,
            "net_exposure": 0.0,
        }
        return BacktestReport(
            backtest_id=artifact_path.stem,
            strategy_id=None,
            frequency=signal_spec.frequency,
            signal_spec=signal_spec,
            metrics=normalized_metrics,
            artifact_path=str(artifact_path),
            windows=[],
            created_at=utc_now_iso(),
        )

    @cache_with_pickle(CachedRunner.get_cache_key, CachedRunner.assign_cached_result)
    def develop(self, exp: CryptoFactorExperiment) -> CryptoFactorExperiment:
        artifacts = self.qlib_adapter.ensure_ready()
        self._copy_workspace_input(exp, artifacts)

        if exp.based_experiments and exp.based_experiments[-1].result is None:
            exp.based_experiments[-1] = self.develop(exp.based_experiments[-1])

        run_env = self._build_run_env(artifacts, exp.experiment_workspace.workspace_path)
        if exp.sub_tasks and exp.sub_tasks[0].signal_spec.family == "microstructure":
            raise FactorEmptyError(
                "Microstructure signals must be registered through the event engine with trades/order-book data."
            )
        if not exp.sub_tasks:
            signal_spec = SignalSpec(
                family="cross_sectional",
                frequency=CRYPTO_SETTINGS.default_frequency,
                required_inputs=["bars", "funding", "open_interest"],
                output_type="score",
                portfolio_mode="long_only",
            )
            result, stdout = exp.experiment_workspace.execute(
                qlib_config_name="conf_baseline.yaml",
                run_env=run_env,
            )
        else:
            exp.feature_frames = self._collect_signals(exp, data_type="Full")
            combined_factors = self._combine_signals(exp.feature_frames)
            combined_path = exp.experiment_workspace.workspace_path / "combined_factors_df.parquet"
            combined_factors.to_parquet(combined_path)
            self._write_workspace_manifest(
                exp,
                {
                    "base_features_df_parquet_md5": self._file_md5(exp.experiment_workspace.workspace_path / "base_features_df.parquet"),
                    "combined_factors_df_parquet_md5": self._file_md5(combined_path),
                    "qlib_provider_md5": self._dir_signature(exp.experiment_workspace.workspace_path / "qlib_provider"),
                    "crypto_qlib_records_py_md5": self._file_md5(exp.experiment_workspace.workspace_path / "crypto_qlib_records.py"),
                },
            )
            signal_spec = exp.sub_tasks[0].signal_spec
            result, stdout = exp.experiment_workspace.execute(
                qlib_config_name="conf_combined_factors.yaml",
                run_env=run_env,
            )

        if result is None:
            raise FactorEmptyError(f"Qlib crypto backtest failed: {stdout}")

        exp.stdout += stdout or ""
        report = self._report_from_qlib(
            metrics=result if isinstance(result, pd.Series) else pd.Series(result),
            signal_spec=signal_spec,
            workspace_path=exp.experiment_workspace.workspace_path,
        )
        exp.backtest_report = report.to_dict()
        exp.result = pd.Series(report.metrics)
        return exp


class CryptoFeedbackGenerator:
    def __init__(self, scen: Scenario) -> None:
        self.scen = scen

    def generate_feedback(self, exp: CryptoFactorExperiment, trace: Trace) -> HypothesisFeedback:
        metrics = exp.result if isinstance(exp.result, pd.Series) else pd.Series(dtype=float)
        current_return = float(metrics.get("annualized_return_net", 0.0))
        current_sharpe = float(metrics.get("sharpe", 0.0))
        current_ic = float(metrics.get("rank_ic", 0.0))

        prev_return = 0.0
        if exp.based_experiments:
            previous_result = exp.based_experiments[-1].result
            if isinstance(previous_result, pd.Series):
                prev_return = float(previous_result.get("annualized_return_net", 0.0))

        decision = current_return >= prev_return and current_sharpe >= -0.25
        if current_ic < 0.01:
            new_hypothesis = "Try a different family or increase orthogonality by mixing funding/open-interest and liquidity information."
        elif current_sharpe < 0.3:
            new_hypothesis = "Keep the family but reduce turnover and crowding by smoothing the signal and tightening liquidity filters."
        else:
            new_hypothesis = "Promote this direction and test a more orthogonal variant with a different holding horizon or conditioning variable."

        observations = (
            f"rank_ic={current_ic:.4f}, annualized_return_net={current_return:.4f}, sharpe={current_sharpe:.4f}, "
            f"max_drawdown={float(metrics.get('max_drawdown', 0.0)):.4f}, turnover={float(metrics.get('turnover', 0.0)):.4f}"
        )
        evaluation = (
            "The new signal improved over the current baseline and is acceptable for promotion."
            if decision
            else "The new signal did not clear the promotion threshold once returns, sharpe and implementation quality are considered together."
        )
        return HypothesisFeedback(
            observations=observations,
            hypothesis_evaluation=evaluation,
            new_hypothesis=new_hypothesis,
            reason="Feedback is generated from the realized backtest metrics and promotion rule.",
            decision=decision,
            acceptable=decision,
        )


class CryptoBaseRDLoop(RDLoop):
    skip_loop_error = (FactorEmptyError, CoderError, ValueError)
    skip_loop_error_stepname = "feedback"

    def __init__(self, mode: str = "factor") -> None:
        scen = CryptoFactorMiningScenario() if mode == "factor" else CryptoStrategyLabScenario()
        self.hypothesis_gen = CryptoFactorHypothesisGen(scen)
        self.hypothesis2experiment = CryptoFactorHypothesis2Experiment()
        self.coder = CryptoFactorCoSTEER(
            scen,
            with_knowledge=CRYPTO_SETTINGS.research_with_knowledge,
            knowledge_self_gen=CRYPTO_SETTINGS.research_with_knowledge,
        )
        self.runner = CryptoFactorRunner(scen)
        self.summarizer = CryptoFeedbackGenerator(scen)
        self.plan = {"features": default_feature_pool(), "feature_codes": {}}
        self.trace = Trace(scen=scen)
        super(RDLoop, self).__init__()

    def _init_base_features(self, base_features_path: str | None):
        if base_features_path is None:
            return
        base_dir = Path(base_features_path)
        feature_file = base_dir / "base_factors.json"
        if not feature_file.exists():
            return
        payload = json.loads(feature_file.read_text(encoding="utf-8"))
        if isinstance(payload, dict):
            self.plan["features"] = {str(k): str(v) for k, v in payload.items()}

    def _interact_init_params(self) -> None:
        if not (hasattr(self, "user_request_q") and hasattr(self, "user_response_q")):
            return
        try:
            self.user_request_q.put({"user_instruction": None})
            res_dict = self.user_response_q.get()
            self.plan.update(res_dict)
            self.user_request_q.put({"features": self.plan["features"], "feature_validation_msg": ""})
            revised = self.user_response_q.get()
            if isinstance(revised, dict):
                self.plan["features"] = {str(k): str(v) for k, v in revised.items()}
        except (EOFError, OSError):
            return

    def running(self, prev_out: dict[str, Any]):
        exp = self.runner.develop(prev_out["coding"])
        if exp is None:
            raise FactorEmptyError("Crypto signal backtest failed.")
        logger.log_object(exp, tag="runner result")
        return exp


class CryptoFactorRDLoop(CryptoBaseRDLoop):
    def __init__(self) -> None:
        super().__init__(mode="factor")


class CryptoQuantRDLoop(CryptoBaseRDLoop):
    def __init__(self) -> None:
        super().__init__(mode="quant")


def factor_main(
    path: str | None = None,
    step_n: int | None = None,
    loop_n: int | None = None,
    all_duration: str | None = None,
    checkout: bool = True,
    base_features_path: str | None = None,
    **kwargs,
):
    loop = CryptoFactorRDLoop() if path is None else CryptoFactorRDLoop.load(path, checkout=checkout)
    loop._init_base_features(base_features_path)
    if "user_interaction_queues" in kwargs and kwargs["user_interaction_queues"] is not None:
        loop._set_interactor(*kwargs["user_interaction_queues"])
        loop._interact_init_params()
    asyncio.run(loop.run(step_n=step_n, loop_n=loop_n, all_duration=all_duration))


def quant_main(
    path: str | None = None,
    step_n: int | None = None,
    loop_n: int | None = None,
    all_duration: str | None = None,
    checkout: bool = True,
    base_features_path: str | None = None,
    **kwargs,
):
    loop = CryptoQuantRDLoop() if path is None else CryptoQuantRDLoop.load(path, checkout=checkout)
    loop._init_base_features(base_features_path)
    if "user_interaction_queues" in kwargs and kwargs["user_interaction_queues"] is not None:
        loop._set_interactor(*kwargs["user_interaction_queues"])
        loop._interact_init_params()
    asyncio.run(loop.run(step_n=step_n, loop_n=loop_n, all_duration=all_duration))


if __name__ == "__main__":
    fire.Fire({"factor": factor_main, "quant": quant_main})
