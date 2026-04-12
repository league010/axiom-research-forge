from __future__ import annotations

import os
import shutil
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

import numpy as np
import pandas as pd

from rdagent.crypto.config import CRYPTO_SETTINGS
from rdagent.crypto.utils import read_json, write_json


class LocalCryptoDataStore:
    def __init__(self, base_dir: Path | None = None) -> None:
        self.base_dir = base_dir or CRYPTO_SETTINGS.base_dir
        CRYPTO_SETTINGS.ensure_directories()

    def _frame_path(self, category: str, name: str) -> Path:
        return self.base_dir / category / f"{name}.parquet"

    def _meta_path(self, name: str) -> Path:
        return CRYPTO_SETTINGS.metadata_dir / f"{name}.json"

    def _load_dataset(self, dataset_id: str | None) -> dict | None:
        if not dataset_id:
            return None
        for dataset in read_json(CRYPTO_SETTINGS.metadata_dir / "datasets.json", []):
            if str(dataset.get("dataset_id")) == str(dataset_id):
                return dataset
        return None

    def save_frame(self, category: str, name: str, frame: pd.DataFrame) -> Path:
        path = self._frame_path(category, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        frame.to_parquet(path, index=False)
        return path

    def load_frame(self, category: str, name: str) -> pd.DataFrame:
        path = self._frame_path(category, name)
        if not path.exists():
            raise FileNotFoundError(path)
        return pd.read_parquet(path)

    def try_load_frame(self, category: str, name: str) -> pd.DataFrame | None:
        path = self._frame_path(category, name)
        if not path.exists():
            return None
        return pd.read_parquet(path)

    def save_metadata(self, name: str, payload: dict) -> Path:
        path = self._meta_path(name)
        write_json(path, payload)
        return path

    def load_metadata(self, name: str, default: dict | list | None = None):
        return read_json(self._meta_path(name), default if default is not None else {})

    def ensure_sample_market_data(self, periods: int = 24 * 14 * 4, symbols: int = 12) -> None:
        bars = self.try_load_frame("market_data", "bars_15m")
        if bars is not None and not bars.empty:
            return

        rng = np.random.default_rng(7)
        datetimes = pd.date_range(end=pd.Timestamp.utcnow().floor("15min"), periods=periods, freq="15min", tz="UTC")
        symbol_names = [f"COIN{i}USDT" for i in range(1, symbols + 1)]
        records: list[dict] = []
        funding_records: list[dict] = []
        oi_records: list[dict] = []

        for idx, symbol in enumerate(symbol_names, start=1):
            base_price = 20 + idx * 3
            ret_noise = rng.normal(0, 0.004 + idx * 0.00005, size=len(datetimes))
            drift = np.sin(np.linspace(0, 12, len(datetimes))) * 0.0003
            close = base_price * np.exp(np.cumsum(ret_noise + drift))
            open_price = np.concatenate([[close[0]], close[:-1]])
            high = np.maximum(open_price, close) * (1 + rng.uniform(0.0, 0.003, size=len(datetimes)))
            low = np.minimum(open_price, close) * (1 - rng.uniform(0.0, 0.003, size=len(datetimes)))
            volume = rng.lognormal(mean=10.0, sigma=0.35, size=len(datetimes))
            quote_volume = volume * close
            trades = rng.integers(120, 1200, size=len(datetimes))
            funding = rng.normal(0.00002, 0.00008, size=len(datetimes))
            open_interest = np.maximum(100000, np.cumsum(rng.normal(0, 5000, size=len(datetimes))) + 2_000_000)
            oi_value = open_interest * close

            for i, ts in enumerate(datetimes):
                records.append(
                    {
                        "datetime": ts,
                        "symbol": symbol,
                        "open": float(open_price[i]),
                        "high": float(high[i]),
                        "low": float(low[i]),
                        "close": float(close[i]),
                        "volume": float(volume[i]),
                        "quote_volume": float(quote_volume[i]),
                        "trades": int(trades[i]),
                    }
                )
                funding_records.append(
                    {
                        "datetime": ts,
                        "symbol": symbol,
                        "funding_rate": float(funding[i]),
                    }
                )
                oi_records.append(
                    {
                        "datetime": ts,
                        "symbol": symbol,
                        "open_interest": float(open_interest[i]),
                        "oi_value": float(oi_value[i]),
                    }
                )

        bars_df = pd.DataFrame.from_records(records)
        funding_df = pd.DataFrame.from_records(funding_records)
        oi_df = pd.DataFrame.from_records(oi_records)

        self.save_frame("market_data", "bars_15m", bars_df)
        self.save_frame("market_data", "funding_15m", funding_df)
        self.save_frame("market_data", "open_interest_15m", oi_df)

    @staticmethod
    def _implementation_source_ready(target_dir: Path) -> bool:
        required = ("bars_15m.parquet", "funding_15m.parquet", "open_interest_15m.parquet", "universe.json")
        return target_dir.exists() and all((target_dir / name).is_file() for name in required)

    @contextmanager
    def _source_lock(self, target_dir: Path):
        lock_path = target_dir.parent / f"{target_dir.name}.lock"
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        fd: int | None = None
        for _ in range(300):
            try:
                fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, str(os.getpid()).encode("ascii", errors="ignore"))
                break
            except FileExistsError:
                try:
                    if time.time() - lock_path.stat().st_mtime > 600:
                        lock_path.unlink()
                        continue
                except FileNotFoundError:
                    continue
                time.sleep(0.1)
        if fd is None:
            raise TimeoutError(f"Timed out waiting for implementation source lock: {lock_path}")
        try:
            yield
        finally:
            os.close(fd)
            try:
                lock_path.unlink()
            except FileNotFoundError:
                pass

    def refresh_implementation_source(
        self,
        debug: bool = False,
        symbol_limit: int = 20,
        force: bool = False,
        dataset_id: str | None = None,
        start: str | None = None,
        end: str | None = None,
    ) -> Path:
        self.ensure_sample_market_data()
        target_dir = (
            CRYPTO_SETTINGS.implementation_source_dir_debug if debug else CRYPTO_SETTINGS.implementation_source_dir
        )
        if dataset_id or start or end:
            force = True

        if not force and self._implementation_source_ready(target_dir):
            return target_dir

        with self._source_lock(target_dir):
            if not force and self._implementation_source_ready(target_dir):
                return target_dir

            bars = self.load_frame("market_data", "bars_15m")
            funding = self.load_frame("market_data", "funding_15m")
            open_interest = self.load_frame("market_data", "open_interest_15m")

            dataset = self._load_dataset(dataset_id)
            symbols = (
                sorted(set(dataset.get("symbols") or []))
                if dataset is not None and dataset.get("symbols")
                else sorted(bars["symbol"].unique().tolist())[:symbol_limit]
            )
            bars = bars[bars["symbol"].isin(symbols)].copy()
            funding = funding[funding["symbol"].isin(symbols)].copy()
            open_interest = open_interest[open_interest["symbol"].isin(symbols)].copy()

            range_start = start or (dataset or {}).get("actual_range", {}).get("start")
            range_end = end or (dataset or {}).get("actual_range", {}).get("end")
            if range_start or range_end:
                for frame_name, frame in (("bars", bars), ("funding", funding), ("open_interest", open_interest)):
                    if frame.empty or "datetime" not in frame.columns:
                        continue
                    datetimes = pd.to_datetime(frame["datetime"], utc=True)
                    mask = pd.Series(True, index=frame.index)
                    if range_start:
                        mask &= datetimes >= pd.to_datetime(range_start, utc=True)
                    if range_end:
                        mask &= datetimes <= pd.to_datetime(range_end, utc=True)
                    if frame_name == "bars":
                        bars = frame[mask].copy()
                    elif frame_name == "funding":
                        funding = frame[mask].copy()
                    else:
                        open_interest = frame[mask].copy()

            if debug:
                latest_dt = bars["datetime"].max()
                cutoff = pd.to_datetime(latest_dt, utc=True) - pd.Timedelta(days=5)
                bars = bars[pd.to_datetime(bars["datetime"], utc=True) >= cutoff]
                funding = funding[pd.to_datetime(funding["datetime"], utc=True) >= cutoff]
                open_interest = open_interest[pd.to_datetime(open_interest["datetime"], utc=True) >= cutoff]

            tmp_dir = target_dir.parent / f"{target_dir.name}.tmp.{os.getpid()}.{uuid4().hex}"
            tmp_dir.mkdir(parents=True, exist_ok=False)
            try:
                bars.to_parquet(tmp_dir / "bars_15m.parquet", index=False)
                funding.to_parquet(tmp_dir / "funding_15m.parquet", index=False)
                open_interest.to_parquet(tmp_dir / "open_interest_15m.parquet", index=False)
                write_json(tmp_dir / "universe.json", {"symbols": symbols})

                if target_dir.exists():
                    shutil.rmtree(target_dir)
                tmp_dir.rename(target_dir)
            except Exception:
                shutil.rmtree(tmp_dir, ignore_errors=True)
                raise
        return target_dir
