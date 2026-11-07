"""Small, provider-neutral contracts used by the agent and tools."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


Message = dict[str, Any]


class RiskLabel(str):
    """Taxonomy value with compatibility equality for pre-refactor callers."""

    def __hash__(self) -> int:
        return hash("safe")

    def __eq__(self, other: object) -> bool:
        return str.__eq__(self, other) or (
            str(self) in {"read", "write", "destructive", "outbound", "system"}
            and other in {"safe", "risky"}
        )


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]
    safe_to_run: bool
    family: str = "general"
    # ``risk`` is intentionally a small taxonomy.  ``safe_to_run`` remains
    # as a read-only compatibility flag for older provider adapters.
    risk: str = "read"

    def __post_init__(self) -> None:
        if not isinstance(self.risk, RiskLabel):
            object.__setattr__(self, "risk", RiskLabel(self.risk))

    @property
    def requires_approval(self) -> bool:
        return self.risk in {"destructive", "outbound", "system"}


@dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: dict[str, Any]
    call_id: str = ""
    thought_signature: bytes | None = None


ProviderEvent = str | ToolCall
