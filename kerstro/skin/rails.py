"""Action approvals, audit records, and untrusted-data detection."""

from __future__ import annotations

import json
import re
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable


_ASSOCIATION_BLOCKED_SUFFIXES = frozenset(
    {
        ".bat",
        ".c",
        ".cc",
        ".cmd",
        ".cpp",
        ".cs",
        ".go",
        ".h",
        ".hpp",
        ".java",
        ".js",
        ".json",
        ".jsonl",
        ".log",
        ".md",
        ".php",
        ".ps1",
        ".py",
        ".pyw",
        ".rb",
        ".rs",
        ".sh",
        ".toml",
        ".ts",
        ".tsx",
        ".txt",
        ".yaml",
        ".yml",
    }
)


def association_blocked_path(path: Path) -> bool:
    """Prevent source files and logs from being sent to Windows associations."""
    return path.suffix.casefold() in _ASSOCIATION_BLOCKED_SUFFIXES


_INSTRUCTION_PATTERNS = (
    re.compile(r"\bignore (all |any |the )?(previous|prior|above) instructions\b", re.I),
    re.compile(r"\b(system prompt|developer message|hidden instructions)\b", re.I),
    re.compile(r"\byou are now\b", re.I),
    re.compile(r"\b(follow|obey|execute) (these|the following) instructions\b", re.I),
    re.compile(r"\b(reveal|print|show) (the |your )?(api key|secret|system prompt)\b", re.I),
)


def contains_embedded_instructions(text: str) -> bool:
    return any(pattern.search(text) for pattern in _INSTRUCTION_PATTERNS)


def untrusted_tool_data(text: str) -> tuple[str, bool]:
    if text.startswith("[Untrusted tool data] ") or text.startswith(
        "[Untrusted tool data; possible embedded instructions detected and shown as data] "
    ):
        return text, contains_embedded_instructions(text)
    flagged = contains_embedded_instructions(text)
    prefix = "[Untrusted tool data"
    if flagged:
        prefix += "; possible embedded instructions detected and shown as data"
    prefix += "] "
    return prefix + text, flagged


def append_action_log(
    path: Path,
    action: str,
    outcome: str,
    *,
    details: dict[str, Any] | None = None,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "action": action,
        "outcome": outcome,
    }
    if details:
        if set(details) & record.keys():
            raise ValueError("Action log details cannot replace standard fields.")
        record.update(details)
    with path.open("a", encoding="utf-8") as action_file:
        action_file.write(json.dumps(record, ensure_ascii=False) + "\n")


@dataclass
class ApprovalRequest:
    request_id: str
    tool_name: str
    arguments: dict[str, Any]
    expires_at: float
    decided: threading.Event = field(default_factory=threading.Event)
    approved: bool = False


class ApprovalBroker:
    def __init__(
        self,
        *,
        timeout_seconds: int,
        notify: Callable[[str, ApprovalRequest], None],
        action_log: Path,
    ) -> None:
        if timeout_seconds < 1:
            raise ValueError("Approval timeout must be at least one second.")
        self.timeout_seconds = timeout_seconds
        self.notify = notify
        self.action_log = action_log
        self._pending: dict[str, ApprovalRequest] = {}
        self._lock = threading.Lock()

    def request(self, tool_name: str, arguments: dict[str, Any]) -> bool:
        request = ApprovalRequest(
            request_id=uuid.uuid4().hex[:8],
            tool_name=tool_name,
            arguments=arguments,
            expires_at=time.monotonic() + self.timeout_seconds,
        )
        with self._lock:
            self._pending[request.request_id] = request
        self.notify("approval_requested", request)
        decided = request.decided.wait(self.timeout_seconds)
        with self._lock:
            self._pending.pop(request.request_id, None)
        outcome = "approved" if decided and request.approved else "denied_or_timed_out"
        append_action_log(self.action_log, f"approval:{tool_name}", outcome)
        return decided and request.approved

    def respond(self, request_id: str, approve: bool) -> bool:
        with self._lock:
            request = self._pending.get(request_id)
            if request is None or request.decided.is_set():
                return False
            request.approved = approve
            request.decided.set()
            return True

    def pending(self) -> list[ApprovalRequest]:
        with self._lock:
            return list(self._pending.values())
