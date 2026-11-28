"""Privacy-conscious timing records for opt-in runtime diagnostics."""

from __future__ import annotations

import re
import threading
import time
from functools import wraps
from pathlib import Path
from typing import Any, Callable, ParamSpec, TypeVar

from kerstro.skin.rails import append_action_log

P = ParamSpec("P")
R = TypeVar("R")

_STAGES = {
    "model_call",
    "tool_call",
    "context_compaction",
    "screen_capture",
    "ocr",
    "vision",
    "uia_tree_read",
    "window_enumeration",
    "browser_action",
    "transcription",
    "speech_output",
    "startup",
}
_FIELDS = {
    "attempt",
    "first_token_ms",
    "operation",
    "provider",
    "retries",
    "tokens_in_estimate",
    "tokens_out_estimate",
}
_NAME = re.compile(r"[a-z_][a-z0-9_]{0,63}\Z")


class PerformanceTrace:
    """Append durations and safe counters without recording user content."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()

    def record(
        self, stage: str, duration_ms: float, *, outcome: str = "completed", **fields: Any
    ) -> None:
        if stage not in _STAGES:
            raise ValueError(f"Unsupported performance stage: {stage}")
        if duration_ms < 0:
            raise ValueError("Performance duration cannot be negative.")
        if outcome not in {"completed", "failed"}:
            raise ValueError("Unsupported performance outcome.")
        unsupported = fields.keys() - _FIELDS
        if unsupported:
            raise ValueError(
                f"Unsupported performance field: {', '.join(sorted(unsupported))}"
            )
        details: dict[str, Any] = {
            "stage": stage,
            "duration_ms": round(float(duration_ms), 3),
        }
        for key, value in fields.items():
            if key == "operation":
                if not isinstance(value, str) or not _NAME.fullmatch(value):
                    raise ValueError("Performance operation names must be safe identifiers.")
            elif key == "provider":
                if not isinstance(value, str) or not _NAME.fullmatch(value):
                    raise ValueError("Performance providers must be safe identifiers.")
            elif key == "first_token_ms":
                if value is not None and (not isinstance(value, (int, float)) or value < 0):
                    raise ValueError("First-token duration must be non-negative.")
                if value is not None:
                    value = round(float(value), 3)
            elif not isinstance(value, int) or value < 0:
                raise ValueError(f"Performance field '{key}' must be a non-negative integer.")
            details[key] = value
        with self._lock:
            append_action_log(
                self.path,
                f"timing:{stage}",
                outcome,
                details=details,
            )


def timed_span(stage: str) -> Callable[[Callable[P, R]], Callable[P, R]]:
    """Measure a synchronous component operation when tracing is enabled."""

    def decorate(function: Callable[P, R]) -> Callable[P, R]:
        @wraps(function)
        def wrapped(self: Any, *args: P.args, **kwargs: P.kwargs) -> R:
            trace = getattr(self, "_performance_trace", None)
            if trace is None:
                return function(self, *args, **kwargs)
            started = time.perf_counter()
            outcome = "completed"
            try:
                return function(self, *args, **kwargs)
            except Exception:
                outcome = "failed"
                raise
            finally:
                trace.record(
                    stage,
                    (time.perf_counter() - started) * 1000,
                    outcome=outcome,
                    operation=function.__name__,
                )

        return wrapped

    return decorate
