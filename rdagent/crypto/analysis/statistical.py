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


def _stat_card(key: str, label: str, value: Any, *, detail: str = "", tone: str = "neutral", why: str = "") -> dict[str, Any]:
    return {
        "key": key,
        "label": label,
        "value": _safe_float(value) if isinstance(value, (int, float, np.integer, np.floating)) else value,
        "detail": detail,
        "tone": tone,
        "why": why,
    }


def _safe_series_value(clean: pd.Series, fn, default: float | None = None) -> float | None:
    if clean.empty:
        return default
    try:
        return _safe_float(fn(clean))
    except Exception:
        return default


def skew_kurtosis_payload(series: pd.Series | list[float]) -> dict[str, Any]:
    clean = _clean_series(series)
    if clean.empty:
        return {"skewness": None, "kurtosis": None, "status": "insufficient_data"}
    return {
        "skewness": _safe_series_value(clean, lambda s: s.skew()),
        "kurtosis": _safe_series_value(clean, lambda s: s.kurt()),
        "status": "ok",
    }


def jarque_bera_payload(series: pd.Series | list[float]) -> dict[str, Any]:
    clean = _clean_series(series)
    n = len(clean)
    if n < 3:
        return {"statistic": None, "p_value": None, "normal_like": False, "count": n, "status": "insufficient_data"}
    try:
        from scipy.stats import jarque_bera

        statistic, p_value = jarque_bera(clean.to_numpy())
        p_value = float(p_value)
        statistic = float(statistic)
    except Exception:
        skewness = float(clean.skew() or 0.0)
        kurtosis = float(clean.kurt() or 0.0)
        statistic = n / 6.0 * (skewness**2 + 0.25 * (kurtosis**2))
        p_value = _chi2_sf(statistic, 2) or 1.0
    return {
        "statistic": _safe_float(statistic),
        "p_value": _safe_float(p_value),
        "normal_like": bool(p_value >= 0.05),
        "count": n,
        "status": "ok",
    }


def downside_tail_payload(series: pd.Series | list[float], alpha: float = 0.05) -> dict[str, Any]:
    clean = _clean_series(series)
    if clean.empty:
        return {
            "downside_deviation": None,
            "var": None,
            "cvar": None,
            "tail_ratio": None,
            "status": "insufficient_data",
        }
    negatives = clean.where(clean < 0, 0.0)
    downside_deviation = float(np.sqrt(np.mean(np.square(negatives.to_numpy()))))
    var = float(clean.quantile(alpha))
    tail = clean[clean <= var]
    cvar = float(tail.mean()) if not tail.empty else var
    upside = abs(float(clean.quantile(1 - alpha)))
    tail_ratio = None if var == 0 else upside / abs(var)
    return {
        "downside_deviation": _safe_float(downside_deviation),
        "var": _safe_float(var),
        "cvar": _safe_float(cvar),
        "tail_ratio": _safe_float(tail_ratio),
        "status": "ok",
    }


def newey_west_mean_payload(series: pd.Series | list[float], lag: int | None = None) -> dict[str, Any]:
    clean = _clean_series(series)
    n = len(clean)
    if n < 2:
        return {"mean": None, "std_error": None, "t_stat": None, "p_value": None, "lag": 0, "status": "insufficient_data"}
    values = clean.to_numpy(dtype=float)
    mean = float(values.mean())
    centered = values - mean
    lag = max(1, min(int(lag or round(n ** (1 / 4))), n - 1))
    gamma0 = float(np.dot(centered, centered) / n)
    variance = gamma0
    for idx in range(1, lag + 1):
        weight = 1.0 - idx / (lag + 1)
        gamma = float(np.dot(centered[idx:], centered[:-idx]) / n)
        variance += 2 * weight * gamma
    variance = max(variance, 0.0)
    std_error = sqrt(variance / n) if variance > 0 else 0.0
    t_stat = mean / std_error if std_error else 0.0
    p_value = 2 * (1 - NormalDist().cdf(abs(t_stat)))
    return {
        "mean": _safe_float(mean),
        "std_error": _safe_float(std_error),
        "t_stat": _safe_float(t_stat),
        "p_value": _safe_float(p_value),
        "lag": lag,
        "status": "ok",
    }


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
    base = {
        "status": "ok" if not clean.empty else "insufficient_data",
        "reason": None if not clean.empty else "No numeric sample series is available.",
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
        "shape": skew_kurtosis_payload(clean),
        "jarque_bera": jarque_bera_payload(clean),
        "downside_tail": downside_tail_payload(clean),
        "newey_west_mean": newey_west_mean_payload(clean, lag=max_lag),
    }
    base["summary_cards"] = [
        _stat_card("count", "Sample Count", base["count"], tone="neutral", why="Number of usable observations."),
        _stat_card("mean", "Mean", base["confidence_interval"].get("mean"), tone="neutral", why="Average value of the selected sample."),
        _stat_card("std", "Std", _safe_series_value(clean, lambda s: s.std(ddof=1)), tone="neutral", why="Dispersion of the selected sample."),
        _stat_card("skewness", "Skewness", base["shape"].get("skewness"), tone="warn" if abs(base["shape"].get("skewness") or 0) > 0.75 else "success", why="Asymmetry of the distribution."),
        _stat_card("kurtosis", "Kurtosis", base["shape"].get("kurtosis"), tone="warn" if abs(base["shape"].get("kurtosis") or 0) > 1 else "success", why="Tail heaviness relative to normal."),
    ]
    base["diagnostic_cards"] = [
        {
            "key": "ljung_box",
            "label": "Ljung-Box",
            "statistic": base["ljung_box"].get("statistic"),
            "p_value": base["ljung_box"].get("p_value"),
            "status": "autocorrelation detected" if base["ljung_box"].get("significant") else "no strong autocorrelation",
        },
        {
            "key": "adf",
            "label": "ADF",
            "statistic": base["adf"].get("statistic"),
            "p_value": base["adf"].get("p_value"),
            "status": "stationary" if base["adf"].get("stationary") else "unit root not rejected",
        },
        {
            "key": "kpss",
            "label": "KPSS",
            "statistic": base["kpss"].get("statistic"),
            "p_value": base["kpss"].get("p_value"),
            "status": "stationary" if base["kpss"].get("stationary") else "trend or level drift risk",
        },
        {
            "key": "arch",
            "label": "ARCH",
            "statistic": base["arch_effect"].get("statistic"),
            "p_value": base["arch_effect"].get("p_value"),
            "status": "heteroskedasticity detected" if base["arch_effect"].get("effect_detected") else "no strong ARCH effect",
        },
        {
            "key": "jarque_bera",
            "label": "Jarque-Bera",
            "statistic": base["jarque_bera"].get("statistic"),
            "p_value": base["jarque_bera"].get("p_value"),
            "status": "distribution close to normal" if base["jarque_bera"].get("normal_like") else "non-normal tail shape",
        },
        {
            "key": "newey_west",
            "label": "Newey-West",
            "statistic": base["newey_west_mean"].get("t_stat"),
            "p_value": base["newey_west_mean"].get("p_value"),
            "status": "mean appears robust" if (base["newey_west_mean"].get("p_value") or 1) < 0.05 else "mean significance not robust",
        },
    ]
    base["charts"] = [
        {"key": "qq_plot", "title": "QQ Plot", "kind": "qq", "rows": base["qq_plot"].get("points", []), "why": "Check whether the sample deviates from a normal reference line."},
        {"key": "acf", "title": "ACF", "kind": "series", "rows": [{"lag": lag, "value": value} for lag, value in zip(base["acf"].get("lags", []), base["acf"].get("values", []))], "why": "Inspect serial dependence across lags."},
        {"key": "pacf", "title": "PACF", "kind": "series", "rows": [{"lag": lag, "value": value} for lag, value in zip(base["pacf"].get("lags", []), base["pacf"].get("values", []))], "why": "Inspect direct lag dependence after partialing out lower lags."},
        {"key": "tail", "title": "Tail Metrics", "kind": "cards", "rows": [{"label": "VaR", "value": base["downside_tail"].get("var")}, {"label": "CVaR", "value": base["downside_tail"].get("cvar")}, {"label": "Downside Dev", "value": base["downside_tail"].get("downside_deviation")}], "why": "Inspect downside concentration and tail severity."},
    ]
    base["tables"] = {
        "diagnostics": {
            "title": "Diagnostic Summary",
            "columns": ["label", "statistic", "p_value", "status"],
            "rows": base["diagnostic_cards"],
        },
        "tail_metrics": {
            "title": "Tail and Robust Mean Metrics",
            "columns": ["metric", "value"],
            "rows": [
                {"metric": "Downside deviation", "value": base["downside_tail"].get("downside_deviation")},
                {"metric": "VaR 5%", "value": base["downside_tail"].get("var")},
                {"metric": "CVaR 5%", "value": base["downside_tail"].get("cvar")},
                {"metric": "Tail ratio", "value": base["downside_tail"].get("tail_ratio")},
                {"metric": "Newey-West mean", "value": base["newey_west_mean"].get("mean")},
                {"metric": "Newey-West std error", "value": base["newey_west_mean"].get("std_error")},
            ],
        },
    }
    insights: list[str] = []
    warnings: list[str] = []
    next_actions: list[str] = []
    if clean.empty:
        warnings.append("No numeric analysis sample is available for the selected context.")
        next_actions.append("Select a backtest, model run, or execution plan with real metrics or artifacts.")
    else:
        if (base["jarque_bera"].get("normal_like") is False) or abs(base["shape"].get("skewness") or 0) > 1:
            insights.append("Distribution shape is materially non-normal; tail-aware metrics matter more than Gaussian assumptions.")
        if base["ljung_box"].get("significant"):
            warnings.append("Autocorrelation is present; naive t-stats may overstate confidence.")
            next_actions.append("Use robust standard errors or rebalance at a lower effective frequency.")
        if base["arch_effect"].get("effect_detected"):
            warnings.append("Variance appears time-varying; risk should be interpreted under heteroskedasticity.")
            next_actions.append("Check volatility targeting or regime-conditioned sizing rules.")
        if (base["newey_west_mean"].get("p_value") or 1.0) < 0.05:
            insights.append("Mean appears statistically persistent under a Newey-West style robust mean test.")
        else:
            next_actions.append("Do not trust average performance without stronger persistence or more observations.")
    base["insights"] = insights
    base["warnings"] = warnings
    base["next_actions"] = next_actions
    return base
