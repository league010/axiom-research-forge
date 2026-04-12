from __future__ import annotations

from typing import Any
from uuid import uuid4

from rdagent.crypto.contracts import utc_now_iso


def order_event(order_id: str, event_type: str, payload: dict[str, Any] | None = None, *, trace_id: str | None = None) -> dict[str, Any]:
    return {
        "event_id": uuid4().hex,
        "order_id": order_id,
        "entity_type": "order",
        "entity_id": order_id,
        "event_type": event_type,
        "payload": payload or {},
        "trace_id": trace_id,
        "occurred_at": utc_now_iso(),
    }
