from __future__ import annotations

from typing import Any

import pandas as pd


def regime_diagnostics(
    market: pd.DataFrame,
    *,
    return_col: str = "return",
    funding_col: str = "funding_rate",
    liquidity_col: str = "volume",
) -> dict[str, Any]:
    frame = market.copy()
    out: dict[str, Any] = {"volatility_regime": [], "funding_regime": [], "liquidity_regime": [], "market_state_slicing": []}
    if return_col in frame.columns:
        vol = frame[return_col].rolling(20, min_periods=1).std()
        frame["volatility_regime"] = pd.qcut(vol.rank(method="first"), min(3, len(frame)), labels=["low", "mid", "high"], duplicates="drop")
        out["volatility_regime"] = frame["volatility_regime"].astype(str).value_counts().to_dict()
    if funding_col in frame.columns:
        frame["funding_regime"] = pd.cut(frame[funding_col], bins=[-float("inf"), 0, float("inf")], labels=["negative", "positive"])
        out["funding_regime"] = frame["funding_regime"].astype(str).value_counts().to_dict()
    if liquidity_col in frame.columns:
        frame["liquidity_regime"] = pd.qcut(frame[liquidity_col].rank(method="first"), min(3, len(frame)), labels=["thin", "normal", "deep"], duplicates="drop")
        out["liquidity_regime"] = frame["liquidity_regime"].astype(str).value_counts().to_dict()
    group_cols = [col for col in ["volatility_regime", "funding_regime", "liquidity_regime"] if col in frame.columns]
    if group_cols and return_col in frame.columns:
        out["market_state_slicing"] = (
            frame.groupby(group_cols, observed=False)[return_col].agg(["mean", "std", "count"]).reset_index().astype(str).to_dict("records")
        )
    return out
