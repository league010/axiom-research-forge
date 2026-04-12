from __future__ import annotations

import logging
from pprint import pprint

import pandas as pd

from rdagent.crypto.utils import annualization_factor

try:
    from qlib.workflow.record_temp import PortAnaRecord
except Exception as exc:  # pragma: no cover - exercised in import smoke test
    PortAnaRecord = object
    _QLIB_IMPORT_ERROR: Exception | None = exc
else:
    _QLIB_IMPORT_ERROR = None

logger = logging.getLogger("crypto_qlib_record")


def _normalize_frequency(freq: str) -> str:
    freq = str(freq).lower()
    mapping = {
        "1min": "1m",
        "5min": "5m",
        "15min": "15m",
        "30min": "30m",
        "60min": "1h",
        "240min": "4h",
        "day": "1d",
        "1day": "1d",
    }
    return mapping.get(freq, freq)


def crypto_risk_analysis(r: pd.Series, freq: str) -> pd.DataFrame:
    periods = annualization_factor(_normalize_frequency(freq))
    clean = r.dropna()
    if clean.empty:
        return pd.Series(
            {
                "mean": 0.0,
                "std": 0.0,
                "annualized_return": 0.0,
                "information_ratio": 0.0,
                "max_drawdown": 0.0,
            }
        ).to_frame("risk")

    mean = clean.mean()
    std = clean.std(ddof=1)
    curve = clean.cumsum()
    max_drawdown = (curve - curve.cummax()).min()
    information_ratio = 0.0 if std == 0 or pd.isna(std) else float(mean / std * periods**0.5)
    annualized_return = float(mean * periods)
    return pd.Series(
        {
            "mean": float(mean),
            "std": float(std) if not pd.isna(std) else 0.0,
            "annualized_return": annualized_return,
            "information_ratio": information_ratio,
            "max_drawdown": float(max_drawdown) if not pd.isna(max_drawdown) else 0.0,
        }
    ).to_frame("risk")


class CryptoPortAnaRecord(PortAnaRecord):
    def _generate(self, **kwargs):
        if _QLIB_IMPORT_ERROR is not None:
            raise RuntimeError("Qlib is unavailable in the current interpreter.") from _QLIB_IMPORT_ERROR

        from qlib.backtest import backtest as normal_backtest
        from qlib.contrib.evaluate import indicator_analysis
        from qlib.log import get_module_logger
        from qlib.utils import fill_placeholder, flatten_dict

        qlib_logger = get_module_logger("crypto_qlib_record")
        pred = self.load("pred.pkl")

        placeholder_value = {"<PRED>": pred}
        for attr_name in ("executor_config", "strategy_config"):
            setattr(self, attr_name, fill_placeholder(getattr(self, attr_name), placeholder_value))

        dt_values = pd.to_datetime(pred.index.get_level_values("datetime"))
        if self.backtest_config["start_time"] is None:
            self.backtest_config["start_time"] = dt_values.min()
        if self.backtest_config["end_time"] is None:
            self.backtest_config["end_time"] = dt_values.max()

        artifact_objects: dict[str, object] = {}
        backtest_kwargs = dict(self.backtest_config)
        try:
            portfolio_metric_dict, indicator_dict = normal_backtest(
                executor=self.executor_config,
                strategy=self.strategy_config,
                **backtest_kwargs,
            )
        except ValueError as exc:
            if "benchmark" not in str(exc).lower():
                raise
            qlib_logger.warning(
                "Benchmark %s could not be resolved in Qlib backtest, falling back to a zero benchmark series. Error: %s",
                backtest_kwargs.get("benchmark"),
                exc,
            )
            backtest_kwargs["benchmark"] = pd.Series(
                0.0,
                index=pd.Index(sorted(dt_values.unique()), name="datetime"),
                dtype="float64",
            )
            portfolio_metric_dict, indicator_dict = normal_backtest(
                executor=self.executor_config,
                strategy=self.strategy_config,
                **backtest_kwargs,
            )

        for freq_name, (report_normal, positions_normal) in portfolio_metric_dict.items():
            artifact_objects[f"report_normal_{freq_name}.pkl"] = report_normal
            artifact_objects[f"positions_normal_{freq_name}.pkl"] = positions_normal

        for freq_name, indicators_normal in indicator_dict.items():
            artifact_objects[f"indicators_normal_{freq_name}.pkl"] = indicators_normal[0]
            artifact_objects[f"indicators_normal_{freq_name}_obj.pkl"] = indicators_normal[1]

        for analysis_freq in self.risk_analysis_freq:
            if analysis_freq not in portfolio_metric_dict:
                continue
            report_normal, _ = portfolio_metric_dict.get(analysis_freq)
            analysis = {
                "excess_return_without_cost": crypto_risk_analysis(
                    report_normal["return"] - report_normal["bench"],
                    freq=analysis_freq,
                ),
                "excess_return_with_cost": crypto_risk_analysis(
                    report_normal["return"] - report_normal["bench"] - report_normal["cost"],
                    freq=analysis_freq,
                ),
            }
            analysis_df = pd.concat(analysis)
            analysis_dict = flatten_dict(analysis_df["risk"].unstack().T.to_dict())
            self.recorder.log_metrics(**{f"{analysis_freq}.{k}": v for k, v in analysis_dict.items()})
            artifact_objects[f"port_analysis_{analysis_freq}.pkl"] = analysis_df
            qlib_logger.info(
                "Portfolio analysis record '%s' has been saved as the artifact of the Experiment %s",
                f"port_analysis_{analysis_freq}.pkl",
                self.recorder.experiment_id,
            )
            pprint(f"The following are crypto analysis results of benchmark return({analysis_freq}).")
            pprint(crypto_risk_analysis(report_normal["bench"], freq=analysis_freq))
            pprint(f"The following are crypto analysis results of the excess return without cost({analysis_freq}).")
            pprint(analysis["excess_return_without_cost"])
            pprint(f"The following are crypto analysis results of the excess return with cost({analysis_freq}).")
            pprint(analysis["excess_return_with_cost"])

        for analysis_freq in self.indicator_analysis_freq:
            if analysis_freq not in indicator_dict:
                continue
            indicators_normal = indicator_dict.get(analysis_freq)[0]
            analysis_df = (
                indicator_analysis(indicators_normal)
                if self.indicator_analysis_method is None
                else indicator_analysis(indicators_normal, method=self.indicator_analysis_method)
            )
            self.recorder.log_metrics(**{f"{analysis_freq}.{k}": v for k, v in analysis_df["value"].to_dict().items()})
            artifact_objects[f"indicator_analysis_{analysis_freq}.pkl"] = analysis_df
            pprint(f"The following are crypto analysis results of indicators({analysis_freq}).")
            pprint(analysis_df)
        return artifact_objects
