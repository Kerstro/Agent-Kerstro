"""Specialist analysis, background work, and Windows Task Scheduler tools."""

from __future__ import annotations

import json
import base64
import os
import re
import subprocess
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Callable

from kerstro.memory.storage import atomic_write_text


class PlanningToolError(Exception):
    """A readable planning/background operation error."""


class PlanningTools:
    def __init__(
        self,
        *,
        state_path: Path,
        specialist_runner: Callable[[str, str, threading.Event], str],
        background_runner: Callable[[str, threading.Event], str],
        notice: Callable[[str], None] | None = None,
        process_runner: Callable[..., Any] = subprocess.run,
        progress_interval: int = 15,
        max_background_tasks: int = 0,
        parallel_specialists: bool = True,
        note_recorder: Callable[[str], None] | None = None,
    ) -> None:
        self.state_path = state_path
        self.specialist_runner = specialist_runner
        self.background_runner = background_runner
        self.notice = notice or (lambda _text: None)
        self.process_runner = process_runner
        self.progress_interval = max(1, progress_interval)
        self.max_background_tasks = max(0, max_background_tasks)
        self.parallel_specialists = parallel_specialists
        self.note_recorder = note_recorder or (lambda _note: None)
        self._tasks: dict[str, dict[str, Any]] = {}
        self._cancel: dict[str, threading.Event] = {}
        self._specialist_cancellations: set[threading.Event] = set()
        self._lock = threading.RLock()
        self._load()

    @property
    def definitions(self) -> list[tuple[str, str, dict[str, Any], Callable[[dict[str, Any]], str]]]:
        items = [
            ("think", "Record a concise planning note in the current persistent task state.", {"note": {"type": "string"}}, ["note"], self.think),
            ("delegate_specialists", "Ask multiple tool-free specialist agents to independently analyze a goal in parallel.", {"goal": {"type": "string"}, "specialists": {"type": "array"}}, ["goal", "specialists"], self.delegate_specialists),
            ("background_start", "Start a long-running assistant task; it reports completion or failure in the background.", {"goal": {"type": "string"}}, ["goal"], self.background_start),
            ("background_status", "Show status of background assistant tasks.", {}, [], self.background_status),
            ("background_stop", "Stop a background assistant task.", {"task_id": {"type": "string"}}, ["task_id"], self.background_stop),
            ("schedule_task", "Create or remove a Windows Task Scheduler entry that launches Kerstro with a prompt.", {"operation": {"type": "string", "enum": ["create", "delete"]}, "name": {"type": "string"}, "schedule": {"type": "string"}, "prompt": {"type": "string"}}, ["operation", "name"], self.schedule_task),
        ]
        return [
            (name, description, {"type": "object", "properties": props, "required": required, "additionalProperties": False}, handler)
            for name, description, props, required, handler in items
        ]

    def think(self, args: dict[str, Any]) -> str:
        note = str(args["note"]).strip()
        if not note:
            raise PlanningToolError("A non-empty planning note is required.")
        self.note_recorder(note[:500])
        return "Planning note recorded in persistent task state."

    def delegate_specialists(self, args: dict[str, Any]) -> str:
        goal = str(args["goal"]).strip()
        names = args["specialists"]
        if not goal or not isinstance(names, list) or not names:
            raise PlanningToolError("Provide a goal and at least one specialist name.")
        selected = [str(name).strip()[:60] for name in names if str(name).strip()]
        if not selected:
            raise PlanningToolError("Specialist names cannot be empty.")
        results: dict[str, str] = {}
        cancel = threading.Event()
        with self._lock:
            self._specialist_cancellations.add(cancel)
        try:
            if not self.parallel_specialists:
                for name in selected:
                    try:
                        results[name] = self.specialist_runner(name, goal, cancel)
                    except Exception as exc:
                        results[name] = f"Specialist failed: {exc}"
            else:
                with ThreadPoolExecutor(max_workers=min(8, len(selected))) as pool:
                    futures = {
                        pool.submit(self.specialist_runner, name, goal, cancel): name
                        for name in selected
                    }
                    for future in as_completed(futures):
                        name = futures[future]
                        try:
                            results[name] = future.result()
                        except Exception as exc:
                            results[name] = f"Specialist failed: {exc}"
        finally:
            with self._lock:
                self._specialist_cancellations.discard(cancel)
        return json.dumps(results, ensure_ascii=False, indent=2)

    def background_start(self, args: dict[str, Any]) -> str:
        goal = str(args["goal"]).strip()
        if not goal:
            raise PlanningToolError("A background task goal is required.")
        task_id = uuid.uuid4().hex[:10]
        cancel = threading.Event()
        safe_goal = _safe_goal(goal)
        state = {"id": task_id, "goal": safe_goal, "status": "running", "started_at": time.time(), "result": ""}
        with self._lock:
            active = sum(item.get("status") == "running" for item in self._tasks.values())
            if self.max_background_tasks and active >= self.max_background_tasks:
                raise PlanningToolError(
                    f"Configured maximum of {self.max_background_tasks} background tasks is active."
                )
            self._tasks[task_id] = state
            self._cancel[task_id] = cancel
            self._save()
        worker = threading.Thread(
            target=self._run_background,
            args=(task_id, goal, cancel),
            name=f"kerstro-background-{task_id}",
            daemon=True,
        )
        worker.start()
        return f"Started background task {task_id}."

    def _run_background(self, task_id: str, goal: str, cancel: threading.Event) -> None:
        last_notice = time.monotonic()
        try:
            if cancel.is_set():
                raise PlanningToolError("Task was stopped.")
            result = self.background_runner(goal, cancel)
            status = "completed"
            safe_result = _safe_result(result)
        except Exception as exc:
            status = "stopped" if cancel.is_set() else "failed"
            safe_result = _safe_result(f"{type(exc).__name__}: {exc}")
        with self._lock:
            item = self._tasks[task_id]
            item["status"] = status
            item["result"] = (
                "Task completed; result was delivered in the conversation."
                if status == "completed"
                else safe_result[:500]
            )
            item["finished_at"] = time.time()
            self._save()
        self.notice(f"Background task {task_id} {status}: {safe_result[:300]}")
        _ = last_notice

    def background_status(self, _args: dict[str, Any]) -> str:
        with self._lock:
            return json.dumps(list(self._tasks.values()), ensure_ascii=False, indent=2) or "No background tasks."

    def background_stop(self, args: dict[str, Any]) -> str:
        task_id = str(args["task_id"])
        with self._lock:
            cancel = self._cancel.get(task_id)
            if cancel is None or self._tasks.get(task_id, {}).get("status") != "running":
                raise PlanningToolError(f"No active background task named {task_id}.")
            cancel.set()
        return f"Stop requested for background task {task_id}."

    def stop_all(self) -> None:
        with self._lock:
            for task_id, cancel in self._cancel.items():
                if self._tasks.get(task_id, {}).get("status") == "running":
                    cancel.set()
            for cancel in self._specialist_cancellations:
                cancel.set()

    def schedule_task(self, args: dict[str, Any]) -> str:
        if os.name != "nt":
            raise PlanningToolError("Windows Task Scheduler is available only on Windows.")
        name = "Kerstro-" + re.sub(r"[^A-Za-z0-9_-]", "-", str(args["name"]))[:80]
        operation = str(args["operation"])
        if operation == "delete":
            result = self.process_runner(
                ["schtasks.exe", "/Delete", "/TN", name, "/F"],
                capture_output=True, text=True, timeout=30, check=False,
            )
        elif operation == "create":
            schedule = str(args.get("schedule", "DAILY")).upper()
            if schedule not in {"MINUTE", "HOURLY", "DAILY", "WEEKLY", "ONCE"}:
                raise PlanningToolError("Schedule must be MINUTE, HOURLY, DAILY, WEEKLY, or ONCE.")
            prompt = str(args.get("prompt", ""))
            if not prompt:
                raise PlanningToolError("A prompt is required to create a scheduled task.")
            launcher = Path(__file__).resolve().parents[2] / "main.py"
            encoded_prompt = base64.b64encode(prompt.encode("utf-8")).decode("ascii")
            action = f'"{sys.executable}" "{launcher}" --prompt-b64 {encoded_prompt}'
            result = self.process_runner(
                ["schtasks.exe", "/Create", "/TN", name, "/SC", schedule, "/TR", action, "/F"],
                capture_output=True, text=True, timeout=30, check=False,
            )
        else:
            raise PlanningToolError("Task Scheduler operation must be create or delete.")
        if result.returncode:
            raise PlanningToolError((result.stderr or result.stdout or "Task Scheduler failed.").strip())
        return (result.stdout or f"Scheduled task {name} updated.").strip()

    def _load(self) -> None:
        try:
            payload = json.loads(self.state_path.read_text(encoding="utf-8"))
            if not isinstance(payload, dict) or not isinstance(payload.get("tasks", []), list):
                raise ValueError("expected a JSON object with a tasks array")
            items = payload.get("tasks", [])
            for item in items:
                if not isinstance(item, dict) or not item.get("id"):
                    raise ValueError("a task record is malformed")
                item["status"] = "interrupted" if item.get("status") == "running" else item.get("status", "unknown")
                self._tasks[str(item["id"])] = item
        except FileNotFoundError:
            return
        except (OSError, json.JSONDecodeError, TypeError) as exc:
            raise PlanningToolError(
                f"Background task state could not be read safely: {exc}"
            ) from exc

    def _save(self) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(
            self.state_path,
            json.dumps({"tasks": list(self._tasks.values())[-100:]}, ensure_ascii=False, indent=2),
        )


def _safe_goal(goal: str) -> str:
    if re.search(r"\b(email|e-mail|message|send|forward|recipient|body)\b", goal, re.I):
        return "[Communication task details omitted]"
    return _safe_result(goal)[:500]


def _safe_result(result: str) -> str:
    value = re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "[address]", str(result))
    value = re.sub(r"\bAIza[0-9A-Za-z_-]{20,}\b", "[credential]", value)
    value = re.sub(r"\b(?:sk|key|token)-[A-Za-z0-9_-]{16,}\b", "[credential]", value, flags=re.I)
    return value
