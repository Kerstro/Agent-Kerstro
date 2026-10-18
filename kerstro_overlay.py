"""Optional PySide6 overlay subprocess; import this module without Qt installed."""

from __future__ import annotations

import argparse
import math
import sys
import threading
import time
from dataclasses import dataclass
from typing import Any

OVERLAY_WINDOW_TITLE = "KerstroOverlay"


@dataclass
class OverlayWatchdog:
    timeout_seconds: float
    clock: Any = time.monotonic
    visible: bool = False
    last_ping: float = 0.0
    quitting: bool = False

    def handle(self, command: str) -> None:
        if command == "ON":
            self.visible = True
            self.last_ping = self.clock()
        elif command == "PING":
            if self.visible:
                self.last_ping = self.clock()
        elif command == "OFF":
            self.visible = False
        elif command == "QUIT":
            self.visible = False
            self.quitting = True

    def check_timeout(self) -> bool:
        if self.visible and self.clock() - self.last_ping >= self.timeout_seconds:
            self.visible = False
            return True
        return False


def _qt_classes() -> tuple[Any, Any, Any, Any, Any, Any, Any]:
    from PySide6.QtCore import QObject, QRect, Qt, QTimer, Signal
    from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPainterPath, QPen
    from PySide6.QtWidgets import QApplication, QWidget

    return (
        QObject,
        QRect,
        Qt,
        QTimer,
        Signal,
        QColor,
        (QGuiApplication, QImage, QPainter, QPainterPath, QPen, QApplication, QWidget),
    )


def _render_overlay(
    *,
    width: int,
    height: int,
    color: Any,
    thickness: int,
    image_type: Any,
    painter_type: Any,
    path_type: Any,
    pen_type: Any,
) -> Any:
    image = image_type(width, height, image_type.Format.Format_ARGB32_Premultiplied)
    image.fill(0)
    painter = painter_type(image)
    painter.setRenderHint(painter_type.RenderHint.Antialiasing)
    for inset in range(thickness):
        progress = inset / max(1, thickness - 1)
        alpha = round(150 * (1.0 - progress) ** 2.2)
        if alpha <= 0:
            continue
        pen_color = color
        pen_color.setAlpha(alpha)
        pen = pen_type(pen_color)
        pen.setWidthF(1.25)
        painter.setPen(pen)
        radius = max(1, min(18, thickness - inset))
        rect = image.rect().adjusted(inset, inset, -inset, -inset)
        path = path_type()
        path.addRoundedRect(rect, radius, radius)
        painter.drawPath(path)
    painter.end()
    return image


def run_overlay(
    *,
    color_value: str = "#ff1a1a",
    thickness_px: int = 48,
    pulse: bool = True,
    fade_ms: int = 150,
    watchdog_seconds: float = 2.5,
) -> int:
    (
        QObject,
        _QRect,
        Qt,
        QTimer,
        Signal,
        QColor,
        qt,
    ) = _qt_classes()
    QGuiApplication, QImage, QPainter, QPainterPath, QPen, QApplication, QWidget = qt
    application = QApplication(sys.argv[:1])
    application.setQuitOnLastWindowClosed(False)
    settings = {
        "color": QColor(color_value),
        "thickness": max(1, min(120, thickness_px)),
        "fade_ms": max(1, fade_ms),
        "pulse": pulse,
    }
    state = OverlayWatchdog(max(0.5, watchdog_seconds))
    started_at = time.monotonic()

    class CommandBus(QObject):
        command = Signal(str)
        closed = Signal()

    bus = CommandBus()

    class GlowWindow(QWidget):
        def __init__(self, screen: Any) -> None:
            super().__init__()
            self.setWindowTitle(OVERLAY_WINDOW_TITLE)
            self.setWindowFlags(
                Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.WindowStaysOnTopHint
                | Qt.WindowType.Tool
                | Qt.WindowType.WindowTransparentForInput
                | Qt.WindowType.WindowDoesNotAcceptFocus
            )
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
            geometry = screen.geometry()
            self.setGeometry(geometry)
            self._image = _render_overlay(
                width=geometry.width(),
                height=geometry.height(),
                color=QColor(settings["color"]),
                thickness=settings["thickness"],
                image_type=QImage,
                painter_type=QPainter,
                path_type=QPainterPath,
                pen_type=QPen,
            )
            self._opacity = 0.0
            self._visible_since: float | None = None
            self._hidden_since = time.monotonic()
            self.hide()

        def paintEvent(self, _event: Any) -> None:
            painter = QPainter(self)
            opacity = self._opacity
            if settings["pulse"] and state.visible:
                opacity *= 0.78 + 0.12 * math.sin(
                    (time.monotonic() - started_at) * (2 * math.pi / 1.5)
                )
            painter.setOpacity(max(0.0, min(1.0, opacity)))
            painter.drawImage(0, 0, self._image)
            painter.end()

        def update_effect(self, now: float) -> None:
            if state.visible:
                if self._visible_since is None:
                    self._visible_since = now
                self._hidden_since = None
                elapsed = now - self._visible_since
                self._opacity = min(1.0, elapsed * 1000 / settings["fade_ms"])
                if not self.isVisible():
                    self.show()
                self.raise_()
            else:
                if self._hidden_since is None:
                    self._hidden_since = now
                self._visible_since = None
                elapsed = now - self._hidden_since
                self._opacity = max(0.0, 1.0 - elapsed * 1000 / settings["fade_ms"])
                if self._opacity <= 0 and self.isVisible():
                    self.hide()
            self.update()

        def apply_windows_styles(self) -> None:
            if sys.platform != "win32":
                return
            import ctypes

            hwnd = int(self.winId())
            get_window_long = ctypes.windll.user32.GetWindowLongW
            set_window_long = ctypes.windll.user32.SetWindowLongW
            ex_style = get_window_long(hwnd, -20)
            set_window_long(hwnd, -20, ex_style | 0x20 | 0x08000000 | 0x80)
            ctypes.windll.user32.SetWindowPos(
                hwnd,
                -1,
                0,
                0,
                0,
                0,
                0x0001 | 0x0002 | 0x0010 | 0x0020,
            )
            if not ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, 0x11):
                if not getattr(run_overlay, "_capture_warning_logged", False):
                    print(
                        "Kerstro overlay: screen-capture exclusion is unsupported; "
                        "screenshots may include the indicator.",
                        file=sys.stderr,
                        flush=True,
                    )
                    setattr(run_overlay, "_capture_warning_logged", True)

    windows = [GlowWindow(screen) for screen in QGuiApplication.screens()]
    for window in windows:
        window.apply_windows_styles()

    def apply_command(command: str) -> None:
        state.handle(command)
        if state.quitting:
            application.quit()

    bus.command.connect(apply_command)
    bus.closed.connect(application.quit)

    def read_commands() -> None:
        try:
            for line in sys.stdin:
                command = line.strip().upper()
                if command in {"ON", "OFF", "PING", "QUIT"}:
                    bus.command.emit(command)
        finally:
            bus.closed.emit()

    threading.Thread(
        target=read_commands,
        name="kerstro-overlay-command-reader",
        daemon=True,
    ).start()

    timer = QTimer()

    def refresh() -> None:
        now = time.monotonic()
        state.check_timeout()
        for window in windows:
            window.update_effect(now)

    timer.timeout.connect(refresh)
    timer.start(16)
    try:
        return application.exec()
    finally:
        for window in windows:
            window.close()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--color", default="#ff1a1a")
    parser.add_argument("--thickness-px", type=int, default=48)
    parser.add_argument("--pulse", type=lambda value: value.casefold() == "true", default=True)
    parser.add_argument("--fade-ms", type=int, default=150)
    parser.add_argument("--watchdog-seconds", type=float, default=2.5)
    args = parser.parse_args()
    try:
        return run_overlay(
            color_value=args.color,
            thickness_px=args.thickness_px,
            pulse=args.pulse,
            fade_ms=args.fade_ms,
            watchdog_seconds=args.watchdog_seconds,
        )
    except ImportError as exc:
        print(
            f"Kerstro overlay requires PySide6: {exc}",
            file=sys.stderr,
            flush=True,
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
