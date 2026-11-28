"""Quiet-by-default scheduler for configured, shared-core assistant turns."""

from __future__ import annotations

import json
import threading
import time
import uuid
from datetime import datetime, time as local_time
from pathlib import Path
from typing import Any, Callable

from kerstro.brain.agent import Agent, TurnCancelled
from kerstro.memory.storage import atomic_write_text


class HeartbeatError(Exception):
    """A problem with scheduled-task configuration or persisted scheduler state."""


class Heartbeat:
    def __init__(
        self,
        *,
        config: dict[str, Any],
        state_path: Path,
        agent: Agent,
        on_error: Callable[[str], None] | None = None,
    ) -> None:
        self.enabled = bool(config.get("enabled", False))
        self.poll_interval = int(config.get("poll_interval_seconds", 5))
        self.presence_timeout = int(config.get("presence_timeout_seconds", 120))
        if self.poll_interval < 1 or self.presence_timeout < 1:
            raise HeartbeatError(
                "Heartbeat poll and presence intervals must be at least one second."
            )
        self.quiet_start = _parse_clock(config.get("quiet_hours_start", "22:00"))
        self.quiet_end = _parse_clock(config.get("quiet_hours_end", "07:00"))
        self.state_path = state_path
        self.agent = agent
        self.on_error = on_error or (lambda _message: None)
        self.tasks = _validate_tasks(config.get("tasks", []))
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._running: dict[str, threading.Event] = {}
        self._state = self._load_state()
        self._worker: threading.Thread | None = None

    def start(self) -> None:
        if self._worker and self._worker.is_alive():
            return
        self._worker = threading.Thread(
            target=self._schedule_loop, name="kerstro-heartbeat", daemon=True
        )
        self._worker.start()

    def stop(self) -> None:
        self._stop.set()
        with self._lock:
            for cancel_event in self._running.values():
                cancel_event.set()
        if self._worker:
            self._worker.join(timeout=2)

    @property
    def paused(self) -> bool:
        with self._lock:
            return bool(self._state.get("paused", False))

    def pause(self) -> None:
        with self._lock:
            self._state["paused"] = True
            for cancel_event in self._running.values():
                cancel_event.set()
            self._save_state()

    def resume(self) -> None:
        with self._lock:
            self._state["paused"] = False
            self._save_state()

    def pending_notices(self) -> list[dict[str, Any]]:
        with self._lock:
            return [
                notice
                for notice in self._state.get("notices", [])
                if not notice.get("dismissed", False)
                and not notice.get("delivered", False)
            ]

    def mark_delivered(self, notice_id: str) -> None:
        with self._lock:
            for notice in self._state.get("notices", []):
                if notice.get("id") == notice_id:
                    notice["delivered"] = True
                    self._save_state()
                    return

    def dismiss(self, notice_id: str) -> bool:
        with self._lock:
            for notice in self._state.get("notices", []):
                if notice.get("id") == notice_id:
                    notice["dismissed"] = True
                    self._save_state()
                    return True
        return False

    def in_quiet_hours(self, now: datetime | None = None) -> bool:
        now = now or datetime.now().astimezone()
        current = now.timetz().replace(tzinfo=None)
        if self.quiet_start == self.quiet_end:
            return False
        if self.quiet_start < self.quiet_end:
            return self.quiet_start <= current < self.quiet_end
        return current >= self.quiet_start or current < self.quiet_end

    def _load_state(self) -> dict[str, Any]:
        if not self.state_path.exists():
            return {"paused": False, "next_due": {}, "notices": []}
        try:
            state = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise HeartbeatError(
                f"Could not read heartbeat state '{self.state_path}': {exc}"
            ) from exc
        if not isinstance(state, dict):
            raise HeartbeatError("Heartbeat state must be a JSON object.")
        state.setdefault("paused", False)
        state.setdefault("next_due", {})
        state.setdefault("notices", [])
        if not isinstance(state["next_due"], dict) or not isinstance(
            state["notices"], list
        ):
            raise HeartbeatError("Heartbeat state has an invalid structure.")
        return state

    def _save_state(self) -> None:
        atomic_write_text(
            self.state_path,
            json.dumps(self._state, ensure_ascii=False, indent=2),
        )

    def _schedule_loop(self) -> None:
        while not self._stop.wait(self.poll_interval):
            try:
                self._schedule_due_tasks()
            except (OSError, ValueError, TypeError) as exc:
                self.on_error(f"Heartbeat scheduler could not update state: {exc}")

    def _schedule_due_tasks(self) -> None:
        if not self.enabled or self.paused:
            return
        now = time.time()
        for task in self.tasks:
            task_id = task["id"]
            with self._lock:
                if task_id in self._running:
                    continue
                due_at = self._state["next_due"].get(task_id)
                if due_at is None:
                    self._state["next_due"][task_id] = now + task[
                        "interval_seconds"
                    ]
                    self._save_state()
                    continue
                if float(due_at) > now:
                    continue
                self._state["next_due"][task_id] = now + task[
                    "interval_seconds"
                ]
                cancel_event = threading.Event()
                self._running[task_id] = cancel_event
                self._save_state()
            threading.Thread(
                target=self._run_task,
                args=(task, cancel_event),
                name=f"kerstro-heartbeat-{task_id}",
                daemon=True,
            ).start()

    def _run_task(
        self, task: dict[str, Any], cancel_event: threading.Event
    ) -> None:
        task_id = task["id"]
        try:
            reply = "".join(
                self.agent.turn(task["prompt"], cancel_event=cancel_event)
            )
            if cancel_event.is_set():
                return
            text = f"Scheduled task '{task_id}' finished: {reply[:500]}"
        except TurnCancelled:
            if self.paused or self._stop.is_set():
                return
            text = f"Scheduled task '{task_id}' was interrupted."
        except Exception as exc:
            text = f"Scheduled task '{task_id}' failed: {exc}"
        finally:
            with self._lock:
                self._running.pop(task_id, None)
                task_config = next(
                    item for item in self.tasks if item["id"] == task_id
                )
                self._state["next_due"][task_id] = time.time() + task_config[
                    "interval_seconds"
                ]
                try:
                    self._save_state()
                except OSError as exc:
                    self.on_error(f"Heartbeat state could not be saved: {exc}")
        try:
            self._add_notice(text)
        except OSError as exc:
            self.on_error(f"Heartbeat notice could not be saved: {exc}")

    def _add_notice(self, text: str) -> None:
        with self._lock:
            self._state["notices"].append(
                {
                    "id": uuid.uuid4().hex[:8],
                    "text": text,
                    "created_at": datetime.now().astimezone().isoformat(),
                    "delivered": False,
                    "dismissed": False,
                }
            )
            self._save_state()


def _parse_clock(value: str) -> local_time:
    try:
        hour, minute = (int(part) for part in value.split(":", maxsplit=1))
        return local_time(hour, minute)
    except (ValueError, TypeError) as exc:
        raise HeartbeatError(
            f"Invalid quiet-hour time '{value}'; expected HH:MM."
        ) from exc


def _validate_tasks(tasks: Any) -> list[dict[str, Any]]:
    if not isinstance(tasks, list):
        raise HeartbeatError("heartbeat.tasks must be an array of tables.")
    task_ids: set[str] = set()
    validated = []
    for task in tasks:
        if not isinstance(task, dict):
            raise HeartbeatError("Each heartbeat task must be a TOML table.")
        task_id = task.get("id")
        interval = task.get("interval_seconds")
        prompt = task.get("prompt")
        if not isinstance(task_id, str) or not task_id.strip():
            raise HeartbeatError("Each heartbeat task needs a non-empty id.")
        if task_id in task_ids:
            raise HeartbeatError(f"Heartbeat task id '{task_id}' is duplicated.")
        if not isinstance(interval, int) or isinstance(interval, bool) or interval < 1:
            raise HeartbeatError(
                f"Heartbeat task '{task_id}' needs a positive interval_seconds."
            )
        if not isinstance(prompt, str) or not prompt.strip():
            raise HeartbeatError(f"Heartbeat task '{task_id}' needs a prompt.")
        task_ids.add(task_id)
        validated.append(
            {"id": task_id, "interval_seconds": interval, "prompt": prompt.strip()}
        )
    return validated
