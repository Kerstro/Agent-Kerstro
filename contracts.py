"""Small, provider-neutral contracts used by the agent and tools."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


Message = dict[str, Any]


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]
    safe_to_run: bool
    family: str = "general"
    risk: str = "safe"


@dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: dict[str, Any]
    call_id: str = ""
    thought_signature: bytes | None = None


ProviderEvent = str | ToolCall
