from __future__ import annotations


def approval_allows_execution(approval: dict | None, risk: dict, kill_switch: dict) -> dict:
    approved = bool(approval and approval.get("status") == "approved")
    risk_pass = bool(risk.get("pass"))
    kill_switch_ok = str(kill_switch.get("status") or "inactive") == "inactive"
    allowed = approved and risk_pass and kill_switch_ok
    return {
        "allowed": allowed,
        "approval_ok": approved,
        "risk_ok": risk_pass,
        "kill_switch_ok": kill_switch_ok,
        "reasons": [] if allowed else [
            reason
            for reason, ok in {
                "approval_not_approved": approved,
                "risk_failed": risk_pass,
                "kill_switch_active": kill_switch_ok,
            }.items()
            if not ok
        ],
    }
