from __future__ import annotations

from typing import Any

import pandas as pd


def _safe(value: Any) -> float | None:
    try:
        if pd.isna(value):
            return None
        return round(float(value), 8)
    except Exception:
        return None


def strategy_analytics(
    returns: pd.Series | pd.DataFrame,
    *,
    position_frame: pd.DataFrame | None = None,
    side_col: str = "side",
    exposure_col: str = "exposure",
    turnover_col: str = "turnover",
) -> dict[str, Any]:
    series = returns.iloc[:, 0] if isinstance(returns, pd.DataFrame) else returns.copy()
    series = pd.to_numeric(series, errors="coerce").dropna()
    equity = (1 + series).cumprod()
    running_max = equity.cummax()
    drawdown = equity / running_max - 1
    out = {
        "pnl_curve": [{"index": str(idx), "value": _safe(val)} for idx, val in equity.items()],
        "drawdown_curve": [{"index": str(idx), "value": _safe(val)} for idx, val in drawdown.items()],
        "summary": {
            "total_return": _safe(equity.iloc[-1] - 1) if len(equity) else None,
            "max_drawdown": _safe(drawdown.min()) if len(drawdown) else None,
            "volatility": _safe(series.std()),
            "sharpe_proxy": _safe(series.mean() / series.std()) if len(series) > 1 and series.std() else None,
        },
        "long_short_attribution": {},
        "exposure_decomposition": {},
        "turnover_rebalance": {},
        "capacity_proxy": None,
    }
    if position_frame is not None and not position_frame.empty:
        frame = position_frame.copy()
        if side_col in frame.columns and "pnl" in frame.columns:
            out["long_short_attribution"] = {
                str(k): _safe(v) for k, v in frame.groupby(side_col)["pnl"].sum().to_dict().items()
            }
        if exposure_col in frame.columns:
            out["exposure_decomposition"] = {
                "gross": _safe(frame[exposure_col].abs().sum()),
                "net": _safe(frame[exposure_col].sum()),
            }
        if turnover_col in frame.columns:
            out["turnover_rebalance"] = {"mean_turnover": _safe(frame[turnover_col].mean())}
            out["capacity_proxy"] = _safe(1 / max(float(frame[turnover_col].mean()), 1e-9))
    return out
