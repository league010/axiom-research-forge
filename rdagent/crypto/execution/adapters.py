from __future__ import annotations

import hashlib
import hmac
from abc import ABC, abstractmethod
from urllib.parse import urlencode

import pandas as pd
import requests

from rdagent.crypto.config import CRYPTO_SETTINGS
from rdagent.crypto.contracts import ApprovalBatch, PositionSnapshot, VenueOrder, utc_now_iso


class BaseExecutionAdapter(ABC):
    @abstractmethod
    def place_orders(self, orders: list[dict], approval: ApprovalBatch | None = None) -> list[VenueOrder]:
        raise NotImplementedError

    @abstractmethod
    def reconcile_positions(self, strategy_id: str) -> PositionSnapshot:
        raise NotImplementedError

    def query_order(self, symbol: str, venue_order_id: str) -> dict:
        raise NotImplementedError

    def cancel_order(self, symbol: str, venue_order_id: str) -> dict:
        raise NotImplementedError


class PaperExecutionAdapter(BaseExecutionAdapter):
    def __init__(self, latest_prices: pd.Series | None = None) -> None:
        self.latest_prices = latest_prices if latest_prices is not None else pd.Series(dtype=float)

    def place_orders(self, orders: list[dict], approval: ApprovalBatch | None = None) -> list[VenueOrder]:
        venue_orders: list[VenueOrder] = []
        for raw_order in orders:
            symbol = raw_order["symbol"]
            side = raw_order["side"]
            quantity = float(raw_order["quantity"])
            price = float(raw_order.get("price") or self.latest_prices.get(symbol, 0.0))
            venue_orders.append(
                VenueOrder(
                    order_id=raw_order["order_id"],
                    strategy_id=raw_order["strategy_id"],
                    symbol=symbol,
                    side=side,
                    quantity=quantity,
                    order_type=raw_order.get("order_type", "MARKET"),
                    status="FILLED",
                    price=price,
                    mode="paper",
                    created_at=utc_now_iso(),
                    filled_at=utc_now_iso(),
                )
            )
        return venue_orders

    def reconcile_positions(self, strategy_id: str) -> PositionSnapshot:
        return PositionSnapshot(
            snapshot_id=f"paper-{strategy_id}",
            strategy_id=strategy_id,
            ts=utc_now_iso(),
            mode="paper",
            positions=[],
            pnl={"unrealized": 0.0, "realized": 0.0},
        )

    def query_order(self, symbol: str, venue_order_id: str) -> dict:
        return {"symbol": symbol, "orderId": venue_order_id, "status": "FILLED"}

    def cancel_order(self, symbol: str, venue_order_id: str) -> dict:
        return {"symbol": symbol, "orderId": venue_order_id, "status": "CANCELED"}


class BinanceSignedAdapter(BaseExecutionAdapter):
    order_path = "/fapi/v1/order"
    account_path = "/fapi/v2/positionRisk"
    mode_name = "testnet"

    def __init__(self, api_key: str, api_secret: str, base_url: str) -> None:
        self.api_key = api_key
        self.api_secret = api_secret.encode("utf-8")
        self.base_url = base_url.rstrip("/")

    @staticmethod
    def _normalize_order_status(status: str | None) -> str:
        mapping = {
            "NEW": "acknowledged",
            "PARTIALLY_FILLED": "partially_filled",
            "FILLED": "filled",
            "CANCELED": "canceled",
            "REJECTED": "rejected",
            "EXPIRED": "expired",
        }
        return mapping.get(str(status or "").upper(), str(status or "submitted").lower())

    def _signed_params(self, payload: dict) -> dict:
        params = {**payload, "timestamp": int(pd.Timestamp.utcnow().timestamp() * 1000)}
        query = urlencode(params, doseq=True)
        signature = hmac.new(self.api_secret, query.encode("utf-8"), hashlib.sha256).hexdigest()
        params["signature"] = signature
        return params

    def _request(self, method: str, path: str, params: dict | None = None) -> dict:
        response = requests.request(
            method=method,
            url=f"{self.base_url}{path}",
            params=self._signed_params(params or {}),
            headers={"X-MBX-APIKEY": self.api_key},
            timeout=30,
        )
        if not response.ok:
            body = response.text.strip()
            try:
                body = response.json()
            except Exception:
                pass
            raise requests.HTTPError(
                f"{response.status_code} {response.reason} for {method} {path}: {body}",
                response=response,
            )
        return response.json()

    def place_orders(self, orders: list[dict], approval: ApprovalBatch | None = None) -> list[VenueOrder]:
        placed: list[VenueOrder] = []
        for raw_order in orders:
            payload = {
                "symbol": raw_order["symbol"],
                "side": raw_order["side"],
                "type": raw_order.get("order_type", "MARKET"),
                "quantity": raw_order["quantity"],
            }
            if raw_order.get("price") is not None:
                payload["price"] = raw_order["price"]
                payload["timeInForce"] = raw_order.get("time_in_force", "GTC")
            response = self._request("POST", self.order_path, payload)
            placed.append(
                VenueOrder(
                    order_id=raw_order["order_id"],
                    strategy_id=raw_order["strategy_id"],
                    symbol=raw_order["symbol"],
                    side=raw_order["side"],
                    quantity=float(raw_order["quantity"]),
                    order_type=raw_order.get("order_type", "MARKET"),
                    status=self._normalize_order_status(response.get("status", "NEW")),
                    price=float(response["avgPrice"]) if response.get("avgPrice") else None,
                    venue_order_id=str(response.get("orderId")),
                    mode=self.mode_name,
                    created_at=utc_now_iso(),
                    filled_at=utc_now_iso() if str(response.get("status", "")).upper() == "FILLED" else None,
                )
            )
        return placed

    def reconcile_positions(self, strategy_id: str) -> PositionSnapshot:
        positions = self._request("GET", self.account_path)
        normalized = [
            {
                "symbol": item["symbol"],
                "position_amt": float(item["positionAmt"]),
                "entry_price": float(item["entryPrice"]),
                "mark_price": float(item["markPrice"]),
                "unrealized_pnl": float(item["unRealizedProfit"]),
            }
            for item in positions
            if float(item["positionAmt"]) != 0
        ]
        return PositionSnapshot(
            snapshot_id=f"{strategy_id}-{pd.Timestamp.utcnow().value}",
            strategy_id=strategy_id,
            ts=utc_now_iso(),
            mode=self.mode_name if "testnet" in self.base_url or self.mode_name != "live" else "live",
            positions=normalized,
            pnl={"unrealized": float(sum(item["unrealized_pnl"] for item in normalized)), "realized": 0.0},
        )

    def query_order(self, symbol: str, venue_order_id: str) -> dict:
        return self._request("GET", self.order_path, {"symbol": symbol, "orderId": venue_order_id})

    def cancel_order(self, symbol: str, venue_order_id: str) -> dict:
        return self._request("DELETE", self.order_path, {"symbol": symbol, "orderId": venue_order_id})


class TestnetExecutionAdapter(BinanceSignedAdapter):
    mode_name = "testnet"


class SpotDemoExecutionAdapter(BinanceSignedAdapter):
    order_path = "/v3/order"
    account_path = "/v3/account"
    mode_name = "spot_demo"

    def place_orders(self, orders: list[dict], approval: ApprovalBatch | None = None) -> list[VenueOrder]:
        placed: list[VenueOrder] = []
        for raw_order in orders:
            payload = {
                "symbol": raw_order["symbol"],
                "side": raw_order["side"],
                "type": raw_order.get("order_type", "MARKET"),
                "quantity": raw_order["quantity"],
            }
            if raw_order.get("price") is not None and payload["type"] != "MARKET":
                payload["price"] = raw_order["price"]
                payload["timeInForce"] = raw_order.get("time_in_force", "GTC")
            response = self._request("POST", self.order_path, payload)
            placed.append(
                VenueOrder(
                    order_id=raw_order["order_id"],
                    strategy_id=raw_order["strategy_id"],
                    symbol=raw_order["symbol"],
                    side=raw_order["side"],
                    quantity=float(raw_order["quantity"]),
                    order_type=raw_order.get("order_type", "MARKET"),
                    status=self._normalize_order_status(response.get("status", "NEW")),
                    price=float(response.get("price") or response.get("cummulativeQuoteQty") or 0.0) or None,
                    venue_order_id=str(response.get("orderId")),
                    mode=self.mode_name,
                    created_at=utc_now_iso(),
                    filled_at=utc_now_iso() if response.get("status") == "FILLED" else None,
                )
            )
        return placed

    def reconcile_positions(self, strategy_id: str) -> PositionSnapshot:
        account = self._request("GET", self.account_path)
        balances = [
            {
                "asset": item["asset"],
                "free": float(item["free"]),
                "locked": float(item["locked"]),
            }
            for item in account.get("balances", [])
            if float(item.get("free", 0.0)) or float(item.get("locked", 0.0))
        ]
        return PositionSnapshot(
            snapshot_id=f"spot-demo-{strategy_id}-{pd.Timestamp.utcnow().value}",
            strategy_id=strategy_id,
            ts=utc_now_iso(),
            mode=self.mode_name,
            positions=balances,
            pnl={"unrealized": 0.0, "realized": 0.0},
        )


class SpotTestnetExecutionAdapter(SpotDemoExecutionAdapter):
    mode_name = "spot_testnet"


class LiveExecutionAdapter(BinanceSignedAdapter):
    mode_name = "live"

    def place_orders(self, orders: list[dict], approval: ApprovalBatch | None = None) -> list[VenueOrder]:
        if not CRYPTO_SETTINGS.live_trading_enabled:
            raise PermissionError("Live execution is disabled by feature flag.")
        return super().place_orders(orders, approval=approval)
