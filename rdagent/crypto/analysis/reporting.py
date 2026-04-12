from __future__ import annotations

from typing import Any

from rdagent.crypto.contracts import utc_now_iso


def build_report(
    *,
    report_type: str,
    owner_type: str,
    owner_id: str,
    title: str,
    sections: dict[str, Any],
    artifacts: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "report_type": report_type,
        "owner_type": owner_type,
        "owner_id": owner_id,
        "title": title,
        "sections": sections,
        "artifacts": artifacts or [],
        "created_at": utc_now_iso(),
    }
