from __future__ import annotations


ORDER_TRANSITIONS: dict[str, set[str]] = {
    "created": {"validated", "cancel_requested", "canceled", "rejected"},
    "validated": {"submitted", "canceled", "rejected"},
    "submitted": {"acknowledged", "partially_filled", "filled", "cancel_requested", "rejected", "expired"},
    "acknowledged": {"partially_filled", "filled", "cancel_requested", "rejected", "expired"},
    "partially_filled": {"filled", "cancel_requested", "canceled", "reconcile_pending"},
    "cancel_requested": {"canceled", "filled", "reconcile_pending"},
    "filled": {"reconcile_pending"},
    "canceled": {"reconcile_pending"},
    "rejected": set(),
    "expired": {"reconcile_pending"},
    "reconcile_pending": set(),
}


def can_transition_order(current: str, target: str) -> bool:
    return target in ORDER_TRANSITIONS.get(current, set())


def transition_order(order: dict, target: str) -> dict:
    current = str(order.get("status") or "created")
    if current == target:
        return dict(order)
    if not can_transition_order(current, target):
        raise ValueError(f"Invalid order transition: {current} -> {target}")
    return {**order, "status": target}
