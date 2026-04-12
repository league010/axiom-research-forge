from __future__ import annotations

from datetime import timedelta
from typing import Any

import pandas as pd
import requests

from rdagent.crypto.config import CRYPTO_SETTINGS
from rdagent.crypto.contracts import MarketInstrument
from rdagent.crypto.data.availability import build_fallback_markets, data_capabilities_for_market
from rdagent.crypto.data.storage import LocalCryptoDataStore
from rdagent.crypto.data.universe import build_daily_reconstitution, build_top_universe
from rdagent.crypto.utils import write_json


class BinanceMarketDataAdapter:
    def __init__(self, base_url: str | None = None, session: requests.Session | None = None) -> None:
        self.base_url = (base_url or CRYPTO_SETTINGS.binance_rest_base).rstrip("/")
        self.session = session or requests.Session()
        self.store = LocalCryptoDataStore()

    def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        response = self.session.get(f"{self.base_url}{path}", params=params or {}, timeout=30)
        response.raise_for_status()
        return response.json()

    @staticmethod
    def _utc_millis(ts: pd.Timestamp) -> int:
        normalized = pd.Timestamp(ts)
        normalized = normalized.tz_localize("UTC") if normalized.tzinfo is None else normalized.tz_convert("UTC")
        return int(normalized.timestamp() * 1000)

    def get_exchange_info(self) -> dict:
        return self._get("/fapi/v1/exchangeInfo")

    def _get_from_base(self, base_url: str, path: str, params: dict[str, Any] | None = None) -> Any:
        response = self.session.get(f"{base_url.rstrip('/')}{path}", params=params or {}, timeout=30)
        response.raise_for_status()
        return response.json()

    def get_spot_exchange_info(self) -> dict:
        return self._get_from_base(CRYPTO_SETTINGS.binance_spot_rest_base, "/api/v3/exchangeInfo")

    def get_coinm_exchange_info(self) -> dict:
        return self._get_from_base(CRYPTO_SETTINGS.binance_coinm_rest_base, "/dapi/v1/exchangeInfo")

    def discover_markets(self, use_network: bool = True) -> list[dict[str, Any]]:
        if not use_network:
            self.store.ensure_sample_market_data()
            bars = self.store.load_frame("market_data", "bars_15m")
            return build_fallback_markets(sorted(bars["symbol"].unique().tolist()))

        records: list[dict[str, Any]] = []
        try:
            spot_info = self.get_spot_exchange_info()
            for item in spot_info.get("symbols", []):
                if item.get("status") != "TRADING":
                    continue
                records.append(
                    MarketInstrument(
                        instrument_id=f"binance:spot:{item['symbol']}",
                        venue="binance",
                        market_type="spot",
                        symbol=item["symbol"],
                        base_asset=item.get("baseAsset", ""),
                        quote_asset=item.get("quoteAsset", ""),
                        contract_type=None,
                        status=item.get("status", ""),
                        onboard_date=None,
                        data_capabilities=data_capabilities_for_market("spot"),
                        meta={"permissions": item.get("permissions", [])},
                    ).to_dict()
                )
        except requests.RequestException:
            pass

        try:
            futures_info = self.get_exchange_info()
            for item in futures_info.get("symbols", []):
                if item.get("quoteAsset") != "USDT":
                    continue
                records.append(
                    MarketInstrument(
                        instrument_id=f"binance:usdt_m_perp:{item['symbol']}",
                        venue="binance",
                        market_type="usdt_m_perp",
                        symbol=item["symbol"],
                        base_asset=item.get("baseAsset", ""),
                        quote_asset=item.get("quoteAsset", ""),
                        contract_type=item.get("contractType"),
                        status=item.get("status", ""),
                        onboard_date=(
                            pd.to_datetime(item.get("onboardDate"), unit="ms", utc=True).isoformat()
                            if item.get("onboardDate")
                            else None
                        ),
                        data_capabilities=data_capabilities_for_market("usdt_m_perp"),
                        meta={"delivery_date": item.get("deliveryDate")},
                    ).to_dict()
                )
        except requests.RequestException:
            pass

        try:
            coin_info = self.get_coinm_exchange_info()
            for item in coin_info.get("symbols", []):
                records.append(
                    MarketInstrument(
                        instrument_id=f"binance:coin_m_perp:{item['symbol']}",
                        venue="binance",
                        market_type="coin_m_perp",
                        symbol=item["symbol"],
                        base_asset=item.get("baseAsset", ""),
                        quote_asset=item.get("quoteAsset", ""),
                        contract_type=item.get("contractType"),
                        status=item.get("contractStatus") or item.get("status", ""),
                        onboard_date=(
                            pd.to_datetime(item.get("onboardDate"), unit="ms", utc=True).isoformat()
                            if item.get("onboardDate")
                            else None
                        ),
                        data_capabilities=data_capabilities_for_market("coin_m_perp"),
                        meta={"margin_asset": item.get("marginAsset")},
                    ).to_dict()
                )
        except requests.RequestException:
            pass

        if records:
            return sorted(records, key=lambda item: (item["market_type"], item["symbol"]))

        self.store.ensure_sample_market_data()
        bars = self.store.load_frame("market_data", "bars_15m")
        return build_fallback_markets(sorted(bars["symbol"].unique().tolist()))

    def get_klines(
        self,
        symbol: str,
        interval: str = "15m",
        start_time: pd.Timestamp | None = None,
        end_time: pd.Timestamp | None = None,
        limit: int = 1500,
    ) -> pd.DataFrame:
        params: dict[str, Any] = {"symbol": symbol, "interval": interval, "limit": limit}
        if start_time is not None:
            params["startTime"] = self._utc_millis(start_time)
        if end_time is not None:
            params["endTime"] = self._utc_millis(end_time)
        payload = self._get("/fapi/v1/klines", params=params)
        frame = pd.DataFrame(
            payload,
            columns=[
                "open_time",
                "open",
                "high",
                "low",
                "close",
                "volume",
                "close_time",
                "quote_volume",
                "trades",
                "taker_buy_base",
                "taker_buy_quote",
                "ignore",
            ],
        )
        if frame.empty:
            return pd.DataFrame(columns=["datetime", "symbol", "open", "high", "low", "close", "volume", "quote_volume", "trades"])
        frame = frame.assign(
            datetime=pd.to_datetime(frame["open_time"], unit="ms", utc=True),
            symbol=symbol,
            open=lambda df: df["open"].astype(float),
            high=lambda df: df["high"].astype(float),
            low=lambda df: df["low"].astype(float),
            close=lambda df: df["close"].astype(float),
            volume=lambda df: df["volume"].astype(float),
            quote_volume=lambda df: df["quote_volume"].astype(float),
            trades=lambda df: df["trades"].astype(int),
        )
        return frame[["datetime", "symbol", "open", "high", "low", "close", "volume", "quote_volume", "trades"]]

    def get_funding_rates(
        self,
        symbol: str,
        start_time: pd.Timestamp | None = None,
        end_time: pd.Timestamp | None = None,
        limit: int = 1000,
    ) -> pd.DataFrame:
        params: dict[str, Any] = {"symbol": symbol, "limit": limit}
        if start_time is not None:
            params["startTime"] = self._utc_millis(start_time)
        if end_time is not None:
            params["endTime"] = self._utc_millis(end_time)
        payload = self._get("/fapi/v1/fundingRate", params=params)
        frame = pd.DataFrame(payload)
        if frame.empty:
            return pd.DataFrame(columns=["datetime", "symbol", "funding_rate"])
        frame = frame.assign(
            datetime=pd.to_datetime(frame["fundingTime"], unit="ms", utc=True),
            symbol=symbol,
            funding_rate=lambda df: df["fundingRate"].astype(float),
        )
        return frame[["datetime", "symbol", "funding_rate"]]

    def get_open_interest_history(
        self,
        symbol: str,
        period: str = "15m",
        limit: int = 500,
    ) -> pd.DataFrame:
        payload = self._get("/futures/data/openInterestHist", params={"symbol": symbol, "period": period, "limit": limit})
        frame = pd.DataFrame(payload)
        if frame.empty:
            return pd.DataFrame(columns=["datetime", "symbol", "open_interest", "oi_value"])
        frame = frame.assign(
            datetime=pd.to_datetime(frame["timestamp"], unit="ms", utc=True),
            symbol=symbol,
            open_interest=lambda df: df["sumOpenInterest"].astype(float),
            oi_value=lambda df: df["sumOpenInterestValue"].astype(float),
        )
        return frame[["datetime", "symbol", "open_interest", "oi_value"]]

    def current_universe(self) -> list[str]:
        self.store.ensure_sample_market_data()
        bars = self.store.load_frame("market_data", "bars_15m")
        exchange_info = self.get_exchange_info()
        return build_top_universe(bars=bars, exchange_info=exchange_info)

    def backfill_usdt_perpetual(
        self,
        days: int = 30,
        universe_top_n: int | None = None,
        debug_snapshot: bool = True,
    ) -> dict[str, Any]:
        try:
            exchange_info = self.get_exchange_info()
        except requests.RequestException:
            self.store.ensure_sample_market_data()
            self.store.refresh_implementation_source(debug=False, force=True)
            self.store.refresh_implementation_source(debug=True, force=True)
            return {"status": "offline-fallback", "symbols": [], "message": "Network unavailable, sample data prepared."}

        end_time = pd.Timestamp.utcnow().floor("15min")
        start_time = end_time - pd.Timedelta(days=days)
        tradable_symbols = [
            item["symbol"]
            for item in exchange_info.get("symbols", [])
            if item.get("contractType") == "PERPETUAL"
            and item.get("quoteAsset") == "USDT"
            and item.get("status") == "TRADING"
        ]

        bar_frames: list[pd.DataFrame] = []
        for symbol in tradable_symbols[: max((universe_top_n or CRYPTO_SETTINGS.universe_top_n) * 2, 50)]:
            try:
                bars = self.get_klines(symbol=symbol, interval=CRYPTO_SETTINGS.default_frequency, start_time=start_time, end_time=end_time)
            except requests.RequestException:
                continue
            if bars.empty:
                continue
            bar_frames.append(bars)

        if not bar_frames:
            self.store.ensure_sample_market_data()
            return {"status": "offline-fallback", "symbols": [], "message": "Unable to fetch Binance bars, sample data prepared."}

        all_bars = pd.concat(bar_frames, ignore_index=True)
        universe = build_top_universe(all_bars, exchange_info=exchange_info, top_n=universe_top_n)
        universe_set = set(universe)
        bars = all_bars[all_bars["symbol"].isin(universe_set)].copy()

        funding_frames: list[pd.DataFrame] = []
        oi_frames: list[pd.DataFrame] = []
        for symbol in universe:
            try:
                funding_frames.append(self.get_funding_rates(symbol=symbol, start_time=start_time, end_time=end_time))
            except requests.RequestException:
                pass
            try:
                oi_frames.append(self.get_open_interest_history(symbol=symbol, period=CRYPTO_SETTINGS.default_frequency))
            except requests.RequestException:
                pass

        funding = pd.concat(funding_frames, ignore_index=True) if funding_frames else pd.DataFrame(columns=["datetime", "symbol", "funding_rate"])
        oi = pd.concat(oi_frames, ignore_index=True) if oi_frames else pd.DataFrame(columns=["datetime", "symbol", "open_interest", "oi_value"])

        self.store.save_frame("market_data", "bars_15m", bars)
        self.store.save_frame("market_data", "funding_15m", funding)
        self.store.save_frame("market_data", "open_interest_15m", oi)

        daily_universe = build_daily_reconstitution(bars, exchange_info=exchange_info)
        self.store.save_frame("market_data", "daily_universe", daily_universe)
        write_json(CRYPTO_SETTINGS.metadata_dir / "current_universe.json", {"symbols": universe, "updated_at": end_time.isoformat()})

        self.store.refresh_implementation_source(debug=False, force=True)
        if debug_snapshot:
            self.store.refresh_implementation_source(debug=True, force=True)

        return {
            "status": "ok",
            "symbols": universe,
            "rows": int(len(bars)),
            "start": start_time.isoformat(),
            "end": end_time.isoformat(),
        }
