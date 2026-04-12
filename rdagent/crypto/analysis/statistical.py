from __future__ import annotations

from math import sqrt
from statistics import NormalDist
from typing import Any

import numpy as np
import pandas as pd


def _clean_series(series: pd.Series | list[float] | tuple[float, ...]) -> pd.Series:
    clean = pd.Series(series, dtype="float64").replace([np.inf, -np.inf], np.nan).dropna()
    return clean.reset_index(drop=True)


def _safe_float(value: Any) -> float | None:
    try:
        value = float(value)
    except Exception:
        return None
    if np.isnan(value) or np.isinf(value):
        return None
    return round(value, 10)


def _chi2_sf(value: float, df: int) -> float | None:
    if df <= 0:
        return None
    try:
        from scipy.stats import chi2

        return float(chi2.sf(value, df))
    except Exception:
        if value < 0:
            return 1.0
        # Wilson-Hilferty approximation for chi-square survival probability.
        z = ((value / df) ** (1 / 3) - (1 - 2 / (9 * df))) / sqrt(2 / (9 * df))
        return float(1 - NormalDist().cdf(z))


def qq_plot_payload(series: pd.Series | list[float], distribution: str = "normal") -> dict[str, Any]:
    clean = _clean_series(series).sort_values().reset_index(drop=True)
    n = len(clean)
    if n == 0:
        return {"distribution": distribution, "points": [], "count": 0, "status": "insufficient_data"}
    if distribution != "normal":
        raise ValueError("Only normal QQ plot is supported.")
    mean = float(clean.mean())
    std = float(clean.std(ddof=1)) if n > 1 else 0.0
    std = std or 1.0
    normal = NormalDist()
    points = []
    for idx, value in enumerate(clean, start=1):
        p = (idx - 0.5) / n
        theoretical = mean + std * normal.inv_cdf(p)
        points.append({"theoretical": _safe_float(theoretical), "sample": _safe_float(value)})
    return {"distribution": distribution, "points": points, "count": n, "status": "ok"}


def acf_payload(series: pd.Series | list[float], max_lag: int = 40) -> dict[str, Any]:
    clean = _clean_series(series)
    n = len(clean)
    if n == 0:
        return {"lags": [], "values": [], "count": 0, "status": "insufficient_data"}
    centered = clean - clean.mean()
    denom = float(np.dot(centered, centered))
    max_lag = max(0, min(int(max_lag), n - 1))
    values = []
    for lag in range(max_lag + 1):
        if lag == 0:
            values.append(1.0)
        elif denom == 0:
            values.append(0.0)
        else:
            values.append(float(np.dot(centered[:-lag], centered[lag:]) / denom))
    return {"lags": list(range(max_lag + 1)), "values": [_safe_float(v) for v in values], "count": n, "status": "ok"}


def _pacf_yw(clean: pd.Series, max_lag: int) -> list[float]:
    acf = acf_payload(clean, max_lag=max_lag)["values"]
    pacf = [1.0]
    for lag in range(1, max_lag + 1):
        matrix = np.empty((lag, lag), dtype=float)
        rhs = np.empty(lag, dtype=float)
        for row in range(lag):
            rhs[row] = acf[row + 1] or 0.0
            for col in range(lag):
                matrix[row, col] = acf[abs(row - col)] or 0.0
        try:
            coeffs = np.linalg.solve(matrix, rhs)
            pacf.append(float(coeffs[-1]))
        except np.linalg.LinAlgError:
            pacf.append(0.0)
    return pacf


def pacf_payload(series: pd.Series | list[float], max_lag: int = 40) -> dict[str, Any]:
    clean = _clean_series(series)
    n = len(clean)
    if n == 0:
        return {"lags": [], "values": [], "count": 0, "status": "insufficient_data"}
    max_lag = max(0, min(int(max_lag), n - 1))
    try:
        from statsmodels.tsa.stattools import pacf

        values = pacf(clean.to_numpy(), nlags=max_lag, method="yw").tolist()
    except Exception:
        values = _pacf_yw(clean, max_lag)
    return {"lags": list(range(max_lag + 1)), "values": [_safe_float(v) for v in values], "count": n, "status": "ok"}


def confidence_interval_payload(series: pd.Series | list[float], confidence: float = 0.95) -> dict[str, Any]:
    clean = _clean_series(series)
    n = len(clean)
    if n == 0:
        return {"mean": None, "lower": None, "upper": None, "confidence": confidence, "count": 0, "status": "insufficient_data"}
    mean = float(clean.mean())
    if n == 1:
        return {"mean": _safe_float(mean), "lower": _safe_float(mean), "upper": _safe_float(mean), "confidence": confidence, "count": n, "status": "ok"}
    std = float(clean.std(ddof=1))
    z = NormalDist().inv_cdf(0.5 + confidence / 2)
    half_width = z * std / np.sqrt(n)
    return {"mean": _safe_float(mean), "lower": _safe_float(mean - half_width), "upper": _safe_float(mean + half_width), "confidence": confidence, "count": n, "status": "ok"}


def ttest_payload(series: pd.Series | list[float], null_mean: float = 0.0) -> dict[str, Any]:
    clean = _clean_series(series)
    n = len(clean)
    if n < 2:
        return {"t_stat": None, "p_value": None, "significant": False, "count": n, "status": "insufficient_data"}
    mean = float(clean.mean())
    std = float(clean.std(ddof=1))
    if std == 0:
        t_stat = 0.0 if mean == null_mean else np.inf
        p_value = 1.0 if mean == null_mean else 0.0
    else:
        t_stat = (mean - null_mean) / (std / np.sqrt(n))
        try:
            from scipy import stats

            p_value = float(stats.ttest_1samp(clean.to_numpy(), popmean=null_mean, nan_policy="omit").pvalue)
        except Exception:
            normal = NormalDist()
            p_value = 2 * (1 - normal.cdf(abs(float(t_stat))))
    return {"t_stat": _safe_float(t_stat), "p_value": _safe_float(p_value), "significant": bool(p_value < 0.05), "count": n, "status": "ok"}


def significance_summary(series: pd.Series | list[float]) -> dict[str, Any]:
    ttest = ttest_payload(series)
    ci = confidence_interval_payload(series)
    return {
        "label": "significant" if ttest.get("significant") else "not_significant",
        "p_value": ttest.get("p_value"),
        "t_stat": ttest.get("t_stat"),
        "confidence_interval": ci,
        "status": "ok" if ttest.get("status") == "ok" else "insufficient_data",
    }


def ljung_box_payload(series: pd.Series | list[float], max_lag: int = 20) -> dict[str, Any]:
    clean = _clean_series(series)
    n = len(clean)
    if n < 4:
        return {"lag": 0, "statistic": None, "p_value": None, "significant": False, "count": n, "status": "insufficient_data"}
    lag = max(1, min(int(max_lag), n - 1))
    acf = acf_payload(clean, max_lag=lag)
    q_stat = 0.0
    for idx, rho in enumerate(acf.get("values", [])[1 : lag + 1], start=1):
        if rho is None or n - idx <= 0:
            continue
        q_stat += (float(rho) ** 2) / (n - idx)
    q_stat *= n * (n + 2)
    p_value = _chi2_sf(q_stat, lag)
    significant = bool(p_value is not None and p_value < 0.05)
    return {
        "lag": lag,
        "statistic": _safe_float(q_stat),
        "p_value": _safe_float(p_value),
        "significant": significant,
        "count": n,
        "status": "ok",
    }


def adf_payload(series: pd.Series | list[float]) -> dict[str, Any]:
    clean = _clean_series(series)
    n = len(clean)
    if n < 4:
        return {
            "statistic": None,
            "p_value": None,
            "used_lag": 0,
            "critical_values": {},
            "stationary": False,
            "count": n,
            "status": "insufficient_data",
        }
    try:
        from statsmodels.tsa.stattools import adfuller

        statistic, p_value, used_lag, _, critical_values, *_ = adfuller(clean.to_numpy(), autolag="AIC")
        return {
            "statistic": _safe_float(statistic),
            "p_value": _safe_float(p_value),
            "used_lag": int(used_lag),
            "critical_values": {key: _safe_float(value) for key, value in critical_values.items()},
            "stationary": bool(p_value < 0.05),
            "count": n,
            "status": "ok",
        }
    except Exception:
        y = clean.to_numpy()
        dy = np.diff(y)
        lagged = y[:-1]
        X = np.column_stack([np.ones(len(lagged)), lagged])
        try:
            coeffs, _, _, _ = np.linalg.lstsq(X, dy, rcond=None)
            residual = dy - X @ coeffs
            dof = max(1, len(dy) - X.shape[1])
            sigma2 = float(np.dot(residual, residual) / dof)
            cov = sigma2 * np.linalg.inv(X.T @ X)
            se = float(np.sqrt(max(cov[1, 1], 1e-12)))
            statistic = float(coeffs[1] / se) if se else 0.0
        except Exception:
            statistic = 0.0
        p_value = float(2 * (1 - NormalDist().cdf(abs(statistic))))
        return {
            "statistic": _safe_float(statistic),
            "p_value": _safe_float(p_value),
            "used_lag": 1,
            "critical_values": {},
            "stationary": bool(statistic < 0 and p_value < 0.05),
            "count": n,
            "status": "ok",
        }


def kpss_payload(series: pd.Series | list[float], regression: str = "c") -> dict[str, Any]:
    clean = _clean_series(series)
    n = len(clean)
    if n < 4:
        return {
            "statistic": None,
            "p_value": None,
            "used_lag": 0,
            "critical_values": {},
            "stationary": False,
            "count": n,
            "status": "insufficient_data",
        }
    try:
        from statsmodels.tsa.stattools import kpss

        statistic, p_value, used_lag, critical_values = kpss(clean.to_numpy(), regression=regression, nlags="auto")
        return {
            "statistic": _safe_float(statistic),
            "p_value": _safe_float(p_value),
            "used_lag": int(used_lag),
            "critical_values": {key: _safe_float(value) for key, value in critical_values.items()},
            "stationary": bool(p_value is not None and p_value >= 0.05),
            "count": n,
            "status": "ok",
        }
    except Exception:
        centered = clean - clean.mean()
        cumulative = centered.cumsum()
        eta = float(np.sum(cumulative**2) / (n**2))
        s2 = float(np.sum(centered**2) / max(n, 1)) or 1.0
        statistic = eta / s2
        stationary = statistic < 0.463
        p_value = 0.1 if stationary else 0.01
        return {
            "statistic": _safe_float(statistic),
            "p_value": _safe_float(p_value),
            "used_lag": min(8, n - 1),
            "critical_values": {"10%": 0.347, "5%": 0.463, "1%": 0.739},
            "stationary": stationary,
            "count": n,
            "status": "ok",
        }


def arch_effect_payload(series: pd.Series | list[float], nlags: int = 10) -> dict[str, Any]:
    clean = _clean_series(series)
    n = len(clean)
    if n < 6:
        return {"statistic": None, "p_value": None, "nlags": 0, "effect_detected": False, "count": n, "status": "insufficient_data"}
    lag = max(1, min(int(nlags), n - 1))
    try:
        from statsmodels.stats.diagnostic import het_arch

        lm_stat, lm_pvalue, _, _ = het_arch(clean.to_numpy(), nlags=lag)
        return {
            "statistic": _safe_float(lm_stat),
            "p_value": _safe_float(lm_pvalue),
            "nlags": lag,
            "effect_detected": bool(lm_pvalue < 0.05),
            "count": n,
            "status": "ok",
        }
    except Exception:
        squared = ((clean - clean.mean()) ** 2).tolist()
        lb = ljung_box_payload(squared, max_lag=lag)
        p_value = lb.get("p_value")
        return {
            "statistic": lb.get("statistic"),
            "p_value": p_value,
            "nlags": lag,
            "effect_detected": bool(p_value is not None and p_value < 0.05),
            "count": n,
            "status": "ok" if lb.get("status") == "ok" else "insufficient_data",
        }


def statistical_diagnostics(series: pd.Series | list[float], *, max_lag: int = 40, confidence: float = 0.95) -> dict[str, Any]:
    clean = _clean_series(series)
    if clean.empty:
        return {
            "status": "insufficient_data",
            "reason": "No numeric sample series is available.",
            "qq_plot": qq_plot_payload(clean),
            "acf": acf_payload(clean),
            "pacf": pacf_payload(clean),
            "confidence_interval": confidence_interval_payload(clean, confidence),
            "ttest": ttest_payload(clean),
            "ljung_box": ljung_box_payload(clean),
            "adf": adf_payload(clean),
            "kpss": kpss_payload(clean),
            "arch_effect": arch_effect_payload(clean),
        }
    return {
        "status": "ok",
        "count": int(len(clean)),
        "qq_plot": qq_plot_payload(clean),
        "acf": acf_payload(clean, max_lag=max_lag),
        "pacf": pacf_payload(clean, max_lag=max_lag),
        "confidence_interval": confidence_interval_payload(clean, confidence),
        "ttest": ttest_payload(clean),
        "ljung_box": ljung_box_payload(clean, max_lag=max_lag),
        "adf": adf_payload(clean),
        "kpss": kpss_payload(clean),
        "arch_effect": arch_effect_payload(clean, nlags=max_lag),
        "significance": significance_summary(clean),
    }
