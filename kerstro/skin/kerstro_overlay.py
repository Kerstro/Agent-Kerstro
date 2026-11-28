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
    from PySide6.QtCore import QObject, QRectF, Qt, QTimer, Signal
    from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPainterPath, QPen
    from PySide6.QtWidgets import QApplication, QWidget

    return (
        QObject,
        QRectF,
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
    phase: float = 0.0,
) -> Any:
    """Render a smoothly animated LiDAR Point-Cloud Density Strip."""
    image = image_type(width, height, image_type.Format.Format_ARGB32_Premultiplied)
    image.fill(0)
    painter = painter_type(image)
    painter.setRenderHint(painter_type.RenderHint.Antialiasing)

    base_r = color.red()
    base_g = color.green()
    base_b = color.blue()
    if base_r > 200 and base_g < 60 and base_b < 60:
        # Default #ff1a1a -> LiDAR Cyan (#00f5d4)
        base_r, base_g, base_b = 0, 245, 212

    peak_r, peak_g, peak_b = 255, 185, 15  # LiDAR Amber peak (#ffb90f)
    color_cls = color.__class__

    # Calm, natural breathing pulse
    breath_pulse = 0.5 + 0.5 * math.sin(phase * 1.2)

    # 1. Steady Outer Laser Perimeter & Gentle Ruler Ticks
    frame_alpha = int(170 + 45 * breath_pulse)
    frame_pen = pen_type(color_cls(base_r, base_g, base_b, frame_alpha))
    frame_pen.setWidthF(1.5 + 0.3 * breath_pulse)
    painter.setPen(frame_pen)

    margin = 6
    rect = image.rect().adjusted(margin, margin, -margin, -margin)
    path = path_type()
    path.addRoundedRect(rect, 4, 4)
    painter.drawPath(path)

    tick_color = color_cls(base_r, base_g, base_b, int(90 + 30 * breath_pulse))
    tick_pen = pen_type(tick_color)
    tick_pen.setWidthF(1.0)
    painter.setPen(tick_pen)
    for x in range(margin + 10, width - margin - 10, 12):
        tick_h = (6 if (x % 60 == 4) else 3) + int(round(abs(math.sin(x * 0.08 + phase * 1.5)) * 1.5))
        painter.drawLine(x, margin + 1, x, margin + 1 + tick_h)
        painter.drawLine(x, height - margin - 1, x, height - margin - 1 - tick_h)
    for y in range(margin + 10, height - margin - 10, 12):
        tick_w = (6 if (y % 60 == 4) else 3) + int(round(abs(math.cos(y * 0.08 + phase * 1.5)) * 1.5))
        painter.drawLine(margin + 1, y, margin + 1 + tick_w, y)
        painter.drawLine(width - margin - 1, y, width - margin - 1 - tick_w, y)

    # Reusable QColor and QPen for smooth rendering
    pt_color = color_cls(base_r, base_g, base_b, 255)
    pt_pen = pen_type(pt_color)

    # 2. Left & Right Wall LiDAR Point-Cloud Swells with Natural Flow
    spacing = 7
    max_depth = max(30, int(thickness * 2.15))
    start_offset = margin + 6

    for y in range(margin + 8, height - margin - 8, spacing):
        ny = y / max(1.0, float(height))
        envelope = math.sin(ny * math.pi)

        # Smooth, organic wave harmonics
        left_raw = (
            math.sin(ny * math.pi * 2.5 - phase * 0.9) * 0.50
            + math.sin(ny * math.pi * 6.0 + phase * 1.5) * 0.32
            + math.sin(ny * math.pi * 12.0 - phase * 2.2) * 0.18
        )
        right_raw = (
            math.sin(ny * math.pi * 2.5 + phase * 0.85 + 1.5) * 0.50
            + math.cos(ny * math.pi * 5.5 - phase * 1.4) * 0.32
            + math.cos(ny * math.pi * 11.0 + phase * 2.2) * 0.18
        )

        left_wave = max(0.0, left_raw + 0.16) * envelope
        right_wave = max(0.0, right_raw + 0.16) * envelope

        # Left Wall Points
        left_span = int(left_wave * max_depth)
        for d in range(start_offset, start_offset + left_span, spacing):
            norm_dist = (d - start_offset) / max(1.0, float(max_depth))
            intensity = max(0.0, left_wave - norm_dist * 0.80)
            if intensity <= 0.05:
                continue

            is_high = intensity > 0.38
            alpha = min(255, max(0, int((intensity * 1.40 if is_high else intensity * 0.92) * 255)))
            if is_high:
                pt_color.setRgb(peak_r, peak_g, peak_b, alpha)
                pt_pen.setWidthF(4.0)
            else:
                pt_color.setRgb(base_r, base_g, base_b, alpha)
                pt_pen.setWidthF(2.7)
            pt_pen.setColor(pt_color)
            painter.setPen(pt_pen)

            # Gentle particle drift
            drift_x = math.sin(phase * 2.2 + y * 0.25 + d * 0.18) * (1.8 * intensity)
            drift_y = math.cos(phase * 2.4 + y * 0.30) * (1.1 * intensity)
            painter.drawPoint(int(round(d + drift_x)), int(round(y + drift_y)))

        # Right Wall Points
        right_span = int(right_wave * max_depth)
        for d in range(start_offset, start_offset + right_span, spacing):
            norm_dist = (d - start_offset) / max(1.0, float(max_depth))
            intensity = max(0.0, right_wave - norm_dist * 0.80)
            if intensity <= 0.05:
                continue

            is_high = intensity > 0.38
            alpha = min(255, max(0, int((intensity * 1.40 if is_high else intensity * 0.92) * 255)))
            if is_high:
                pt_color.setRgb(peak_r, peak_g, peak_b, alpha)
                pt_pen.setWidthF(4.0)
            else:
                pt_color.setRgb(base_r, base_g, base_b, alpha)
                pt_pen.setWidthF(2.7)
            pt_pen.setColor(pt_color)
            painter.setPen(pt_pen)

            drift_x = math.sin(phase * 2.2 + y * 0.25 + d * 0.18) * (1.8 * intensity)
            drift_y = math.cos(phase * 2.4 + y * 0.30) * (1.1 * intensity)
            painter.drawPoint(int(round(width - d - drift_x)), int(round(y + drift_y)))

    # 3. Top & Bottom Acoustic LiDAR Trim
    top_max_depth = max(18, int(thickness * 0.90))
    for x in range(margin + 14, width - margin - 14, spacing + 2):
        nx = x / max(1.0, float(width))
        top_raw = (
            math.sin(nx * math.pi * 4.0 + phase * 1.0) * 0.50
            + math.sin(nx * math.pi * 10.0 - phase * 2.0) * 0.25
        )
        top_wave = max(0.0, top_raw + 0.12) * math.sin(nx * math.pi)
        top_span = int(top_wave * top_max_depth)

        for d in range(start_offset, start_offset + top_span, spacing):
            norm_dist = (d - start_offset) / max(1.0, float(top_max_depth))
            intensity = max(0.0, top_wave - norm_dist * 0.82)
            if intensity <= 0.05:
                continue

            is_high = intensity > 0.40
            alpha = min(255, max(0, int(intensity * 195)))
            if is_high:
                pt_color.setRgb(peak_r, peak_g, peak_b, alpha)
                pt_pen.setWidthF(3.2)
            else:
                pt_color.setRgb(base_r, base_g, base_b, alpha)
                pt_pen.setWidthF(2.3)
            pt_pen.setColor(pt_color)
            painter.setPen(pt_pen)

            drift_x = math.cos(phase * 2.2 + x * 0.25) * (1.0 * intensity)
            drift_y = math.sin(phase * 2.0 + x * 0.22 + d * 0.20) * (1.5 * intensity)
            px = int(round(x + drift_x))
            painter.drawPoint(px, int(round(d + drift_y)))
            painter.drawPoint(px, int(round(height - d - drift_y)))

    painter.end()
    return image


def run_overlay(
    *,
    color_value: str = "#00f5d4",
    thickness_px: int = 48,
    pulse: bool = True,
    fade_ms: int = 150,
    watchdog_seconds: float = 2.5,
) -> int:
    (
        QObject,
        _QRectF,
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
            self._width = geometry.width()
            self._height = geometry.height()
            self._frame_image = _render_overlay(
                width=self._width,
                height=self._height,
                color=QColor(settings["color"]),
                thickness=settings["thickness"],
                image_type=QImage,
                painter_type=QPainter,
                path_type=QPainterPath,
                pen_type=QPen,
                phase=0.0,
            )
            self._opacity = 0.0
            self._phase = 0.0
            self._visible_since: float | None = None
            self._hidden_since = time.monotonic()
            self.hide()

        def paintEvent(self, _event: Any) -> None:
            if self._opacity <= 0.0:
                return
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setOpacity(max(0.0, min(1.0, self._opacity)))

            if settings["pulse"]:
                live_img = _render_overlay(
                    width=self._width,
                    height=self._height,
                    color=QColor(settings["color"]),
                    thickness=settings["thickness"],
                    image_type=QImage,
                    painter_type=QPainter,
                    path_type=QPainterPath,
                    pen_type=QPen,
                    phase=self._phase,
                )
                painter.drawImage(0, 0, live_img)
            else:
                painter.drawImage(0, 0, self._frame_image)

            painter.end()

        def update_effect(self, now: float) -> None:
            if state.visible:
                if self._visible_since is None:
                    self._visible_since = now
                self._hidden_since = None
                elapsed = now - self._visible_since
                self._opacity = min(1.0, elapsed * 1000 / settings["fade_ms"])
                # Smooth, human-paced animation speed
                self._phase = (now - started_at) * 1.6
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
            if self.isVisible():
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
    parser.add_argument("--color", default="#00f5d4")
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