from __future__ import annotations

from dataclasses import asdict
from uuid import uuid4

import numpy as np
import pandas as pd

from rdagent.crypto.config import CRYPTO_SETTINGS
from rdagent.crypto.contracts import BacktestReport, SignalSpec, utc_now_iso
from rdagent.crypto.utils import (
    annualization_factor,
    benjamini_hochberg,
    cross_sectional_zscore,
    ensure_panel_index,
    normal_tail_pvalue,
)


class BarPortfolioEngine:
    def __init__(
        self,
        maker_fee_bps: float | None = None,
        taker_fee_bps: float | None = None,
        slippage_bps: float | None = None,
        initial_capital: float | None = None,
    ) -> None:
        self.maker_fee_bps = maker_fee_bps if maker_fee_bps is not None else CRYPTO_SETTINGS.maker_fee_bps
        self.taker_fee_bps = taker_fee_bps if taker_fee_bps is not None else CRYPTO_SETTINGS.taker_fee_bps
        self.slippage_bps = slippage_bps if slippage_bps is not None else CRYPTO_SETTINGS.default_slippage_bps
        self.initial_capital = (
            initial_capital if initial_capital is not None else CRYPTO_SETTINGS.default_initial_capital
        )

    def _prepare_signal(self, signal_frame: pd.DataFrame) -> pd.Series:
        panel = ensure_panel_index(signal_frame)
        if len(panel.columns) == 1:
            signal = panel.iloc[:, 0]
        else:
            signal = panel.mean(axis=1)
        return signal.astype(float).rename("signal")

    def _build_weights(self, signal: pd.Series, portfolio_mode: str) -> pd.Series:
        signal = cross_sectional_zscore(signal)

        def _per_timestamp_weights(series: pd.Series) -> pd.Series:
            if series.empty:
                return series
            if portfolio_mode == "long_only":
                ranks = series.rank(pct=True)
                weights = series.where(ranks >= 0.8, 0.0).clip(lower=0.0)
                scale = weights.abs().sum()
                return weights / scale if scale > 0 else weights

            demeaned = series - series.mean()
            scale = demeaned.abs().sum()
            return demeaned / scale if scale > 0 else demeaned

        return signal.groupby(level="datetime", group_keys=False).apply(_per_timestamp_weights).rename("weight")

    def _window_metrics(
        self,
        returns: pd.Series,
        turnover: pd.Series,
        ic_series: pd.Series,
        gross_exposure: pd.Series,
        net_exposure: pd.Series,
        funding_pnl: pd.Series,
        fee_pnl: pd.Series,
        slippage_pnl: pd.Series,
        adv_series: pd.Series,
        frequency: str,
    ) -> dict[str, float]:
        periods = annualization_factor(frequency)
        clean_returns = returns.fillna(0.0)
        mean_return = clean_returns.mean()
        std_return = clean_returns.std(ddof=0)
        downside_std = clean_returns.where(clean_returns < 0, 0.0).std(ddof=0)
        equity_curve = (1.0 + clean_returns).cumprod()
        drawdown = equity_curve / equity_curve.cummax() - 1.0

        ic_mean = ic_series.mean()
        ic_std = ic_series.std(ddof=0)
        ic_z = 0.0 if ic_std == 0 or np.isnan(ic_std) else float(ic_mean / ic_std * np.sqrt(max(len(ic_series), 1)))
        ic_p = normal_tail_pvalue(ic_z) if len(ic_series) > 1 else 1.0
        ic_fdr = benjamini_hochberg([ic_p])[0]

        capacity_proxy = float(adv_series.median()) if not adv_series.empty else 0.0

        return {
            "rank_ic": float(ic_mean) if not np.isnan(ic_mean) else 0.0,
            "icir": 0.0 if ic_std == 0 or np.isnan(ic_std) else float(ic_mean / ic_std),
            "fdr_q_value": float(ic_fdr),
            "annualized_return_net": float(mean_return * periods),
            "sharpe": 0.0 if std_return == 0 or np.isnan(std_return) else float(np.sqrt(periods) * mean_return / std_return),
            "sortino": 0.0
            if downside_std == 0 or np.isnan(downside_std)
            else float(np.sqrt(periods) * mean_return / downside_std),
            "max_drawdown": float(drawdown.min()) if not drawdown.empty else 0.0,
            "turnover": float(turnover.mean()) if not turnover.empty else 0.0,
            "hit_rate": float((clean_returns > 0).mean()) if not clean_returns.empty else 0.0,
            "funding_pnl": float(funding_pnl.sum()),
            "fee_pnl": float(fee_pnl.sum()),
            "slippage_pnl": float(slippage_pnl.sum()),
            "capacity_proxy": capacity_proxy,
            "gross_exposure": float(gross_exposure.mean()) if not gross_exposure.empty else 0.0,
            "net_exposure": float(net_exposure.mean()) if not net_exposure.empty else 0.0,
        }

    def run(
        self,
        signal_frame: pd.DataFrame,
        bars: pd.DataFrame,
        signal_spec: SignalSpec,
        funding: pd.DataFrame | None = None,
        open_interest: pd.DataFrame | None = None,
        strategy_id: str | None = None,
    ) -> BacktestReport:
        bars_panel = ensure_panel_index(bars)
        signal = self._prepare_signal(signal_frame)
        panel = bars_panel.join(signal, how="inner")

        forward_return = panel["close"].groupby(level="symbol").pct_change().shift(-1).rename("forward_return")
        panel = panel.join(forward_return).dropna(subset=["signal", "forward_return"])
        if panel.empty:
            raise ValueError("No overlapping bar and signal data was available for backtesting.")

        panel["weight"] = self._build_weights(panel["signal"], signal_spec.portfolio_mode)
        ic_series = panel.groupby(level="datetime").apply(
            lambda group: group["signal"].corr(group["forward_return"], method="spearman")
        )
        ic_series = ic_series.replace([np.inf, -np.inf], np.nan).dropna()

        gross_exposure = panel["weight"].groupby(level="datetime").apply(lambda values: float(values.abs().sum()))
        net_exposure = panel["weight"].groupby(level="datetime").sum()
        weights_wide = panel["weight"].unstack(fill_value=0.0)
        turnover = weights_wide.diff().abs().sum(axis=1).fillna(weights_wide.abs().sum(axis=1))
        fee_pnl = -(turnover * (self.taker_fee_bps / 10000.0))
        slippage_pnl = -(turnover * (self.slippage_bps / 10000.0))

        funding_pnl = pd.Series(0.0, index=gross_exposure.index)
        if funding is not None and not funding.empty:
            funding_panel = ensure_panel_index(funding)
            funding_col = "funding_rate" if "funding_rate" in funding_panel.columns else funding_panel.columns[0]
            funding_panel = funding_panel[[funding_col]].rename(columns={funding_col: "funding_rate"})
            panel = panel.join(funding_panel, how="left")
            funding_pnl = (
                (-panel["weight"] * panel["funding_rate"].fillna(0.0)).groupby(level="datetime").sum().reindex(gross_exposure.index, fill_value=0.0)
            )

        gross_returns = (panel["weight"] * panel["forward_return"]).groupby(level="datetime").sum()
        net_returns = gross_returns.add(funding_pnl, fill_value=0.0).add(fee_pnl, fill_value=0.0).add(
            slippage_pnl, fill_value=0.0
        )

        adv_series = panel.groupby(level="datetime")["quote_volume"].sum() if "quote_volume" in panel.columns else pd.Series(dtype=float)
        overall_metrics = self._window_metrics(
            returns=net_returns,
            turnover=turnover,
            ic_series=ic_series,
            gross_exposure=gross_exposure,
            net_exposure=net_exposure,
            funding_pnl=funding_pnl,
            fee_pnl=fee_pnl,
            slippage_pnl=slippage_pnl,
            adv_series=adv_series,
            frequency=signal_spec.frequency,
        )

        times = net_returns.index.sort_values()
        splits = np.array_split(times, 3) if len(times) >= 3 else [times]
        windows: list[dict] = []
        names = ["train", "validation", "test"]
        for idx, window in enumerate(splits):
            if len(window) == 0:
                continue
            window_returns = net_returns.loc[window]
            windows.append(
                {
                    "name": names[idx] if idx < len(names) else f"window_{idx + 1}",
                    "start": str(window.min()),
                    "end": str(window.max()),
                    "metrics": self._window_metrics(
                        returns=window_returns,
                        turnover=turnover.loc[window],
                        ic_series=ic_series.loc[ic_series.index.isin(window)],
                        gross_exposure=gross_exposure.loc[window],
                        net_exposure=net_exposure.loc[window],
                        funding_pnl=funding_pnl.loc[window],
                        fee_pnl=fee_pnl.loc[window],
                        slippage_pnl=slippage_pnl.loc[window],
                        adv_series=adv_series.loc[window] if not adv_series.empty else pd.Series(dtype=float),
                        frequency=signal_spec.frequency,
                    ),
                }
            )

        artifact = pd.DataFrame(
            {
                "return": net_returns,
                "gross_return": gross_returns.reindex(net_returns.index),
                "turnover": turnover.reindex(net_returns.index),
                "gross_exposure": gross_exposure.reindex(net_returns.index),
                "net_exposure": net_exposure.reindex(net_returns.index),
                "funding_pnl": funding_pnl.reindex(net_returns.index),
                "fee_pnl": fee_pnl.reindex(net_returns.index),
                "slippage_pnl": slippage_pnl.reindex(net_returns.index),
            }
        ).reset_index(names="datetime")
        artifact_path = CRYPTO_SETTINGS.backtest_dir / f"{uuid4().hex}.parquet"
        artifact.to_parquet(artifact_path, index=False)

        return BacktestReport(
            backtest_id=artifact_path.stem,
            strategy_id=strategy_id,
            frequency=signal_spec.frequency,
            signal_spec=signal_spec,
            metrics=overall_metrics,
            artifact_path=str(artifact_path),
            windows=windows,
            created_at=utc_now_iso(),
        )

