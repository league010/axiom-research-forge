from __future__ import annotations

import pandas as pd

from rdagent.crypto.config import CRYPTO_SETTINGS


def build_top_universe(
    bars: pd.DataFrame,
    exchange_info: dict | None = None,
    as_of: str | pd.Timestamp | None = None,
    top_n: int | None = None,
) -> list[str]:
    top_n = top_n or CRYPTO_SETTINGS.universe_top_n
    frame = bars.copy()
    frame["datetime"] = pd.to_datetime(frame["datetime"], utc=True)
    if as_of is not None:
        as_of_ts = pd.Timestamp(as_of)
        as_of_ts = as_of_ts.tz_localize("UTC") if as_of_ts.tzinfo is None else as_of_ts.tz_convert("UTC")
        frame = frame[frame["datetime"] <= as_of_ts]
    lookback_start = frame["datetime"].max() - pd.Timedelta(days=CRYPTO_SETTINGS.adv_lookback_days)
    frame = frame[frame["datetime"] >= lookback_start]

    liquidity = (
        frame.groupby("symbol")
        .agg(
            adv=("quote_volume", "mean"),
            stability=("quote_volume", lambda values: float((values > 0).mean())),
            listing_days=("datetime", lambda values: (values.max() - values.min()).days + 1),
        )
        .reset_index()
    )
    liquidity = liquidity[liquidity["listing_days"] >= CRYPTO_SETTINGS.min_listing_days]
    liquidity = liquidity[liquidity["stability"] >= 0.95]

    if exchange_info:
        tradable = {
            symbol_info["symbol"]
            for symbol_info in exchange_info.get("symbols", [])
            if symbol_info.get("contractType") == "PERPETUAL"
            and symbol_info.get("quoteAsset") == "USDT"
            and symbol_info.get("status") == "TRADING"
        }
        liquidity = liquidity[liquidity["symbol"].isin(tradable)]

    liquidity = liquidity.sort_values(["adv", "stability"], ascending=[False, False]).head(top_n)
    return liquidity["symbol"].tolist()


def build_daily_reconstitution(bars: pd.DataFrame, exchange_info: dict | None = None) -> pd.DataFrame:
    frame = bars.copy()
    frame["datetime"] = pd.to_datetime(frame["datetime"], utc=True)
    dates = sorted(frame["datetime"].dt.floor("D").unique())
    records: list[dict] = []
    for date in dates:
        symbols = build_top_universe(frame, exchange_info=exchange_info, as_of=date)
        records.append({"date": pd.Timestamp(date).isoformat(), "symbols": symbols})
    return pd.DataFrame.from_records(records)
