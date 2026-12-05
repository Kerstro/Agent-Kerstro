"""Reference-counted controller for the optional desktop activity overlay."""

from __future__ import annotations

import contextlib
import importlib.util
import logging
import subprocess
import sys
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Callable

OVERLAY_WINDOW_TITLE = "KerstroOverlay"


def _select_pyside_interpreter() -> tuple[str, bool]:
    if getattr(sys, "frozen", False):
        return sys.executable, True
    if importlib.util.find_spec("PySide6") is not None:
        return sys.executable, True

    root = Path(__file__).resolve().parents[2]
    virtualenv_python = root / ".venv" / "Scripts" / "python.exe"
    pyside_package = (
        virtualenv_python.parent.parent / "Lib" / "site-packages" / "PySide6"
    )
    if virtualenv_python.is_file() and pyside_package.is_dir():
        return str(virtualenv_python), True
    return sys.executable, False


class ActivityIndicator:
    def __init__(
        self,
        config: dict[str, Any] | None = None,
        *,
        process_factory: Callable[..., Any] | None = None,
        dependency_available: Callable[[], bool] | None = None,
        logger: logging.Logger | None = None,
        ping_interval: float = 0.5,
    ) -> None:
        settings = config or {}
        self._configured_enabled = bool(settings.get("enabled", True))
        self._enabled = self._configured_enabled
        self._config = settings
        self._process_factory = process_factory or subprocess.Popen
        self._interpreter, self._pyside_available = _select_pyside_interpreter()
        self._dependency_available = dependency_available or (
            lambda: self._pyside_available
        )
        self._logger = logger or logging.getLogger(__name__)
        self._ping_interval = max(0.05, ping_interval)
        self._lock = threading.RLock()
        self._references = 0
        self._process: Any | None = None
        self._ping_stop: threading.Event | None = None
        self._ping_thread: threading.Thread | None = None
        self._logged_failure = False
        self._test_timers: set[threading.Timer] = set()

    @property
    def enabled(self) -> bool:
        with self._lock:
            return self._enabled

    @property
    def active_count(self) -> int:
        with self._lock:
            return self._references

    def begin(self) -> None:
        with self._lock:
            self._references += 1
            if self._references == 1 and self._enabled:
                self._activate_locked()

    def end(self) -> None:
        with self._lock:
            if self._references == 0:
                return
            self._references -= 1
            if self._references == 0:
                self._deactivate_locked()

    @contextlib.contextmanager
    def activity(self) -> Iterator[None]:
        self.begin()
        try:
            yield
        finally:
            self.end()

    def set_enabled(self, enabled: bool) -> None:
        with self._lock:
            self._enabled = bool(enabled)
            if not self._enabled:
                self._deactivate_locked()
            elif self._references:
                self._activate_locked()

    def test(self, duration_seconds: float = 3.0) -> None:
        if duration_seconds <= 0:
            raise ValueError("Overlay test duration must be positive.")
        self.begin()
        timer: threading.Timer

        def finish() -> None:
            try:
                self.end()
            finally:
                with self._lock:
                    self._test_timers.discard(timer)

        timer = threading.Timer(duration_seconds, finish)
        timer.daemon = True
        with self._lock:
            self._test_timers.add(timer)
        timer.start()

    def close(self) -> None:
        with self._lock:
            for timer in tuple(self._test_timers):
                timer.cancel()
            self._test_timers.clear()
            self._references = 0
            self._deactivate_locked(quit_process=True)

    def stop_all(self) -> None:
        with self._lock:
            self._references = 0
            self._deactivate_locked()

    def _activate_locked(self) -> None:
        if not self._ensure_process_locked():
            return
        if not self._send_locked("ON"):
            return
        if self._ping_thread and self._ping_thread.is_alive():
            return
        self._ping_stop = threading.Event()
        self._ping_thread = threading.Thread(
            target=self._ping_loop,
            args=(self._ping_stop,),
            name="kerstro-overlay-watchdog-ping",
            daemon=True,
        )
        self._ping_thread.start()

    def _deactivate_locked(self, *, quit_process: bool = False) -> None:
        stop_event = self._ping_stop
        self._ping_stop = None
        if stop_event:
            stop_event.set()
        if self._process is not None:
            self._send_locked("QUIT" if quit_process else "OFF")
            if quit_process:
                try:
                    self._process.stdin.close()
                except (AttributeError, OSError, ValueError):
                    pass
                self._process = None

    def _ensure_process_locked(self) -> bool:
        if self._process is not None:
            try:
                if self._process.poll() is None:
                    return True
            except (AttributeError, OSError, ValueError):
                self._log_failure_locked("Overlay process status could not be checked.")
                return False
            self._process = None
        overlay_script = Path(__file__).with_name("kerstro_overlay.py")
        command = [self._interpreter, "-u", str(overlay_script)]
        for key in (
            "color",
            "thickness_px",
            "pulse",
            "fade_ms",
            "watchdog_seconds",
        ):
            if key in self._config:
                command.extend((f"--{key.replace('_', '-')}", str(self._config[key])))
        try:
            if not self._dependency_available():
                self._log_failure_locked(
                    "Desktop activity overlay is unavailable: PySide6 is not installed."
                )
                return False
            self._process = self._process_factory(
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=None,
                text=True,
                bufsize=1,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            return True
        except (OSError, ValueError, ImportError) as exc:
            self._log_failure_locked(
                f"Desktop activity overlay is unavailable: {exc}"
            )
            self._process = None
            return False

    def _send_locked(self, command: str) -> bool:
        process = self._process
        if process is None:
            return False
        try:
            if process.poll() is not None:
                self._process = None
                return False
            process.stdin.write(command + "\n")
            process.stdin.flush()
            return True
        except (AttributeError, OSError, ValueError) as exc:
            self._log_failure_locked(
                f"Desktop activity overlay communication failed: {exc}"
            )
            self._process = None
            return False

    def _ping_loop(self, stop_event: threading.Event) -> None:
        while not stop_event.wait(self._ping_interval):
            with self._lock:
                if (
                    stop_event is not self._ping_stop
                    or self._references == 0
                    or not self._enabled
                ):
                    return
                if not self._send_locked("PING"):
                    self._ping_stop = None
                    return

    def _log_failure_locked(self, message: str) -> None:
        if not self._logged_failure:
            self._logger.warning(message)
            self._logged_failure = True
