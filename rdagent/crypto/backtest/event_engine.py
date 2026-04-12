from __future__ import annotations

from uuid import uuid4

import pandas as pd

from rdagent.crypto.config import CRYPTO_SETTINGS
from rdagent.crypto.contracts import BacktestReport, SignalSpec, utc_now_iso
from rdagent.crypto.utils import ensure_panel_index


class EventExecutionEngine:
    def run(
        self,
        signal_frame: pd.DataFrame,
        trades: pd.DataFrame | None,
        order_book: pd.DataFrame | None,
        signal_spec: SignalSpec,
        strategy_id: str | None = None,
    ) -> BacktestReport:
        if trades is None or trades.empty:
            raise ValueError("Microstructure backtests require trades data and will not be downgraded.")
        if order_book is None or order_book.empty:
            raise ValueError("Microstructure backtests require order-book data and will not be downgraded.")

        signal = ensure_panel_index(signal_frame)
        trades_panel = ensure_panel_index(trades)
        joined = signal.join(trades_panel[["price"]], how="inner")
        joined["event_return"] = joined["price"].groupby(level="symbol").pct_change().shift(-1)
        joined = joined.dropna(subset=["event_return"])
        if joined.empty:
            raise ValueError("No overlapping event data was available for the microstructure backtest.")

        signal_col = signal.columns[0]
        gross = (joined[signal_col] * joined["event_return"]).groupby(level="datetime").mean().fillna(0.0)
        metrics = {
            "rank_ic": float(joined[signal_col].corr(joined["event_return"], method="spearman")),
            "icir": 0.0,
            "fdr_q_value": 1.0,
            "annualized_return_net": float(gross.mean() * 365 * 24 * 60),
            "sharpe": float(gross.mean() / gross.std(ddof=0)) if gross.std(ddof=0) not in (0, None) else 0.0,
            "sortino": 0.0,
            "max_drawdown": float(((1 + gross).cumprod() / (1 + gross).cumprod().cummax() - 1).min()),
            "turnover": 0.0,
            "hit_rate": float((gross > 0).mean()),
            "funding_pnl": 0.0,
            "fee_pnl": 0.0,
            "slippage_pnl": 0.0,
            "capacity_proxy": 0.0,
            "gross_exposure": 0.0,
            "net_exposure": 0.0,
        }
        artifact_path = CRYPTO_SETTINGS.backtest_dir / f"{uuid4().hex}.parquet"
        gross.rename("return").reset_index(names="datetime").to_parquet(artifact_path, index=False)
        return BacktestReport(
            backtest_id=artifact_path.stem,
            strategy_id=strategy_id,
            frequency=signal_spec.frequency,
            signal_spec=signal_spec,
            metrics=metrics,
            artifact_path=str(artifact_path),
            created_at=utc_now_iso(),
        )

