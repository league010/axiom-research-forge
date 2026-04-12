from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict, is_dataclass
import math
from typing import Any

import numpy as np
import pandas as pd

from rdagent.crypto.contracts import utc_now_iso


_REGIME_LABELS = ("low", "mid", "high")


def _first_existing(columns: Sequence[str], candidates: Sequence[str]) -> str | None:
    for candidate in candidates:
        if candidate in columns:
            return candidate
    return None


def _clean_timestamp(value: Any) -> str | None:
    if value is None or value is pd.NaT:
        return None
    if isinstance(value, pd.Timestamp):
        timestamp = value.tz_convert(None) if value.tzinfo is not None else value
        return timestamp.isoformat()
    if isinstance(value, np.datetime64):
        return pd.Timestamp(value).isoformat()
    return str(value)


def _python_scalar(value: Any) -> Any:
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, pd.Timestamp):
        return _clean_timestamp(value)
    if isinstance(value, pd.Timedelta):
        return float(value.total_seconds())
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    if isinstance(value, (np.integer, int)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        return float(value)
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    return value


def _jsonable(value: Any) -> Any:
    if value is None:
        return None
    if is_dataclass(value):
        return _jsonable(asdict(value))
    if isinstance(value, Mapping):
        return {str(key): _jsonable(item) for key, item in sorted(value.items(), key=lambda kv: str(kv[0]))}
    if isinstance(value, pd.DataFrame):
        frame = value.copy()
        if isinstance(frame.index, pd.MultiIndex) or frame.index.name is not None or not isinstance(frame.index, pd.RangeIndex):
            frame = frame.reset_index()
        return [_jsonable(row) for row in frame.to_dict(orient="records")]
    if isinstance(value, pd.Series):
        return {
            "name": str(value.name) if value.name is not None else None,
            "index": [_jsonable(item) for item in value.index.tolist()],
            "values": [_jsonable(item) for item in value.tolist()],
        }
    if isinstance(value, pd.Index):
        return [_jsonable(item) for item in value.tolist()]
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, set):
        return [_jsonable(item) for item in sorted(value, key=str)]
    return _python_scalar(value)


def _normalize_index(frame: pd.DataFrame) -> pd.DataFrame:
    result = frame.copy()
    if {"datetime", "symbol"}.issubset(result.columns):
        result["datetime"] = pd.to_datetime(result["datetime"], utc=True).dt.tz_localize(None)
        result["symbol"] = result["symbol"].astype(str)
        result = result.set_index(["datetime", "symbol"])
    if isinstance(result.index, pd.MultiIndex):
        if list(result.index.names) != ["datetime", "symbol"]:
            result.index = result.index.set_names(["datetime", "symbol"])
        dt_values = pd.to_datetime(result.index.get_level_values("datetime"), utc=True).tz_localize(None)
        symbol_values = result.index.get_level_values("symbol").astype(str)
        result = result.copy()
        result.index = pd.MultiIndex.from_arrays([dt_values, symbol_values], names=["datetime", "symbol"])
    elif isinstance(result.index, pd.DatetimeIndex):
        result = result.copy()
        result.index = pd.to_datetime(result.index, utc=True).tz_localize(None)
        result.index.name = "datetime"
    return result.sort_index()


def _frame_from_input(data: Any, value_name: str | None = None) -> pd.DataFrame:
    if isinstance(data, pd.DataFrame):
        frame = data.copy()
    elif isinstance(data, pd.Series):
        frame = data.to_frame(name=value_name or data.name or "value")
    elif isinstance(data, Mapping):
        frame = pd.DataFrame(data)
    else:
        raise TypeError(f"Unsupported tabular input type: {type(data)!r}")
    return _normalize_index(frame)


def _bucket_series(series: pd.Series, buckets: int, labels: Sequence[str] | None = None) -> pd.Series:
    clean = series.dropna()
    if clean.empty:
        return pd.Series(index=series.index, dtype="object")
    bucket_count = min(max(int(buckets), 1), int(clean.nunique()))
    if bucket_count <= 1:
        fallback = labels[0] if labels else "mid"
        return pd.Series(fallback, index=series.index, dtype="object")
    rank = series.rank(method="first")
    bucket_ids = pd.qcut(rank, q=bucket_count, labels=False, duplicates="drop")
    bucket_names = list(labels or _REGIME_LABELS)[:bucket_count]
    mapped = bucket_ids.map(lambda bucket: bucket_names[int(bucket)] if pd.notna(bucket) else None)
    return mapped.astype("object")


def _safe_stat(value: Any) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return 0.0
    if math.isnan(result) or math.isinf(result):
        return 0.0
    return result


def _series_summary(series: pd.Series) -> dict[str, Any]:
    clean = series.dropna().astype(float)
    if clean.empty:
        return {
            "count": 0,
            "mean": 0.0,
            "std": 0.0,
            "min": 0.0,
            "p05": 0.0,
            "p50": 0.0,
            "p95": 0.0,
            "max": 0.0,
        }
    quantiles = clean.quantile([0.05, 0.5, 0.95])
    return {
        "count": int(clean.size),
        "mean": _safe_stat(clean.mean()),
        "std": _safe_stat(clean.std(ddof=0)),
        "min": _safe_stat(clean.min()),
        "p05": _safe_stat(quantiles.loc[0.05]),
        "p50": _safe_stat(quantiles.loc[0.5]),
        "p95": _safe_stat(quantiles.loc[0.95]),
        "max": _safe_stat(clean.max()),
    }


def _rolling_mean_records(series: pd.Series, window: int) -> list[dict[str, Any]]:
    ordered = series.sort_index()
    rolling = ordered.rolling(window=window, min_periods=min(2, max(1, window))).mean()
    records: list[dict[str, Any]] = []
    for index_value, value in rolling.items():
        records.append({"datetime": _clean_timestamp(index_value), "rolling_value": _safe_stat(value)})
    return records


def _correlation_heatmap(frame: pd.DataFrame, columns: Sequence[str]) -> dict[str, Any]:
    matrix = frame.loc[:, list(columns)].corr(method="pearson").fillna(0.0)
    return {
        "columns": list(columns),
        "matrix": [[_safe_stat(value) for value in row] for row in matrix.to_numpy().tolist()],
    }


def _ic_by_timestamp(factor: pd.Series, target: pd.Series, method: str = "pearson") -> pd.Series:
    joined = pd.concat([factor.rename("factor"), target.rename("target")], axis=1).dropna()
    if joined.empty:
        return pd.Series(dtype="float64")

    def _corr(group: pd.DataFrame) -> float:
        if group["factor"].nunique(dropna=True) <= 1 or group["target"].nunique(dropna=True) <= 1:
            return float("nan")
        return float(group["factor"].corr(group["target"], method=method))

    return joined.groupby(level="datetime", sort=True).apply(_corr).dropna().sort_index()


def _quantile_return_summary(factor: pd.Series, target: pd.Series, quantiles: int) -> dict[str, Any]:
    joined = pd.concat([factor.rename("factor"), target.rename("target")], axis=1).dropna()
    if joined.empty:
        return {"by_quantile": [], "spread": 0.0, "long_short": 0.0}

    quantile_rows: list[pd.DataFrame] = []
    for dt_value, group in joined.groupby(level="datetime", sort=True):
        bucket = _bucket_series(group["factor"], quantiles, labels=[str(idx + 1) for idx in range(quantiles)])
        enriched = group.copy()
        enriched["quantile"] = bucket.values
        enriched["datetime"] = dt_value
        quantile_rows.append(enriched.reset_index(drop=True))

    stacked = pd.concat(quantile_rows, ignore_index=True) if quantile_rows else pd.DataFrame()
    summary_rows: list[dict[str, Any]] = []
    if not stacked.empty:
        for quantile_name, group in stacked.groupby("quantile", sort=True):
            summary_rows.append(
                {
                    "quantile": str(quantile_name),
                    "mean_return": _safe_stat(group["target"].mean()),
                    "mean_factor": _safe_stat(group["factor"].mean()),
                    "count": int(group.shape[0]),
                }
            )
        summary_rows.sort(key=lambda row: row["quantile"])
    low = summary_rows[0]["mean_return"] if summary_rows else 0.0
    high = summary_rows[-1]["mean_return"] if summary_rows else 0.0
    spread = _safe_stat(high - low)
    return {
        "by_quantile": summary_rows,
        "spread": spread,
        "long_short": spread,
    }


def _membership_turnover(factor: pd.Series, quantiles: int) -> dict[str, Any]:
    joined = factor.dropna()
    if joined.empty or not isinstance(joined.index, pd.MultiIndex):
        return {"per_timestamp": [], "mean": 0.0, "median": 0.0}

    snapshots: list[tuple[pd.Timestamp, set[str]]] = []
    for dt_value, group in joined.groupby(level="datetime", sort=True):
        quantile = _bucket_series(group, quantiles, labels=[str(idx + 1) for idx in range(quantiles)])
        extremes = set(group.index.get_level_values("symbol")[quantile.isin({"1", str(quantiles)})])
        snapshots.append((pd.Timestamp(dt_value), extremes))
    records: list[dict[str, Any]] = []
    turnover_values: list[float] = []
    for index in range(1, len(snapshots)):
        previous = snapshots[index - 1][1]
        current = snapshots[index][1]
        union = previous | current
        turnover = 0.0 if not union else 1.0 - len(previous & current) / len(union)
        turnover_values.append(turnover)
        records.append(
            {
                "datetime": _clean_timestamp(snapshots[index][0]),
                "turnover": _safe_stat(turnover),
                "retained": int(len(previous & current)),
                "previous_count": int(len(previous)),
                "current_count": int(len(current)),
            }
        )
    return {
        "per_timestamp": records,
        "mean": _safe_stat(np.mean(turnover_values)) if turnover_values else 0.0,
        "median": _safe_stat(np.median(turnover_values)) if turnover_values else 0.0,
    }


def _holding_period_proxy(factor: pd.Series, quantiles: int) -> float:
    joined = factor.dropna()
    if joined.empty or not isinstance(joined.index, pd.MultiIndex):
        return 0.0

    timestamps = list(joined.index.get_level_values("datetime").unique())
    symbol_runs: dict[str, list[int]] = {}
    current_streak: dict[str, int] = {}
    active_state: dict[str, bool] = {}
    for dt_value in timestamps:
        group = joined.xs(dt_value, level="datetime")
        quantile = _bucket_series(group, quantiles, labels=[str(idx + 1) for idx in range(quantiles)])
        extreme_symbols = set(group.index[quantile.isin({"1", str(quantiles)})].astype(str))
        current_symbols = set(group.index.astype(str))
        for symbol in current_symbols:
            is_active = symbol in extreme_symbols
            was_active = active_state.get(symbol, False)
            if is_active and was_active:
                current_streak[symbol] = current_streak.get(symbol, 1) + 1
            elif is_active:
                current_streak[symbol] = 1
            elif was_active:
                symbol_runs.setdefault(symbol, []).append(current_streak.get(symbol, 1))
                current_streak[symbol] = 0
            active_state[symbol] = is_active
        for symbol, was_active in list(active_state.items()):
            if symbol not in current_symbols and was_active:
                symbol_runs.setdefault(symbol, []).append(current_streak.get(symbol, 1))
                active_state[symbol] = False
                current_streak[symbol] = 0
    for symbol, was_active in active_state.items():
        if was_active:
            symbol_runs.setdefault(symbol, []).append(current_streak.get(symbol, 1))
    runs = [run for runs_for_symbol in symbol_runs.values() for run in runs_for_symbol if run > 0]
    return _safe_stat(np.mean(runs)) if runs else 0.0


def _stability_summary(ic_series: pd.Series, rank_ic_series: pd.Series) -> dict[str, Any]:
    if ic_series.empty:
        return {
            "ic_block_means": [],
            "rank_ic_block_means": [],
            "score": 0.0,
            "sign_consistency": 0.0,
            "drift": 0.0,
        }
    block_count = min(5, max(2, len(ic_series)))
    ic_blocks = [chunk for chunk in np.array_split(ic_series.sort_index().to_numpy(), block_count) if len(chunk) > 0]
    rank_blocks = [
        chunk
        for chunk in np.array_split(rank_ic_series.sort_index().to_numpy(), min(block_count, max(1, len(rank_ic_series))))
        if len(chunk) > 0
    ]
    ic_block_means = [float(np.nanmean(chunk)) for chunk in ic_blocks]
    rank_block_means = [float(np.nanmean(chunk)) for chunk in rank_blocks]
    overall_mean = float(np.nanmean(ic_series.to_numpy()))
    sign_target = 1.0 if overall_mean >= 0 else -1.0
    sign_consistency = float(
        np.mean([1.0 if (value >= 0 and sign_target >= 0) or (value < 0 and sign_target < 0) else 0.0 for value in ic_block_means])
    )
    drift = float(abs(ic_block_means[-1] - ic_block_means[0])) if len(ic_block_means) > 1 else 0.0
    dispersion = float(np.nanstd(ic_block_means)) if ic_block_means else 0.0
    score = float(sign_consistency / (1.0 + dispersion + drift))
    return {
        "ic_block_means": [_safe_stat(value) for value in ic_block_means],
        "rank_ic_block_means": [_safe_stat(value) for value in rank_block_means],
        "score": score,
        "sign_consistency": sign_consistency,
        "drift": drift,
    }


def factor_diagnostics(
    frame: pd.DataFrame | pd.Series | Mapping[str, Any],
    *,
    factor_columns: Sequence[str] | None = None,
    target_column: str | None = None,
    quantiles: int = 5,
    rolling_window: int = 3,
) -> dict[str, Any]:
    panel = _frame_from_input(frame, value_name="factor")
    if target_column is None:
        target_column = _first_existing(panel.columns, ("forward_return", "target", "return", "label", "y"))
    if target_column is None:
        raise ValueError("A target column is required for factor diagnostics.")

    if factor_columns is None:
        factor_columns = [
            column
            for column in panel.columns
            if column != target_column and pd.api.types.is_numeric_dtype(panel[column])
        ]
    if not factor_columns:
        raise ValueError("No factor columns were found.")

    target = panel[target_column].astype(float)
    factor_reports: list[dict[str, Any]] = []
    factor_matrix_columns: list[pd.Series] = []
    for factor_column in factor_columns:
        factor = panel[factor_column].astype(float)
        ic_series = _ic_by_timestamp(factor, target, method="pearson")
        rank_ic_series = _ic_by_timestamp(factor, target, method="spearman")
        factor_matrix_columns.append(factor.rename(factor_column))
        factor_reports.append(
            {
                "factor": factor_column,
                "coverage": {
                    "row_count": int(pd.concat([factor, target], axis=1).dropna().shape[0]),
                    "timestamp_count": int(ic_series.index.nunique()) if not ic_series.empty else 0,
                },
                "ic": {
                    "summary": _series_summary(ic_series),
                    "series": [{"datetime": _clean_timestamp(index), "ic": _safe_stat(value)} for index, value in ic_series.items()],
                    "rolling": _rolling_mean_records(ic_series, rolling_window),
                },
                "rank_ic": {
                    "summary": _series_summary(rank_ic_series),
                    "series": [
                        {"datetime": _clean_timestamp(index), "rank_ic": _safe_stat(value)}
                        for index, value in rank_ic_series.items()
                    ],
                },
                "quantile_returns": _quantile_return_summary(factor, target, quantiles),
                "turnover": _membership_turnover(factor, quantiles),
                "holding_period_proxy": _holding_period_proxy(factor, quantiles),
                "stability": _stability_summary(ic_series, rank_ic_series),
            }
        )

    factor_matrix = pd.concat(factor_matrix_columns, axis=1)
    heatmap = _correlation_heatmap(factor_matrix, factor_matrix.columns.tolist())
    ic_means = [report["ic"]["summary"]["mean"] for report in factor_reports]
    rank_ic_means = [report["rank_ic"]["summary"]["mean"] for report in factor_reports]
    return {
        "factor_columns": list(factor_columns),
        "target_column": target_column,
        "summary": {
            "factor_count": len(factor_columns),
            "mean_ic": _safe_stat(np.mean(ic_means)) if ic_means else 0.0,
            "mean_rank_ic": _safe_stat(np.mean(rank_ic_means)) if rank_ic_means else 0.0,
        },
        "factor_reports": factor_reports,
        "factor_correlation_heatmap": heatmap,
    }


def _histogram_summary(series: pd.Series, bins: int = 10) -> dict[str, Any]:
    clean = series.dropna().astype(float)
    if clean.empty:
        return {"bins": [], "counts": []}
    if clean.nunique() <= 1:
        value = float(clean.iloc[0])
        return {"bins": [value, value], "counts": [int(clean.size)]}
    edges = np.histogram_bin_edges(clean.to_numpy(), bins=bins)
    counts, edges = np.histogram(clean.to_numpy(), bins=edges)
    return {
        "bins": [float(edge) for edge in edges.tolist()],
        "counts": [int(count) for count in counts.tolist()],
    }


def _feature_importance_payload(feature_importance: Any) -> dict[str, Any]:
    if feature_importance is None:
        return {"rows": [], "summary": {"feature_count": 0, "total_importance": 0.0, "absolute_total_importance": 0.0}}
    rows: list[tuple[str, float]] = []
    if isinstance(feature_importance, Mapping):
        rows = [(str(key), _safe_stat(value)) for key, value in feature_importance.items()]
    elif isinstance(feature_importance, pd.DataFrame):
        feature_column = _first_existing(feature_importance.columns, ("feature", "name", "column"))
        importance_column = _first_existing(feature_importance.columns, ("importance", "value", "score"))
        if feature_column is None or importance_column is None:
            raise ValueError("Feature importance DataFrame must contain feature/name and importance/value columns.")
        rows = [
            (str(row[feature_column]), _safe_stat(row[importance_column]))
            for _, row in feature_importance[[feature_column, importance_column]].iterrows()
        ]
    elif isinstance(feature_importance, pd.Series):
        rows = [(str(index), _safe_stat(value)) for index, value in feature_importance.items()]
    else:
        raise TypeError(f"Unsupported feature importance type: {type(feature_importance)!r}")

    rows.sort(key=lambda item: (-abs(item[1]), item[0]))
    total = float(sum(value for _, value in rows))
    abs_total = float(sum(abs(value) for _, value in rows))
    normalized_total = abs_total if abs_total != 0 else 1.0
    normalized_rows = [
        {
            "feature": feature,
            "importance": value,
            "normalized_importance": _safe_stat(abs(value) / normalized_total),
        }
        for feature, value in rows
    ]
    return {
        "rows": normalized_rows,
        "summary": {
            "feature_count": len(rows),
            "total_importance": total,
            "absolute_total_importance": abs_total,
            "top_feature": rows[0][0] if rows else None,
            "top_importance": rows[0][1] if rows else 0.0,
            "hhi": _safe_stat(sum((abs(value) / normalized_total) ** 2 for _, value in rows)),
        },
    }


def _regime_performance(frame: pd.DataFrame, regime: pd.Series, prediction_column: str, target_column: str) -> list[dict[str, Any]]:
    joined = pd.concat(
        [
            frame[prediction_column].rename("prediction"),
            frame[target_column].rename("target"),
            regime.rename("regime"),
        ],
        axis=1,
    ).dropna(subset=["prediction", "target", "regime"])
    if joined.empty:
        return []
    records: list[dict[str, Any]] = []
    for regime_name, group in joined.groupby("regime", sort=True):
        residual = group["target"] - group["prediction"]
        records.append(
            {
                "regime": str(regime_name),
                "count": int(group.shape[0]),
                "prediction_mean": _safe_stat(group["prediction"].mean()),
                "target_mean": _safe_stat(group["target"].mean()),
                "residual_mean": _safe_stat(residual.mean()),
                "mae": _safe_stat(residual.abs().mean()),
                "rmse": _safe_stat(np.sqrt(np.mean(np.square(residual.to_numpy())))),
                "pearson": _safe_stat(group["prediction"].corr(group["target"], method="pearson")),
                "spearman": _safe_stat(group["prediction"].corr(group["target"], method="spearman")),
            }
        )
    return records


def model_diagnostics(
    frame: pd.DataFrame | pd.Series | Mapping[str, Any],
    *,
    prediction_column: str = "prediction",
    target_column: str = "target",
    feature_importance: Any = None,
    regime: pd.Series | pd.DataFrame | Mapping[str, Any] | None = None,
    calibration_buckets: int = 5,
) -> dict[str, Any]:
    panel = _frame_from_input(frame, value_name=prediction_column)
    if prediction_column not in panel.columns:
        inferred_prediction = _first_existing(panel.columns, ("prediction", "pred", "score", "forecast", "y_hat"))
        if inferred_prediction is None:
            raise ValueError("A prediction column is required for model diagnostics.")
        prediction_column = inferred_prediction
    if target_column not in panel.columns:
        inferred_target = _first_existing(panel.columns, ("target", "label", "y", "return"))
        if inferred_target is None:
            raise ValueError("A target column is required for model diagnostics.")
        target_column = inferred_target

    prediction = panel[prediction_column].astype(float)
    target = panel[target_column].astype(float)
    residual = target - prediction
    joined = pd.concat([prediction.rename("prediction"), target.rename("target"), residual.rename("residual")], axis=1).dropna()

    summary = {
        "count": int(joined.shape[0]),
        "prediction_mean": _safe_stat(joined["prediction"].mean()),
        "prediction_std": _safe_stat(joined["prediction"].std(ddof=0)),
        "target_mean": _safe_stat(joined["target"].mean()),
        "target_std": _safe_stat(joined["target"].std(ddof=0)),
        "pearson": _safe_stat(joined["prediction"].corr(joined["target"], method="pearson")),
        "spearman": _safe_stat(joined["prediction"].corr(joined["target"], method="spearman")),
    }

    if not joined.empty:
        prediction_hist = _histogram_summary(joined["prediction"], bins=10)
        residual_hist = _histogram_summary(joined["residual"], bins=10)
    else:
        prediction_hist = {"bins": [], "counts": []}
        residual_hist = {"bins": [], "counts": []}

    residual_summary = {
        "summary": {
            "mean": _safe_stat(joined["residual"].mean()) if not joined.empty else 0.0,
            "std": _safe_stat(joined["residual"].std(ddof=0)) if not joined.empty else 0.0,
            "mae": _safe_stat(joined["residual"].abs().mean()) if not joined.empty else 0.0,
            "rmse": _safe_stat(np.sqrt(np.mean(np.square(joined["residual"].to_numpy())))) if not joined.empty else 0.0,
            "median_abs_error": _safe_stat(joined["residual"].abs().median()) if not joined.empty else 0.0,
        },
        "histogram": residual_hist,
        "series": [
            {"datetime": _clean_timestamp(index), "residual": _safe_stat(value)}
            for index, value in joined["residual"].sort_index().items()
        ],
    }

    calibration_rows: list[dict[str, Any]] = []
    if not joined.empty:
        buckets = _bucket_series(joined["prediction"], calibration_buckets, labels=[str(idx + 1) for idx in range(calibration_buckets)])
        calibration_frame = joined.copy()
        calibration_frame["bucket"] = buckets.values
        for bucket_name, group in calibration_frame.groupby("bucket", sort=True):
            calibration_rows.append(
                {
                    "bucket": str(bucket_name),
                    "count": int(group.shape[0]),
                    "prediction_mean": _safe_stat(group["prediction"].mean()),
                    "target_mean": _safe_stat(group["target"].mean()),
                    "residual_mean": _safe_stat(group["residual"].mean()),
                    "mae": _safe_stat(group["residual"].abs().mean()),
                    "directional_hit_rate": _safe_stat(
                        (np.sign(group["prediction"].to_numpy()) == np.sign(group["target"].to_numpy())).mean()
                    ),
                }
            )
        calibration_rows.sort(key=lambda row: row["bucket"])

    regime_series: pd.Series | None = None
    if regime is not None:
        if isinstance(regime, pd.DataFrame):
            regime_frame = _frame_from_input(regime)
            regime_column = regime_frame.columns[0]
            regime_series = regime_frame[regime_column]
        else:
            regime_series = _frame_from_input(regime, value_name="regime").iloc[:, 0]
        regime_series = regime_series.reindex(panel.index)
    elif "regime" in panel.columns:
        regime_series = panel["regime"]
    elif {"volatility", "funding_rate", "quote_volume"}.intersection(panel.columns):
        regime_report = slice_market_regimes(panel)
        regime_labels = pd.DataFrame(regime_report["labels"])
        regime_labels["datetime"] = pd.to_datetime(regime_labels["datetime"])
        regime_series = regime_labels.set_index("datetime")["regime"].reindex(panel.index.get_level_values("datetime"))
        regime_series.index = panel.index

    feature_importance_payload = _feature_importance_payload(feature_importance)
    regime_performance = _regime_performance(panel, regime_series, prediction_column, target_column) if regime_series is not None else []

    return {
        "summary": summary,
        "prediction_distribution": {
            "summary": _series_summary(joined["prediction"]),
            "histogram": prediction_hist,
        },
        "residual_analysis": residual_summary,
        "calibration_buckets": calibration_rows,
        "feature_importance": feature_importance_payload,
        "regime_sliced_performance": regime_performance,
    }


def _panel_to_period_series(frame: pd.DataFrame, value_column: str, aggregation: str = "sum") -> pd.Series:
    if value_column not in frame.columns:
        raise ValueError(f"Column not found: {value_column}")
    if isinstance(frame.index, pd.MultiIndex):
        grouped = frame.groupby(level="datetime", sort=True)[value_column]
    elif isinstance(frame.index, pd.DatetimeIndex):
        grouped = frame[value_column]
    else:
        raise ValueError("Expected a datetime index or datetime/symbol MultiIndex.")
    if aggregation == "mean":
        if isinstance(grouped, pd.Series):
            return grouped.sort_index()
        return grouped.mean().sort_index()
    if aggregation == "sum":
        if isinstance(grouped, pd.Series):
            return grouped.sort_index()
        return grouped.sum().sort_index()
    raise ValueError(f"Unsupported aggregation: {aggregation}")


def _drawdown_from_curve(curve: pd.Series) -> dict[str, Any]:
    if curve.empty:
        return {"max_drawdown": 0.0, "underwater_periods": 0, "worst_start": None, "worst_end": None}
    running_max = curve.cummax()
    drawdown = curve - running_max
    worst_end = drawdown.idxmin()
    peak_before_worst = curve.loc[:worst_end].idxmax() if worst_end in curve.index else curve.idxmax()
    return {
        "max_drawdown": _safe_stat(drawdown.min()),
        "underwater_periods": int((drawdown < 0).sum()),
        "worst_start": _clean_timestamp(peak_before_worst),
        "worst_end": _clean_timestamp(worst_end),
    }


def _period_summary(series: pd.Series, periods_per_year: int | None = None) -> dict[str, Any]:
    clean = series.dropna().astype(float)
    if clean.empty:
        return {
            "count": 0,
            "total": 0.0,
            "mean": 0.0,
            "std": 0.0,
            "hit_rate": 0.0,
            "profit_factor": 0.0,
            "sharpe": 0.0,
            "annualized_return": 0.0,
        }
    positives = clean[clean > 0].sum()
    negatives = abs(clean[clean < 0].sum())
    profit_factor = float(positives / negatives) if negatives > 0 else float("inf") if positives > 0 else 0.0
    sharpe = float(clean.mean() / clean.std(ddof=0) * math.sqrt(periods_per_year)) if periods_per_year and clean.std(ddof=0) > 0 else 0.0
    return {
        "count": int(clean.size),
        "total": float(clean.sum()),
        "mean": float(clean.mean()),
        "std": float(clean.std(ddof=0)),
        "hit_rate": float((clean > 0).mean()),
        "profit_factor": profit_factor if math.isfinite(profit_factor) else 0.0,
        "sharpe": sharpe,
        "annualized_return": float(clean.mean() * periods_per_year) if periods_per_year else 0.0,
    }


def strategy_analytics(
    frame: pd.DataFrame | pd.Series | Mapping[str, Any],
    *,
    pnl_column: str = "pnl",
    position_column: str = "position",
    return_column: str = "asset_return",
    benchmark_column: str | None = None,
    adv_column: str | None = None,
    rebalance_column: str | None = None,
    cost_bps: float = 0.0,
    periods_per_year: int | None = None,
) -> dict[str, Any]:
    panel = _frame_from_input(frame, value_name=pnl_column)
    if pnl_column not in panel.columns and {position_column, return_column}.issubset(panel.columns):
        panel[pnl_column] = panel[position_column].astype(float) * panel[return_column].astype(float)
    elif pnl_column not in panel.columns:
        inferred = _first_existing(panel.columns, ("pnl", "profit", "return", "pnl_change"))
        if inferred is None:
            raise ValueError("A PnL column or position/return pair is required for strategy analytics.")
        pnl_column = inferred

    pnl_period = _panel_to_period_series(panel, pnl_column, aggregation="sum")
    curve = pnl_period.cumsum()
    summary = _period_summary(pnl_period, periods_per_year=periods_per_year)
    summary["equity_curve_end"] = _safe_stat(curve.iloc[-1]) if not curve.empty else 0.0
    if benchmark_column and benchmark_column in panel.columns:
        benchmark_period = _panel_to_period_series(panel, benchmark_column, aggregation="sum")
        summary["benchmark_total"] = _safe_stat(benchmark_period.sum())
        summary["alpha_total"] = _safe_stat(pnl_period.sum() - benchmark_period.sum())

    exposure_records: list[dict[str, Any]] = []
    if position_column in panel.columns:
        positions = panel[position_column].astype(float)
        if isinstance(panel.index, pd.MultiIndex):
            for dt_value, group in positions.groupby(level="datetime", sort=True):
                gross = float(group.abs().sum())
                exposure_records.append(
                    {
                        "datetime": _clean_timestamp(dt_value),
                        "gross_exposure": _safe_stat(gross),
                        "net_exposure": _safe_stat(group.sum()),
                        "long_exposure": _safe_stat(group[group > 0].sum()),
                        "short_exposure": _safe_stat(abs(group[group < 0].sum())),
                        "concentration": _safe_stat(group.abs().max() / gross) if gross > 0 else 0.0,
                    }
                )
        else:
            gross = float(positions.abs().sum())
            exposure_records.append(
                {
                    "datetime": _clean_timestamp(panel.index[0]) if len(panel.index) else None,
                    "gross_exposure": _safe_stat(gross),
                    "net_exposure": _safe_stat(positions.sum()),
                    "long_exposure": _safe_stat(positions[positions > 0].sum()),
                    "short_exposure": _safe_stat(abs(positions[positions < 0].sum())),
                    "concentration": _safe_stat(positions.abs().max() / gross) if gross > 0 else 0.0,
                }
            )
    exposure_summary = {
        "series": exposure_records,
        "summary": {
            "mean_gross_exposure": _safe_stat(np.mean([row["gross_exposure"] for row in exposure_records])) if exposure_records else 0.0,
            "mean_net_exposure": _safe_stat(np.mean([row["net_exposure"] for row in exposure_records])) if exposure_records else 0.0,
            "max_gross_exposure": _safe_stat(max((row["gross_exposure"] for row in exposure_records), default=0.0)),
            "mean_concentration": _safe_stat(np.mean([row["concentration"] for row in exposure_records])) if exposure_records else 0.0,
        },
    }

    long_short_attribution: dict[str, Any] = {"summary": {"long_pnl": 0.0, "short_pnl": 0.0, "net_pnl": _safe_stat(pnl_period.sum())}, "top_contributors": []}
    if {position_column, return_column}.issubset(panel.columns):
        row_pnl = panel[position_column].astype(float) * panel[return_column].astype(float)
        long_pnl = float(row_pnl[panel[position_column] > 0].sum())
        short_pnl = float(row_pnl[panel[position_column] < 0].sum())
        if isinstance(panel.index, pd.MultiIndex):
            symbol_contrib = row_pnl.groupby(level="symbol").sum().sort_values(ascending=False)
        else:
            symbol_contrib = row_pnl.groupby(panel.index).sum().sort_values(ascending=False)
        long_short_attribution = {
            "summary": {
                "long_pnl": long_pnl,
                "short_pnl": short_pnl,
                "net_pnl": _safe_stat(row_pnl.sum()),
            },
            "top_contributors": [
                {"symbol": str(symbol), "pnl": _safe_stat(value)} for symbol, value in symbol_contrib.head(10).items()
            ],
        }

    turnover_records: list[dict[str, Any]] = []
    turnover_series = pd.Series(dtype="float64")
    if position_column in panel.columns and isinstance(panel.index, pd.MultiIndex):
        position_wide = panel[position_column].unstack("symbol").fillna(0.0)
        turnover_series = position_wide.diff().abs().sum(axis=1).fillna(position_wide.abs().sum(axis=1))
        for index_value, value in turnover_series.items():
            turnover_records.append({"datetime": _clean_timestamp(index_value), "turnover": _safe_stat(value)})
    elif position_column in panel.columns and len(panel.index) > 0:
        turnover_series = pd.Series([0.0], index=pd.Index([panel.index[0]], name=panel.index.name))
        turnover_records.append({"datetime": _clean_timestamp(panel.index[0]), "turnover": 0.0})

    if not turnover_series.empty:
        rebalance_mask = None
        if rebalance_column and rebalance_column in panel.columns and isinstance(panel.index, pd.MultiIndex):
            rebalance_mask = panel.groupby(level="datetime")[rebalance_column].first().reindex(turnover_series.index).fillna(False)
        rebalance_turnover = turnover_series[rebalance_mask] if rebalance_mask is not None else turnover_series
        non_rebalance_turnover = turnover_series[~rebalance_mask] if rebalance_mask is not None else pd.Series(dtype=float)
        estimated_cost = float(turnover_series.sum() * cost_bps / 10000.0)
        rebalance_impact = {
            "series": turnover_records,
            "summary": {
                "mean_turnover": _safe_stat(turnover_series.mean()),
                "median_turnover": _safe_stat(turnover_series.median()),
                "total_turnover": _safe_stat(turnover_series.sum()),
                "estimated_cost": estimated_cost,
                "rebalance_turnover_mean": _safe_stat(rebalance_turnover.mean()) if not rebalance_turnover.empty else 0.0,
                "non_rebalance_turnover_mean": _safe_stat(non_rebalance_turnover.mean()) if not non_rebalance_turnover.empty else 0.0,
            },
        }
    else:
        rebalance_impact = {
            "series": [],
            "summary": {
                "mean_turnover": 0.0,
                "median_turnover": 0.0,
                "total_turnover": 0.0,
                "estimated_cost": 0.0,
                "rebalance_turnover_mean": 0.0,
                "non_rebalance_turnover_mean": 0.0,
            },
        }

    capacity_proxy = {"summary": {"capacity_proxy": 0.0, "adv_to_turnover_median": 0.0, "usage_ratio_median": 0.0}}
    if adv_column and adv_column in panel.columns and not turnover_series.empty:
        if isinstance(panel.index, pd.MultiIndex):
            adv_period = panel.groupby(level="datetime")[adv_column].sum().reindex(turnover_series.index).fillna(0.0)
        else:
            adv_period = pd.Series([float(panel[adv_column].sum())], index=turnover_series.index[:1])
        usage_ratio = turnover_series.reindex(adv_period.index).fillna(0.0) / adv_period.replace(0, np.nan)
        adv_to_turnover = adv_period / turnover_series.reindex(adv_period.index).replace(0, np.nan)
        capacity_proxy = {
            "summary": {
                "capacity_proxy": _safe_stat(adv_to_turnover.median()),
                "adv_to_turnover_median": _safe_stat(adv_to_turnover.median()),
                "usage_ratio_median": _safe_stat(usage_ratio.median()),
            }
        }

    return {
        "pnl_curve_summary": {
            "series": [{"datetime": _clean_timestamp(index), "curve": _safe_stat(value)} for index, value in curve.items()],
            "summary": summary,
            "drawdown": _drawdown_from_curve(curve),
        },
        "long_short_attribution": long_short_attribution,
        "exposure_decomposition": exposure_summary,
        "turnover_rebalance_impact": rebalance_impact,
        "capacity_proxy": capacity_proxy,
    }


def _normalize_timestamp_field(frame: pd.DataFrame, candidates: Sequence[str]) -> pd.DataFrame:
    result = frame.copy()
    timestamp_column = _first_existing(result.columns, candidates)
    if timestamp_column is not None:
        result[timestamp_column] = pd.to_datetime(result[timestamp_column], utc=True).dt.tz_localize(None)
    return result


def _standardize_orders(orders: pd.DataFrame | Mapping[str, Any]) -> pd.DataFrame:
    frame = _normalize_index(_frame_from_input(orders))
    return _normalize_timestamp_field(frame, ("created_at", "submitted_at", "timestamp", "time"))


def _standardize_fills(fills: pd.DataFrame | Mapping[str, Any]) -> pd.DataFrame:
    frame = _normalize_index(_frame_from_input(fills))
    return _normalize_timestamp_field(frame, ("fill_time", "timestamp", "created_at", "time"))


def _coalesce_column(frame: pd.DataFrame, candidates: Sequence[str], *, required: bool = True) -> str | None:
    column = _first_existing(frame.columns, candidates)
    if column is None and required:
        raise ValueError(f"None of the following columns were found: {', '.join(candidates)}")
    return column


def trade_quality(
    orders: pd.DataFrame | Mapping[str, Any],
    fills: pd.DataFrame | Mapping[str, Any],
    *,
    market_data: pd.DataFrame | Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    orders_frame = _standardize_orders(orders)
    fills_frame = _standardize_fills(fills)
    if orders_frame.empty:
        return {
            "order_fill_timeline": [],
            "slippage_breakdown": {"summary": {}, "by_side": []},
            "fill_ratio": {"quantity": 0.0, "orders": 0.0},
            "cancel_ratio": {"count": 0.0, "quantity": 0.0},
            "delay": {"summary": {}},
            "drift_summary": {"summary": {}},
            "reconcile_mismatch_summary": {"summary": {}},
        }

    order_id_column = _coalesce_column(orders_frame, ("order_id", "id", "client_order_id"))
    fill_order_id_column = _coalesce_column(fills_frame, ("order_id", "id", "client_order_id"), required=False) if not fills_frame.empty else None
    quantity_column = _coalesce_column(orders_frame, ("quantity", "qty", "order_qty", "size"))
    fill_quantity_column = _coalesce_column(fills_frame, ("filled_qty", "quantity", "qty", "size"), required=False) if not fills_frame.empty else None
    side_column = _coalesce_column(orders_frame, ("side",), required=False)
    status_column = _coalesce_column(orders_frame, ("status", "order_status"), required=False)
    order_price_column = _coalesce_column(orders_frame, ("price", "limit_price", "decision_price", "order_price"), required=False)
    fill_price_column = _coalesce_column(fills_frame, ("fill_price", "price", "execution_price"), required=False) if not fills_frame.empty else None
    if market_data is not None:
        market_frame = _normalize_index(_frame_from_input(market_data))
        market_price_column = _coalesce_column(market_frame, ("mid_price", "mark_price", "price", "close"), required=False)
    else:
        market_frame = pd.DataFrame()
        market_price_column = None

    orders_work = orders_frame.copy()
    fills_work = fills_frame.copy()
    if order_id_column != "order_id":
        orders_work = orders_work.rename(columns={order_id_column: "order_id"})
    if fill_order_id_column and fill_order_id_column != "order_id":
        fills_work = fills_work.rename(columns={fill_order_id_column: "order_id"})
    if quantity_column != "quantity":
        orders_work = orders_work.rename(columns={quantity_column: "quantity"})
    if fill_quantity_column and fill_quantity_column != "filled_qty":
        fills_work = fills_work.rename(columns={fill_quantity_column: "filled_qty"})
    if side_column and side_column != "side":
        orders_work = orders_work.rename(columns={side_column: "side"})
    if status_column and status_column != "status":
        orders_work = orders_work.rename(columns={status_column: "status"})
    if order_price_column and order_price_column != "order_price":
        orders_work = orders_work.rename(columns={order_price_column: "order_price"})
    if fill_price_column and fill_price_column != "fill_price":
        fills_work = fills_work.rename(columns={fill_price_column: "fill_price"})

    fills_summary = pd.DataFrame()
    if not fills_work.empty and {"order_id", "filled_qty"}.issubset(fills_work.columns):
        fill_agg_dict: dict[str, Any] = {"filled_qty": "sum"}
        if "fill_price" in fills_work.columns:
            fill_agg_dict["fill_price"] = "mean"
        if "fill_time" in fills_work.columns:
            fill_agg_dict["fill_time"] = "min"
        fills_summary = fills_work.groupby("order_id", sort=True).agg(fill_agg_dict)
        if "fill_price" in fills_summary.columns:
            fills_summary = fills_summary.rename(columns={"fill_price": "avg_fill_price"})
        if "fill_time" in fills_summary.columns:
            fills_summary = fills_summary.rename(columns={"fill_time": "first_fill_time"})

    merged = orders_work.merge(fills_summary, how="left", left_on="order_id", right_index=True)
    if "filled_qty" not in merged.columns:
        merged["filled_qty"] = 0.0
    merged["filled_qty"] = merged["filled_qty"].fillna(0.0).astype(float)
    merged["quantity"] = merged["quantity"].astype(float)
    merged["fill_qty_gap"] = merged["quantity"] - merged["filled_qty"]
    if "avg_fill_price" not in merged.columns:
        merged["avg_fill_price"] = np.nan
    if "first_fill_time" not in merged.columns:
        merged["first_fill_time"] = pd.NaT
    if "order_price" not in merged.columns:
        merged["order_price"] = np.nan
    if "side" not in merged.columns:
        merged["side"] = "UNKNOWN"
    merged["side"] = merged["side"].astype(str).str.upper()
    merged["price_reference"] = merged["order_price"].where(merged["order_price"].notna(), merged["avg_fill_price"])
    merged["signed_slippage_bps"] = np.where(
        merged["price_reference"].notna() & merged["avg_fill_price"].notna(),
        np.where(
            merged["side"].eq("BUY"),
            (merged["avg_fill_price"] - merged["price_reference"]) / merged["price_reference"] * 10000.0,
            (merged["price_reference"] - merged["avg_fill_price"]) / merged["price_reference"] * 10000.0,
        ),
        0.0,
    )

    if market_price_column and not market_frame.empty and market_price_column in market_frame.columns:
        if isinstance(market_frame.index, pd.MultiIndex):
            market_series = market_frame.groupby(level="datetime")[market_price_column].mean()
        else:
            market_series = market_frame[market_price_column]
        merged["market_reference_price"] = merged["first_fill_time"].map(lambda ts: market_series.get(ts, np.nan))
        merged["market_drift_bps"] = np.where(
            merged["market_reference_price"].notna() & merged["price_reference"].notna(),
            np.where(
                merged["side"].eq("BUY"),
                (merged["market_reference_price"] - merged["price_reference"]) / merged["price_reference"] * 10000.0,
                (merged["price_reference"] - merged["market_reference_price"]) / merged["price_reference"] * 10000.0,
            ),
            0.0,
        )
    else:
        merged["market_drift_bps"] = 0.0

    fill_ratio_quantity = float(merged["filled_qty"].sum() / merged["quantity"].sum()) if merged["quantity"].sum() > 0 else 0.0
    full_fill_ratio = float((merged["fill_qty_gap"] <= 1e-12).mean()) if not merged.empty else 0.0
    cancel_mask = merged.get("status", pd.Series("UNKNOWN", index=merged.index)).astype(str).str.upper().isin({"CANCELED", "CANCELLED", "EXPIRED"})
    cancel_ratio_count = float(cancel_mask.mean()) if not merged.empty else 0.0
    cancel_ratio_qty = float(merged.loc[cancel_mask, "quantity"].sum() / merged["quantity"].sum()) if merged["quantity"].sum() > 0 else 0.0

    delay_values = (merged["first_fill_time"] - merged["created_at"]).dt.total_seconds()
    delay_summary = {
        "count": int(delay_values.dropna().size),
        "mean_seconds": _safe_stat(delay_values.mean()) if not delay_values.dropna().empty else 0.0,
        "median_seconds": _safe_stat(delay_values.median()) if not delay_values.dropna().empty else 0.0,
        "p95_seconds": _safe_stat(delay_values.quantile(0.95)) if not delay_values.dropna().empty else 0.0,
    }

    slippage_summary = {
        "summary": {
            "mean_bps": _safe_stat(merged["signed_slippage_bps"].mean()),
            "median_bps": _safe_stat(merged["signed_slippage_bps"].median()),
            "p95_bps": _safe_stat(merged["signed_slippage_bps"].quantile(0.95)),
            "market_drift_mean_bps": _safe_stat(merged["market_drift_bps"].mean()),
        },
        "by_side": [
            {
                "side": str(side),
                "count": int(group.shape[0]),
                "mean_bps": _safe_stat(group["signed_slippage_bps"].mean()),
                "median_bps": _safe_stat(group["signed_slippage_bps"].median()),
            }
            for side, group in merged.groupby("side", sort=True)
        ],
    }

    if not fills_work.empty:
        timeline_orders = orders_work.copy()
        timeline_orders["event_type"] = "order_created"
        timeline_orders["event_time"] = timeline_orders["created_at"]
        timeline_orders["event_qty"] = timeline_orders["quantity"]
        timeline_orders["event_price"] = timeline_orders.get("order_price", np.nan)
        timeline_fills = fills_work.copy()
        timeline_fills["event_type"] = "fill"
        timeline_fills["event_time"] = timeline_fills.get("fill_time", timeline_fills.get("created_at", pd.NaT))
        timeline_fills["event_qty"] = timeline_fills.get("filled_qty", timeline_fills.get("quantity", np.nan))
        timeline_fills["event_price"] = timeline_fills.get("fill_price", np.nan)
        timeline = pd.concat([timeline_orders, timeline_fills], ignore_index=True, sort=False)
    else:
        timeline = orders_work.copy()
        timeline["event_type"] = "order_created"
        timeline["event_time"] = timeline["created_at"]
        timeline["event_qty"] = timeline["quantity"]
        timeline["event_price"] = timeline.get("order_price", np.nan)

    timeline = timeline.sort_values(["event_time", "event_type", "order_id"], kind="mergesort")
    order_fill_timeline = [
        {
            "event_time": _clean_timestamp(row.get("event_time")),
            "event_type": str(row.get("event_type")),
            "order_id": str(row.get("order_id")),
            "symbol": str(row.get("symbol")) if "symbol" in row else None,
            "side": str(row.get("side")) if "side" in row else None,
            "status": str(row.get("status")) if "status" in row else None,
            "quantity": _safe_stat(row.get("event_qty")),
            "price": _safe_stat(row.get("event_price")) if pd.notna(row.get("event_price")) else None,
        }
        for _, row in timeline.iterrows()
    ]

    unmatched_fills = 0
    overfilled_orders = int((merged["fill_qty_gap"] < -1e-12).sum())
    quantity_gap_total = _safe_stat(merged["fill_qty_gap"].sum())
    if fill_order_id_column and not fills_work.empty:
        unmatched_fills = int((~fills_work["order_id"].isin(merged["order_id"])).sum())

    return {
        "order_fill_timeline": order_fill_timeline,
        "slippage_breakdown": slippage_summary,
        "fill_ratio": {
            "quantity": fill_ratio_quantity,
            "orders": full_fill_ratio,
        },
        "cancel_ratio": {
            "count": cancel_ratio_count,
            "quantity": cancel_ratio_qty,
        },
        "delay": {"summary": delay_summary},
        "drift_summary": {
            "summary": {
                "mean_signed_slippage_bps": _safe_stat(merged["signed_slippage_bps"].mean()),
                "median_signed_slippage_bps": _safe_stat(merged["signed_slippage_bps"].median()),
                "mean_market_drift_bps": _safe_stat(merged["market_drift_bps"].mean()),
                "median_delay_seconds": delay_summary["median_seconds"],
            }
        },
        "reconcile_mismatch_summary": {
            "summary": {
                "order_count": int(merged.shape[0]),
                "fill_count": int(fills_work.shape[0]),
                "filled_quantity": _safe_stat(merged["filled_qty"].sum()),
                "ordered_quantity": _safe_stat(merged["quantity"].sum()),
                "fill_ratio_quantity": fill_ratio_quantity,
                "full_fill_ratio": full_fill_ratio,
                "cancel_ratio_count": cancel_ratio_count,
                "cancel_ratio_quantity": cancel_ratio_qty,
                "unmatched_fills": unmatched_fills,
                "overfilled_orders": overfilled_orders,
                "quantity_gap_total": quantity_gap_total,
                "quantity_gap_abs_total": _safe_stat(merged["fill_qty_gap"].abs().sum()),
            }
        },
    }


def slice_market_regimes(
    frame: pd.DataFrame | pd.Series | Mapping[str, Any],
    *,
    volatility_column: str = "return",
    funding_column: str = "funding_rate",
    liquidity_column: str = "quote_volume",
    volatility_window: int = 4,
    buckets: int = 3,
) -> dict[str, Any]:
    panel = _frame_from_input(frame)
    if not isinstance(panel.index, pd.MultiIndex):
        if isinstance(panel.index, pd.DatetimeIndex):
            panel.index = pd.MultiIndex.from_arrays([panel.index, ["ALL"] * len(panel)], names=["datetime", "symbol"])
        else:
            raise ValueError("Regime slicing requires datetime information.")

    metric_frame = pd.DataFrame(index=pd.Index(panel.index.get_level_values("datetime").unique().sort_values(), name="datetime"))
    if volatility_column in panel.columns:
        per_symbol = panel[volatility_column].groupby(level="symbol").rolling(volatility_window, min_periods=1).std(ddof=0)
        per_symbol.index = per_symbol.index.droplevel(0)
        metric_frame["volatility"] = per_symbol.groupby(level="datetime").mean().reindex(metric_frame.index).fillna(0.0)
    else:
        metric_frame["volatility"] = 0.0
    if funding_column in panel.columns:
        metric_frame["funding"] = panel[funding_column].groupby(level="datetime").mean().reindex(metric_frame.index).fillna(0.0)
    else:
        metric_frame["funding"] = 0.0
    if liquidity_column in panel.columns:
        metric_frame["liquidity"] = panel[liquidity_column].groupby(level="datetime").sum().reindex(metric_frame.index).fillna(0.0)
    else:
        metric_frame["liquidity"] = 0.0

    labels: dict[str, pd.Series] = {}
    for column in ("volatility", "funding", "liquidity"):
        labels[column] = _bucket_series(metric_frame[column], buckets, labels=_REGIME_LABELS)
    regime_label = labels["volatility"].fillna("mid").astype(str)
    for column in ("funding", "liquidity"):
        regime_label = regime_label.str.cat(labels[column].fillna("mid").astype(str), sep="__" + column + "_")
    metric_frame["regime"] = regime_label
    metric_frame["volatility_bucket"] = labels["volatility"].fillna("mid").astype(str)
    metric_frame["funding_bucket"] = labels["funding"].fillna("mid").astype(str)
    metric_frame["liquidity_bucket"] = labels["liquidity"].fillna("mid").astype(str)

    regime_rows: list[dict[str, Any]] = []
    for regime_name, group in metric_frame.groupby("regime", sort=True):
        regime_rows.append(
            {
                "regime": str(regime_name),
                "count": int(group.shape[0]),
                "volatility_mean": _safe_stat(group["volatility"].mean()),
                "funding_mean": _safe_stat(group["funding"].mean()),
                "liquidity_mean": _safe_stat(group["liquidity"].mean()),
            }
        )

    return {
        "labels": [
            {
                "datetime": _clean_timestamp(index),
                "volatility": _safe_stat(row["volatility"]),
                "funding": _safe_stat(row["funding"]),
                "liquidity": _safe_stat(row["liquidity"]),
                "volatility_bucket": str(row["volatility_bucket"]),
                "funding_bucket": str(row["funding_bucket"]),
                "liquidity_bucket": str(row["liquidity_bucket"]),
                "regime": str(row["regime"]),
            }
            for index, row in metric_frame.iterrows()
        ],
        "regime_summary": regime_rows,
        "metric_summary": {column: _series_summary(metric_frame[column]) for column in ("volatility", "funding", "liquidity")},
    }


def _report_summary(report_type: str, payload: Mapping[str, Any]) -> dict[str, Any]:
    flattened = _jsonable(payload)
    summary: dict[str, Any] = {"report_type": report_type}
    if report_type == "factor" and isinstance(flattened, Mapping):
        factor_reports = flattened.get("factor_reports", [])
        if factor_reports:
            first = factor_reports[0]
            summary["mean_ic"] = first.get("ic", {}).get("summary", {}).get("mean", 0.0)
            summary["mean_rank_ic"] = first.get("rank_ic", {}).get("summary", {}).get("mean", 0.0)
    elif report_type == "model" and isinstance(flattened, Mapping):
        model_summary = flattened.get("summary", {})
        summary["pearson"] = model_summary.get("pearson", 0.0)
        summary["count"] = model_summary.get("count", 0)
    elif report_type in {"backtest", "strategy_candidate"} and isinstance(flattened, Mapping):
        pnl_section = flattened.get("pnl_curve_summary", {})
        summary_section = pnl_section.get("summary", {})
        summary["total_pnl"] = summary_section.get("total", 0.0)
        summary["max_drawdown"] = pnl_section.get("drawdown", {}).get("max_drawdown", 0.0)
        summary["sharpe"] = summary_section.get("sharpe", 0.0)
    elif report_type == "execution" and isinstance(flattened, Mapping):
        fill_ratio = flattened.get("fill_ratio", {})
        summary["fill_ratio_quantity"] = fill_ratio.get("quantity", 0.0)
        summary["cancel_ratio_count"] = flattened.get("cancel_ratio", {}).get("count", 0.0)
    elif report_type == "paper" and isinstance(flattened, Mapping):
        summary["artifact_count"] = len(flattened.get("artifacts", [])) if isinstance(flattened.get("artifacts"), list) else 0
    return summary


def assemble_report(
    report_type: str,
    analysis_payload: Mapping[str, Any] | None,
    artifact_metadata: Mapping[str, Any] | None = None,
    *,
    title: str | None = None,
) -> dict[str, Any]:
    payload = _jsonable(analysis_payload or {})
    artifacts = _jsonable(artifact_metadata or {})
    section_candidates = {
        "factor": ("factor_reports", "factor_correlation_heatmap", "summary"),
        "model": ("summary", "prediction_distribution", "residual_analysis", "calibration_buckets", "feature_importance", "regime_sliced_performance"),
        "backtest": ("pnl_curve_summary", "long_short_attribution", "exposure_decomposition", "turnover_rebalance_impact", "capacity_proxy"),
        "execution": ("order_fill_timeline", "slippage_breakdown", "fill_ratio", "cancel_ratio", "delay", "drift_summary", "reconcile_mismatch_summary"),
        "paper": ("summary", "artifacts", "payload"),
        "strategy_candidate": ("factor_reports", "summary", "pnl_curve_summary", "prediction_distribution", "order_fill_timeline"),
    }
    desired_sections = section_candidates.get(report_type, ())
    sections: dict[str, Any] = {}
    if isinstance(payload, Mapping):
        for key in desired_sections:
            if key in payload:
                sections[key] = payload[key]
        if not sections:
            sections = dict(payload)
    return {
        "report_type": report_type,
        "title": title or f"{report_type.replace('_', ' ').title()} Report",
        "generated_at": utc_now_iso(),
        "artifact_metadata": artifacts,
        "analysis_payload": payload,
        "sections": sections,
        "summary": _report_summary(report_type, payload if isinstance(payload, Mapping) else {}),
    }


def build_factor_report(analysis_payload: Mapping[str, Any], artifact_metadata: Mapping[str, Any] | None = None) -> dict[str, Any]:
    return assemble_report("factor", analysis_payload, artifact_metadata)


def build_model_report(analysis_payload: Mapping[str, Any], artifact_metadata: Mapping[str, Any] | None = None) -> dict[str, Any]:
    return assemble_report("model", analysis_payload, artifact_metadata)


def build_backtest_report(analysis_payload: Mapping[str, Any], artifact_metadata: Mapping[str, Any] | None = None) -> dict[str, Any]:
    return assemble_report("backtest", analysis_payload, artifact_metadata)


def build_execution_report(analysis_payload: Mapping[str, Any], artifact_metadata: Mapping[str, Any] | None = None) -> dict[str, Any]:
    return assemble_report("execution", analysis_payload, artifact_metadata)


def build_paper_report(analysis_payload: Mapping[str, Any], artifact_metadata: Mapping[str, Any] | None = None) -> dict[str, Any]:
    return assemble_report("paper", analysis_payload, artifact_metadata)


def build_strategy_candidate_report(
    analysis_payload: Mapping[str, Any],
    artifact_metadata: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    return assemble_report("strategy_candidate", analysis_payload, artifact_metadata)
