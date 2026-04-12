from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from rdagent.crypto.contracts import utc_now_iso


@dataclass
class KillSwitch:
    status: str = "inactive"
    reason: str | None = None
    updated_at: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def transition(self, status: str, *, reason: str | None = None) -> dict[str, Any]:
        if status not in {"inactive", "armed", "triggered", "manual_hold", "recovered"}:
            raise ValueError(f"Invalid kill switch status: {status}")
        self.status = status
        self.reason = reason
        self.updated_at = utc_now_iso()
        return self.to_dict()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
