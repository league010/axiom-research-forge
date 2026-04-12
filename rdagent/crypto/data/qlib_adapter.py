from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from rdagent.crypto.config import CRYPTO_SETTINGS
from rdagent.crypto.data.storage import LocalCryptoDataStore
from rdagent.crypto.utils import cross_sectional_zscore, ensure_datetime, ensure_panel_index, write_json


@dataclass
class CryptoQlibArtifacts:
    provider_uri: Path
    base_dataset_path: Path
    qlib_frequency: str
    market_name: str
    benchmark_symbol: str
    train_start: str
    train_end: str
    valid_start: str
    valid_end: str
    test_start: str
    test_end: str


def _to_naive_timestamp(value: pd.Series | pd.Index) -> pd.Series | pd.Index:
    converted = pd.to_datetime(value, utc=True)
    if isinstance(converted, pd.Series):
        return converted.dt.tz_localize(None)
    return converted.tz_localize(None)


def _format_ts(ts: pd.Timestamp) -> str:
    return pd.Timestamp(ts).strftime("%Y-%m-%d %H:%M:%S")


def _rolling_feature(grouped: pd.core.groupby.SeriesGroupBy, window: int, method: str) -> pd.Series:
    return getattr(grouped.rolling(window=window, min_periods=max(2, window // 4)), method)().reset_index(level=0, drop=True)


def _rolling_zscore(series: pd.Series, symbols: pd.Series, window: int) -> pd.Series:
    grouped = series.groupby(symbols)
    mean = _rolling_feature(grouped, window, "mean")
    std = _rolling_feature(grouped, window, "std").replace(0, np.nan)
    return ((series - mean) / std).replace([np.inf, -np.inf], np.nan)


class CryptoQlibDataAdapter:
    def __init__(self, store: LocalCryptoDataStore | None = None) -> None:
        self.store = store or LocalCryptoDataStore()

    def ensure_ready(self) -> CryptoQlibArtifacts:
        self.store.ensure_sample_market_data()
        bars = ensure_datetime(self.store.load_frame("market_data", "bars_15m"))
        funding = self.store.try_load_frame("market_data", "funding_15m")
        open_interest = self.store.try_load_frame("market_data", "open_interest_15m")
        funding = ensure_datetime(funding) if funding is not None else pd.DataFrame()
        open_interest = ensure_datetime(open_interest) if open_interest is not None else pd.DataFrame()
        benchmark_symbol = self._resolve_benchmark_symbol(bars)

        provider_uri = self._write_provider(bars=bars, funding=funding, open_interest=open_interest)
        base_dataset = self._build_base_dataset(bars=bars, funding=funding, open_interest=open_interest)
        base_dataset_path = CRYPTO_SETTINGS.qlib_dataset_dir / "base_features_df.parquet"
        base_dataset.to_parquet(base_dataset_path)

        split = self._compute_time_split(base_dataset)
        payload = {
            "provider_uri": str(provider_uri),
            "base_dataset_path": str(base_dataset_path),
            "qlib_frequency": CRYPTO_SETTINGS.qlib_frequency,
            "market_name": CRYPTO_SETTINGS.qlib_market_name,
            "benchmark_symbol": benchmark_symbol,
            **split,
        }
        write_json(CRYPTO_SETTINGS.metadata_dir / "crypto_qlib_artifacts.json", payload)
        return CryptoQlibArtifacts(
            provider_uri=provider_uri,
            base_dataset_path=base_dataset_path,
            qlib_frequency=CRYPTO_SETTINGS.qlib_frequency,
            market_name=CRYPTO_SETTINGS.qlib_market_name,
            benchmark_symbol=benchmark_symbol,
            train_start=split["train_start"],
            train_end=split["train_end"],
            valid_start=split["valid_start"],
            valid_end=split["valid_end"],
            test_start=split["test_start"],
            test_end=split["test_end"],
        )

    def _resolve_benchmark_symbol(self, bars: pd.DataFrame) -> str:
        symbols = set(bars["symbol"].dropna().astype(str).unique().tolist())
        configured = CRYPTO_SETTINGS.qlib_benchmark_symbol
        if configured in symbols:
            return configured

        liquidity_rank = (
            bars.groupby("symbol", as_index=True)["quote_volume"]
            .mean()
            .sort_values(ascending=False)
        )
        if liquidity_rank.empty:
            raise ValueError("Crypto Qlib benchmark could not be derived because the bars dataset is empty.")
        return str(liquidity_rank.index[0])

    def build_signal_dataset(self, signal_frames: dict[str, pd.DataFrame]) -> pd.DataFrame:
        frames: list[pd.DataFrame] = []
        for name, frame in signal_frames.items():
            panel = ensure_panel_index(frame)
            column = panel.columns[0]
            signal = cross_sectional_zscore(panel[column]).rename(name).to_frame()
            signal.index = signal.index.set_names(["datetime", "instrument"])
            signal.columns = pd.MultiIndex.from_product([["feature"], [name]])
            frames.append(signal)
        if not frames:
            return pd.DataFrame()
        return pd.concat(frames, axis=1).sort_index()

    def _write_provider(self, bars: pd.DataFrame, funding: pd.DataFrame, open_interest: pd.DataFrame) -> Path:
        provider_dir = CRYPTO_SETTINGS.qlib_provider_dir
        if provider_dir.exists():
            shutil.rmtree(provider_dir)
        (provider_dir / "calendars").mkdir(parents=True, exist_ok=True)
        (provider_dir / "instruments").mkdir(parents=True, exist_ok=True)
        (provider_dir / "features").mkdir(parents=True, exist_ok=True)

        merged = bars.copy()
        merged["datetime"] = _to_naive_timestamp(merged["datetime"])
        merged = merged.sort_values(["datetime", "symbol"]).drop_duplicates(["datetime", "symbol"], keep="last")

        if not funding.empty:
            funding = funding[["datetime", "symbol", "funding_rate"]].copy()
            funding["datetime"] = _to_naive_timestamp(funding["datetime"])
            merged = merged.merge(funding, on=["datetime", "symbol"], how="left")
        else:
            merged["funding_rate"] = np.nan

        if not open_interest.empty:
            open_interest = open_interest[["datetime", "symbol", "open_interest", "oi_value"]].copy()
            open_interest["datetime"] = _to_naive_timestamp(open_interest["datetime"])
            merged = merged.merge(open_interest, on=["datetime", "symbol"], how="left")
        else:
            merged["open_interest"] = np.nan
            merged["oi_value"] = np.nan

        merged["factor"] = 1.0
        merged["change"] = merged.groupby("symbol")["close"].pct_change().fillna(0.0)
        merged["vwap"] = (
            merged["quote_volume"] / merged["volume"].replace(0.0, np.nan)
        ).fillna(merged["close"])

        calendar = pd.Index(sorted(merged["datetime"].unique()))
        next_bar = calendar[-1] + pd.Timedelta(minutes=15)
        future_calendar = calendar.append(pd.Index([next_bar]))
        self._write_calendar(provider_dir / "calendars" / f"{CRYPTO_SETTINGS.qlib_frequency}.txt", calendar)
        self._write_calendar(provider_dir / "calendars" / f"{CRYPTO_SETTINGS.qlib_frequency}_future.txt", future_calendar)
        self._write_calendar(provider_dir / "calendars" / "day.txt", pd.Index(sorted(calendar.normalize().unique())))

        instruments = sorted(merged["symbol"].unique().tolist())
        ranges = (
            merged.groupby("symbol")["datetime"]
            .agg(["min", "max"])
            .rename(columns={"min": "start_datetime", "max": "end_datetime"})
            .reset_index()
        )
        self._write_instruments(provider_dir / "instruments" / "all.txt", ranges)
        self._write_instruments(provider_dir / "instruments" / f"{CRYPTO_SETTINGS.qlib_market_name}.txt", ranges)

        fields = [
            "open",
            "high",
            "low",
            "close",
            "volume",
            "quote_volume",
            "trades",
            "factor",
            "change",
            "vwap",
            "funding_rate",
            "open_interest",
            "oi_value",
        ]
        for symbol in instruments:
            symbol_frame = merged[merged["symbol"] == symbol].set_index("datetime").reindex(calendar)
            feature_dir = provider_dir / "features" / symbol.lower()
            feature_dir.mkdir(parents=True, exist_ok=True)
            for field in fields:
                values = symbol_frame[field].astype(np.float32).to_numpy()
                self._write_feature(feature_dir / f"{field}.{CRYPTO_SETTINGS.qlib_frequency}.bin", values)
        return provider_dir

    def _build_base_dataset(self, bars: pd.DataFrame, funding: pd.DataFrame, open_interest: pd.DataFrame) -> pd.DataFrame:
        merged = bars.copy()
        merged["datetime"] = _to_naive_timestamp(merged["datetime"])
        merged = merged.sort_values(["symbol", "datetime"]).drop_duplicates(["datetime", "symbol"], keep="last")

        if not funding.empty:
            funding = funding[["datetime", "symbol", "funding_rate"]].copy()
            funding["datetime"] = _to_naive_timestamp(funding["datetime"])
            merged = merged.merge(funding, on=["datetime", "symbol"], how="left")
        else:
            merged["funding_rate"] = 0.0

        if not open_interest.empty:
            open_interest = open_interest[["datetime", "symbol", "open_interest", "oi_value"]].copy()
            open_interest["datetime"] = _to_naive_timestamp(open_interest["datetime"])
            merged = merged.merge(open_interest, on=["datetime", "symbol"], how="left")
        else:
            merged["open_interest"] = np.nan
            merged["oi_value"] = np.nan

        merged["funding_rate"] = merged["funding_rate"].fillna(0.0)
        merged["open_interest"] = merged.groupby("symbol")["open_interest"].ffill()
        merged["oi_value"] = merged.groupby("symbol")["oi_value"].ffill()

        symbol_index = merged["symbol"]
        grouped_close = merged.groupby("symbol")["close"]
        grouped_high = merged.groupby("symbol")["high"]
        grouped_low = merged.groupby("symbol")["low"]
        grouped_quote_volume = merged.groupby("symbol")["quote_volume"]
        grouped_volume = merged.groupby("symbol")["volume"]
        grouped_oi = merged.groupby("symbol")["open_interest"]
        grouped_funding = merged.groupby("symbol")["funding_rate"]

        ret_1 = grouped_close.pct_change()
        ret_4 = grouped_close.pct_change(4)
        ret_16 = grouped_close.pct_change(16)
        vol_1h = _rolling_feature(ret_1.groupby(symbol_index), 4, "std")
        vol_1d = _rolling_feature(ret_1.groupby(symbol_index), 96, "std")
        range_1h = (
            _rolling_feature(grouped_high, 4, "max") - _rolling_feature(grouped_low, 4, "min")
        ) / merged["close"].replace(0.0, np.nan)
        range_4h = (
            _rolling_feature(grouped_high, 16, "max") - _rolling_feature(grouped_low, 16, "min")
        ) / merged["close"].replace(0.0, np.nan)
        day_high = _rolling_feature(grouped_high, 96, "max")
        day_low = _rolling_feature(grouped_low, 96, "min")
        rolling_vwap_1h = _rolling_feature(grouped_quote_volume, 4, "sum") / _rolling_feature(grouped_volume, 4, "sum").replace(0.0, np.nan)
        quote_volume_log = np.log1p(merged["quote_volume"])
        trades_log = np.log1p(merged["trades"])
        oi_delta_1d = grouped_oi.pct_change(96)
        oi_z_7d = _rolling_zscore(merged["open_interest"], symbol_index, 96 * 7)
        funding_change = grouped_funding.diff(4)
        liquidity_mean = _rolling_feature(quote_volume_log.groupby(symbol_index), 96, "mean")
        liquidity_std = _rolling_feature(quote_volume_log.groupby(symbol_index), 96, "std").replace(0.0, np.nan)
        prior_day_high = day_high.groupby(symbol_index).shift(1)
        prior_day_low = day_low.groupby(symbol_index).shift(1)

        feature_frame = pd.DataFrame(
            {
                "RET_1": ret_1,
                "RET_4": ret_4,
                "RET_16": ret_16,
                "MOM_1H": ret_4 / vol_1h.replace(0.0, np.nan),
                "MOM_4H": ret_16 / vol_1d.replace(0.0, np.nan),
                "REV_1H": -ret_4,
                "REV_4H": -ret_16,
                "VOL_1H": vol_1h,
                "VOL_1D": vol_1d,
                "RANGE_1H": range_1h,
                "RANGE_4H": range_4h,
                "VOLUME_Z_1D": _rolling_zscore(quote_volume_log, symbol_index, 96),
                "TRADES_Z_1D": _rolling_zscore(trades_log, symbol_index, 96),
                "VWAP_DEV_1H": merged["close"] / rolling_vwap_1h - 1.0,
                "OI_DELTA_1D": oi_delta_1d,
                "OI_Z_7D": oi_z_7d,
                "FUNDING_CARRY": merged["funding_rate"],
                "FUNDING_CHANGE": funding_change,
                "VOL_OI_MIX": ret_1 * oi_delta_1d,
                "BREAKOUT_1D": (merged["close"] - prior_day_high) / (prior_day_high - prior_day_low).replace(0.0, np.nan),
                "LIQUIDITY_STABILITY": liquidity_mean / liquidity_std,
            }
        ).replace([np.inf, -np.inf], np.nan)

        label = grouped_close.pct_change().shift(-1).rename("LABEL0")
        index = pd.MultiIndex.from_arrays(
            [merged["datetime"], merged["symbol"]],
            names=["datetime", "instrument"],
        )
        feature_frame.index = index
        label_frame = label.to_frame()
        label_frame.index = index
        feature_frame.columns = pd.MultiIndex.from_product([["feature"], feature_frame.columns])
        label_frame.columns = pd.MultiIndex.from_product([["label"], label_frame.columns])
        dataset = pd.concat([feature_frame, label_frame], axis=1).sort_index()
        return dataset

    def _compute_time_split(self, dataset: pd.DataFrame) -> dict[str, str]:
        datetimes = sorted(dataset.index.get_level_values("datetime").unique())
        if len(datetimes) < 6:
            raise ValueError("Crypto Qlib dataset is too short to derive train/valid/test splits.")

        train_end_idx = max(1, int(len(datetimes) * 0.6) - 1)
        valid_end_idx = max(train_end_idx + 1, int(len(datetimes) * 0.8) - 1)
        valid_end_idx = min(valid_end_idx, len(datetimes) - 2)
        split = {
            "train_start": _format_ts(datetimes[0]),
            "train_end": _format_ts(datetimes[train_end_idx]),
            "valid_start": _format_ts(datetimes[train_end_idx + 1]),
            "valid_end": _format_ts(datetimes[valid_end_idx]),
            "test_start": _format_ts(datetimes[valid_end_idx + 1]),
            "test_end": _format_ts(datetimes[-1]),
        }
        return split

    def _write_calendar(self, path: Path, calendar: pd.Index) -> None:
        lines = pd.Index(calendar).map(_format_ts).tolist()
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def _write_instruments(self, path: Path, ranges: pd.DataFrame) -> None:
        lines = [
            "\t".join(
                [
                    str(row.symbol),
                    _format_ts(pd.Timestamp(row.start_datetime)),
                    _format_ts(pd.Timestamp(row.end_datetime)),
                ]
            )
            for row in ranges.itertuples(index=False)
        ]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def _write_feature(self, path: Path, values: np.ndarray) -> None:
        data = np.hstack(([0.0], values.astype(np.float32, copy=False))).astype("<f")
        data.tofile(path)
