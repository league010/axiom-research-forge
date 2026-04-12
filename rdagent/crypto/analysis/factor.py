from __future__ import annotations

from typing import Any

import pandas as pd


def _records(obj: pd.Series | pd.DataFrame, name: str) -> pd.DataFrame:
    frame = obj.to_frame(name) if isinstance(obj, pd.Series) else obj.copy()
    if isinstance(frame.index, pd.MultiIndex):
        frame = frame.reset_index()
    if "datetime" in frame.columns:
        frame["datetime"] = pd.to_datetime(frame["datetime"], utc=True)
    return frame


def _safe_float(value: Any) -> float | None:
    try:
        if pd.isna(value):
            return None
        return round(float(value), 8)
    except Exception:
        return None


def factor_diagnostics(
    factor: pd.Series | pd.DataFrame,
    forward_returns: pd.Series | pd.DataFrame,
    *,
    factor_col: str = "factor",
    return_col: str = "return",
    quantiles: int = 5,
    rolling_window: int = 20,
) -> dict[str, Any]:
    f = _records(factor, factor_col)
    r = _records(forward_returns, return_col)
    if factor_col not in f.columns:
        f = f.rename(columns={f.columns[-1]: factor_col})
    if return_col not in r.columns:
        r = r.rename(columns={r.columns[-1]: return_col})
    keys = [key for key in ["datetime", "symbol"] if key in f.columns and key in r.columns]
    data = f.merge(r, on=keys, how="inner").dropna(subset=[factor_col, return_col])
    if data.empty:
        return {"summary": {}, "ic_series": [], "quantile_returns": [], "turnover": None, "stability": None}

    grouped = data.groupby("datetime") if "datetime" in data.columns else [(None, data)]
    ic_rows = []
    for ts, group in grouped:
        if len(group) < 2:
            continue
        ic_rows.append(
            {
                "datetime": ts.isoformat() if hasattr(ts, "isoformat") else str(ts),
                "ic": _safe_float(group[factor_col].corr(group[return_col], method="pearson")),
                "rank_ic": _safe_float(group[factor_col].corr(group[return_col], method="spearman")),
            }
        )
    ic_frame = pd.DataFrame(ic_rows)
    if not ic_frame.empty:
        ic_frame["rolling_ic"] = ic_frame["ic"].rolling(rolling_window, min_periods=1).mean()

    data["quantile"] = data.groupby("datetime")[factor_col].transform(
        lambda values: pd.qcut(values.rank(method="first"), min(quantiles, len(values)), labels=False, duplicates="drop") + 1
        if len(values) > 1
        else 1
    )
    quantile_returns = (
        data.groupby("quantile")[return_col]
        .mean()
        .reset_index()
        .rename(columns={return_col: "mean_return"})
        .to_dict("records")
    )

    turnover = None
    if {"datetime", "symbol"}.issubset(data.columns):
        ranked = data.sort_values(["datetime", factor_col]).copy()
        ranked["rank"] = ranked.groupby("datetime")[factor_col].rank(pct=True)
        piv = ranked.pivot(index="datetime", columns="symbol", values="rank").sort_index()
        turnover = _safe_float(piv.diff().abs().mean(axis=1).mean())

    corr = data[[factor_col, return_col]].corr().fillna(0.0).round(8).to_dict()
    return {
        "summary": {
            "ic": _safe_float(ic_frame["ic"].mean()) if not ic_frame.empty else None,
            "rank_ic": _safe_float(ic_frame["rank_ic"].mean()) if not ic_frame.empty else None,
            "ir": _safe_float(ic_frame["ic"].mean() / ic_frame["ic"].std()) if len(ic_frame) > 1 and ic_frame["ic"].std() else None,
        },
        "ic_series": ic_frame.fillna(0.0).to_dict("records") if not ic_frame.empty else [],
        "quantile_returns": [{**row, "mean_return": _safe_float(row["mean_return"])} for row in quantile_returns],
        "turnover": turnover,
        "holding_period_proxy": _safe_float(1 / turnover) if turnover else None,
        "factor_correlation_heatmap": corr,
        "stability": _safe_float(ic_frame["rank_ic"].rolling(rolling_window, min_periods=1).mean().std()) if not ic_frame.empty else None,
    }
