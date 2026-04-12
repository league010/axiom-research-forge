"""Crypto CLI entrypoints."""

from __future__ import annotations

import time

import fire

from rdagent.crypto.config import CRYPTO_SETTINGS
from rdagent.crypto.data.binance import BinanceMarketDataAdapter
from rdagent.crypto.research import factor_main, quant_main
from rdagent.crypto.service.api import create_fastapi_app
from rdagent.crypto.service.platform import SERVICE


def backfill_main(days: int = 30, top_n: int | None = None, debug_snapshot: bool = True):
    adapter = BinanceMarketDataAdapter()
    return adapter.backfill_usdt_perpetual(days=days, universe_top_n=top_n, debug_snapshot=debug_snapshot)


def server_main(host: str | None = None, port: int | None = None):
    import uvicorn

    app = create_fastapi_app()
    uvicorn.run(app, host=host or CRYPTO_SETTINGS.api_host, port=port or CRYPTO_SETTINGS.api_port)


def worker_main(
    once: bool = False,
    poll_seconds: int | None = None,
    worker_name: str = "crypto-worker",
):
    interval = poll_seconds or CRYPTO_SETTINGS.worker_poll_seconds
    while True:
        cycle_timeout = max(1, interval if once else 1)
        processed = SERVICE.process_next_task(worker_name=worker_name, timeout=cycle_timeout)
        approvals = [item for item in SERVICE.list_approvals() if item.get("status") == "pending"]
        summary = {
            "pending_approvals": len(approvals),
            "timestamp": time.time(),
            "worker_name": worker_name,
            "job": processed,
        }
        print(summary)
        if once:
            return summary
        time.sleep(interval)


if __name__ == "__main__":
    fire.Fire(
        {
            "factor": factor_main,
            "quant": quant_main,
            "backfill": backfill_main,
            "server": server_main,
            "worker": worker_main,
        }
    )
