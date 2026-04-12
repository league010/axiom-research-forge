from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


PERIODS_PER_YEAR = {
    "1m": 365 * 24 * 60,
    "5m": 365 * 24 * 12,
    "15m": 365 * 24 * 4,
    "30m": 365 * 24 * 2,
    "1h": 365 * 24,
    "4h": 365 * 6,
    "1d": 365,
}


def annualization_factor(frequency: str) -> int:
    return PERIODS_PER_YEAR.get(frequency, PERIODS_PER_YEAR["15m"])


def ensure_datetime(df: pd.DataFrame, column: str = "datetime") -> pd.DataFrame:
    if column in df.columns:
        df = df.copy()
        df[column] = pd.to_datetime(df[column], utc=True)
    return df


def ensure_panel_index(df: pd.DataFrame) -> pd.DataFrame:
    if {"datetime", "symbol"}.issubset(df.columns):
        df = df.copy()
        df["datetime"] = pd.to_datetime(df["datetime"], utc=True).dt.tz_localize(None)
        df = df.set_index(["datetime", "symbol"]).sort_index()
    if isinstance(df.index, pd.MultiIndex):
        names = list(df.index.names)
        if names != ["datetime", "symbol"]:
            df.index = df.index.set_names(["datetime", "symbol"])
        arrays = []
        for name in df.index.names:
            values = df.index.get_level_values(name)
            if name == "datetime":
                values = pd.to_datetime(values, utc=True).tz_localize(None)
            arrays.append(values)
        df = df.copy()
        df.index = pd.MultiIndex.from_arrays(arrays, names=df.index.names)
    return df.sort_index()


def cross_sectional_zscore(series: pd.Series) -> pd.Series:
    grouped = series.groupby(level="datetime")
    mean = grouped.transform("mean")
    std = grouped.transform("std").replace(0, np.nan)
    return ((series - mean) / std).fillna(0.0)


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def benjamini_hochberg(p_values: list[float]) -> list[float]:
    if not p_values:
        return []
    ranked = sorted(enumerate(p_values), key=lambda item: item[1])
    adjusted = [0.0] * len(p_values)
    running_min = 1.0
    n = len(p_values)
    for rank, (idx, p_value) in enumerate(reversed(ranked), start=1):
        bh_value = min(1.0, p_value * n / (n - rank + 1))
        running_min = min(running_min, bh_value)
        adjusted[idx] = running_min
    return adjusted


def normal_tail_pvalue(z_score: float) -> float:
    return math.erfc(abs(z_score) / math.sqrt(2))


def safe_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default
