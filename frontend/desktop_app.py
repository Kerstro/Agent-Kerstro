"""Kerstro — 4-Theme Glassmorphism Chat HUD (Azure / Solar / Vision / Minimal)."""

from __future__ import annotations

import json
import math
import re
import sys
import threading
import time
from typing import Any, Literal

ThemeId = Literal["A", "B", "C", "D"]

# ---------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------

WIDTH_FRACTION = 0.72
HEIGHT_FRACTION = 0.48
MIN_WIDTH = 760
MIN_HEIGHT = 500
SIDEBAR_WIDTH = 220
BUBBLE_MAX_FRACTION = 0.84
QWIDGETSIZE_MAX = 16777215  # Qt's "no maximum size" sentinel

THEMES: dict[ThemeId, dict[str, str]] = {
    # Theme A — Image 1: Frosted Sky & Royal Blue Glass with White Pill CTA
    "A": {
        "name": "AZURE",
        "accent": "#ffffff",
        "accent2": "#bae6fd",
        "glow": "#fef08a",
        "panel": "rgba(59, 130, 246, 0.30)",
        "panel2": "rgba(96, 165, 250, 0.42)",
        "border": "rgba(255, 255, 255, 0.42)",
        "border_top": "rgba(255, 255, 255, 0.72)",
        "text": "#ffffff",
        "muted": "#dbeafe",
        "composer_bg": "rgba(30, 64, 175, 0.38)",
        "composer_focus": "rgba(30, 58, 138, 0.58)",
        " composer_focus_border": "#ffffff",
        "send_bg": "#ffffff",
        "send_hover": "#e0f2fe",
        "send_text": "#0f172a",
        "stop_bg": "rgba(255, 255, 255, 0.18)",
        "stop_border": "rgba(255, 255, 255, 0.45)",
        "stop_text": "#ffffff",
        "user": "rgba(96, 165, 250, 0.40)",
        "user_border": "rgba(255, 255, 255, 0.42)",
        "assistant": "rgba(37, 99, 235, 0.34)",
        "switch_bg": "rgba(30, 58, 138, 0.32)",
    },
    # Theme B — Image 2: Deep Midnight Navy Glass with Sunset Orange-Red Refraction
    "B": {
        "name": "SOLAR",
        "accent": "#ff5533",
        "accent2": "#ff8c00",
        "glow": "#ff2a55",
        "panel": "rgba(11, 22, 38, 0.68)",
        "panel2": "rgba(22, 37, 60, 0.82)",
        "border": "rgba(255, 255, 255, 0.24)",
        "border_top": "rgba(255, 255, 255, 0.55)",
        "text": "#f8fafc",
        "muted": "#94a3b8",
        "composer_bg": "rgba(6, 13, 24, 0.66)",
        "composer_focus": "rgba(10, 21, 38, 0.85)",
        "composer_focus_border": "#ff5533",
        "send_bg": (
            "qlineargradient(x1:0, y1:0, x2:1, y2:0,"
            " stop:0 #ff2a55, stop:1 #ff7b00)"
        ),
        "send_hover": (
            "qlineargradient(x1:0, y1:0, x2:1, y2:0,"
            " stop:0 #ff476e, stop:1 #ff9429)"
        ),
        "send_text": "#ffffff",
        "stop_bg": "rgba(255, 42, 85, 0.14)",
        "stop_border": "rgba(255, 90, 54, 0.45)",
        "stop_text": "#ff7b54",
        "user": (
            "qlineargradient(x1:0, y1:0, x2:1, y2:1,"
            " stop:0 rgba(255, 42, 85, 0.34),"
            " stop:1 rgba(255, 123, 0, 0.26))"
        ),
        "user_border": "rgba(255, 255, 255, 0.24)",
        "assistant": "rgba(15, 29, 49, 0.72)",
        "switch_bg": "rgba(5, 11, 20, 0.50)",
    },
    # Theme C — Image 3: iOS / visionOS Ultra-Clear Smoked Crystal Widgets
    "C": {
        "name": "VISION",
        "accent": "#ffffff",
        "accent2": "#fda4af",
        "glow": "#e11d48",
        "panel": "rgba(255, 255, 255, 0.15)",
        "panel2": "rgba(255, 255, 255, 0.28)",
        "border": "rgba(255, 255, 255, 0.38)",
        "border_top": "rgba(255, 255, 255, 0.68)",
        "text": "#ffffff",
        "muted": "rgba(255, 255, 255, 0.78)",
        "composer_bg": "rgba(255, 255, 255, 0.14)",
        "composer_focus": "rgba(255, 255, 255, 0.24)",
        "composer_focus_border": "#ffffff",
        "send_bg": "rgba(255, 255, 255, 0.88)",
        "send_hover": "#ffffff",
        "send_text": "#18181b",
        "stop_bg": "rgba(255, 255, 255, 0.16)",
        "stop_border": "rgba(255, 255, 255, 0.42)",
        "stop_text": "#ffffff",
        "user": "rgba(255, 255, 255, 0.24)",
        "user_border": "rgba(255, 255, 255, 0.38)",
        "assistant": "rgba(30, 30, 36, 0.36)",
        "switch_bg": "rgba(0, 0, 0, 0.20)",
    },
    # Theme D — Original UI: Ultra-Minimal Frosted Glass (Cyan / Violet Sheen)
    "D": {
        "name": "MINIMAL",
        "accent": "#38bdf8",
        "accent2": "#bae6fd",
        "glow": "#a78bfa",
        "panel": "rgba(255, 255, 255, 0.03)",
        "panel2": "rgba(255, 255, 255, 0.09)",
        "border": "rgba(255, 255, 255, 0.07)",
        "border_top": "rgba(255, 255, 255, 0.16)",
        "text": "#f8fafc",
        "muted": "#94a3b8",
        "composer_bg": "rgba(255, 255, 255, 0.04)",
        "composer_focus": "rgba(255, 255, 255, 0.06)",
        "composer_focus_border": "rgba(56, 189, 248, 0.40)",
        "send_bg": "#ffffff",
        "send_hover": "#e2e8f0",
        "send_text": "#090d16",
        "stop_bg": "rgba(251, 113, 133, 0.08)",
        "stop_border": "rgba(251, 113, 133, 0.25)",
        "stop_text": "#fb7185",
        "user": "rgba(56, 189, 248, 0.12)",
        "user_border": "rgba(56, 189, 248, 0.22)",
        "assistant": "rgba(255, 255, 255, 0.045)",
        "switch_bg": "rgba(255, 255, 255, 0.04)",
    },
}


def configure_stdio() -> None:
    """Force UTF-8 on the JSON pipe.

    Windows pipes default to a legacy code page, which garbles or rejects
    non-ASCII text (emoji, CJK, Cyrillic) in either direction.
    """
    for stream in (sys.stdin, sys.stdout):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="replace")


def send_backend(payload: dict[str, Any]) -> None:
    """Send one JSON message to the parent backend (best effort)."""
    if sys.stdout is None:  # e.g. pythonw.exe
        return
    try:
        sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
        sys.stdout.flush()
    except (OSError, ValueError):
        # Parent closed the pipe; nothing useful left to do.
        pass


_LONG_RUN = re.compile(r"[^\s/\\\-]{48}")


def soft_wrap(text: str) -> str:
    """Allow QLabel to break very long unbroken tokens (hashes, base64...).

    A zero-width space is inserted after every 48 consecutive characters that
    have no natural break opportunity. It is invisible but may be copied.
    """
    return _LONG_RUN.sub(lambda m: m.group(0) + "\u200b", text)


def run() -> int:
    configure_stdio()

    try:
        from PySide6.QtCore import (
            QEvent,
            QPoint,
            QPointF,
            QRectF,
            Qt,
            QTimer,
            Signal,
            Slot,
        )
        from PySide6.QtGui import (
            QColor,
            QIcon,
            QLinearGradient,
            QPainter,
            QPainterPath,
            QPen,
            QPixmap,
            QRadialGradient,
        )
        from PySide6.QtWidgets import (
            QApplication,
            QButtonGroup,
            QFrame,
            QGraphicsDropShadowEffect,
            QGridLayout,
            QHBoxLayout,
            QLabel,
            QLineEdit,
            QPushButton,
            QMenu,
            QScrollArea,
            QSystemTrayIcon,
            QVBoxLayout,
            QWidget,
        )
    except ImportError as exc:
        send_backend({
            "type": "error",
            "message": f"PySide6 is required: {exc}",
        })
        return 2

    # -----------------------------------------------------------------
    # Shared helpers
    # -----------------------------------------------------------------

    def rgba(hex_color: str, alpha: int = 255) -> QColor:
        color = QColor(hex_color)
        color.setAlpha(alpha)
        return color

    def add_shadow(
        widget: QWidget,
        blur: float = 28,
        y_offset: float = 8,
        alpha: int = 65,
    ) -> None:
        effect = QGraphicsDropShadowEffect(widget)
        effect.setBlurRadius(blur)
        effect.setOffset(0, y_offset)
        effect.setColor(QColor(0, 0, 0, alpha))
        widget.setGraphicsEffect(effect)

    def build_stylesheet(theme: dict[str, str]) -> str:
        focus_border = theme.get("composer_focus_border", theme["accent"])
        user_border = theme.get("user_border", theme["border"])
        return f"""
        QWidget {{
            color: {theme['text']};
            font-family: "SF Pro Display", "Inter", "Segoe UI", sans-serif;
            font-size: 13px;
        }}

        QLabel {{
            background: transparent;
        }}

        #sidebarPanel, #contentPanel {{
            background: {theme['panel']};
            border: 1px solid {theme['border']};
            border-top: 1px solid {theme['border_top']};
            border-radius: 20px;
        }}

        #title {{
            color: {theme['text']};
            font-size: 18px;
            font-weight: 700;
            letter-spacing: 1.5px;
        }}

        #subtitle {{
            color: {theme['muted']};
            font-size: 10px;
            letter-spacing: 1.2px;
        }}

        #status {{
            color: {theme['accent']};
            font-family: "SF Mono", "JetBrains Mono", monospace;
            font-size: 10.5px;
            font-weight: 600;
        }}

        #sectionTag {{
            color: {theme['muted']};
            font-size: 10.5px;
            font-weight: 700;
            letter-spacing: 1.4px;
        }}

        #divider {{
            background: {theme['border']};
            border: none;
            min-height: 1px;
            max-height: 1px;
        }}

        #statKey {{
            color: {theme['muted']};
            font-size: 11.5px;
        }}

        #statVal {{
            color: {theme['text']};
            font-family: "SF Mono", "JetBrains Mono", monospace;
            font-size: 12px;
            font-weight: 700;
        }}

        #themeSwitch {{
            background: {theme['switch_bg']};
            border: 1px solid {theme['border']};
            border-radius: 12px;
        }}

        QPushButton#themeA,
        QPushButton#themeB,
        QPushButton#themeC,
        QPushButton#themeD {{
            background: transparent;
            color: {theme['muted']};
            border: none;
            border-radius: 9px;
            padding: 6px 10px;
            font-size: 10px;
            font-weight: 800;
        }}

        QPushButton#themeA:hover,
        QPushButton#themeB:hover,
        QPushButton#themeC:hover,
        QPushButton#themeD:hover {{
            background: rgba(255,255,255,0.10);
            color: {theme['text']};
        }}

        QPushButton#themeA:checked,
        QPushButton#themeB:checked,
        QPushButton#themeC:checked,
        QPushButton#themeD:checked {{
            background: {theme['panel2']};
            color: {theme['accent']};
            border: 1px solid {theme['border_top']};
        }}

        #closeBtn {{
            background: rgba(255,255,255,0.06);
            color: {theme['muted']};
            border: 1px solid {theme['border']};
            border-radius: 11px;
            min-width: 28px;
            max-width: 28px;
            min-height: 26px;
            max-height: 26px;
            font-size: 11px;
        }}

        #closeBtn:hover {{
            color: #fb7185;
            background: rgba(251, 113, 133, 0.16);
            border-color: rgba(251, 113, 133, 0.38);
        }}

        #composer {{
            background: {theme['composer_bg']};
            border: 1px solid {theme['border']};
            border-top: 1px solid {theme['border_top']};
            border-radius: 16px;
        }}

        #composer[focused="true"] {{
            border: 1px solid {focus_border};
            background: {theme['composer_focus']};
        }}

        #prompt {{
            color: {theme['accent']};
            font-family: "SF Mono", "JetBrains Mono", monospace;
            font-size: 18px;
            font-weight: 700;
        }}

        #input {{
            background: transparent;
            color: {theme['text']};
            border: none;
            padding: 9px 4px;
            font-size: 13.5px;
            selection-background-color: {theme['accent2']};
            placeholder-text-color: {theme['muted']};
        }}

        #send {{
            background: {theme['send_bg']};
            color: {theme['send_text']};
            border: none;
            border-radius: 11px;
            padding: 8px 18px;
            font-size: 11px;
            font-weight: 700;
            letter-spacing: 0.6px;
        }}

        #send:hover {{
            background: {theme['send_hover']};
        }}

        #send:pressed {{
            padding-top: 9px;
        }}

        #stop {{
            background: {theme['stop_bg']};
            color: {theme['stop_text']};
            border: 1px solid {theme['stop_border']};
            border-radius: 12px;
            padding: 10px;
            font-size: 11px;
            font-weight: 700;
            letter-spacing: 0.6px;
        }}

        #stop:hover {{
            background: rgba(251, 113, 133, 0.22);
            border-color: rgba(251, 113, 133, 0.50);
        }}

        #bubble_user {{
            background: {theme['user']};
            border: 1px solid {user_border};
            border-top: 1px solid rgba(255, 255, 255, 0.30);
            border-radius: 16px;
        }}

        #bubble_assistant {{
            background: {theme['assistant']};
            border: 1px solid {theme['border']};
            border-top: 1px solid {theme['border_top']};
            border-radius: 16px;
        }}

        #bubble_notice {{
            background: rgba(251, 191, 36, 0.08);
            border: 1px solid rgba(251, 191, 36, 0.28);
            border-radius: 12px;
        }}

        #bubble_error {{
            background: rgba(251, 113, 133, 0.10);
            border: 1px solid rgba(251, 113, 133, 0.32);
            border-radius: 12px;
        }}

        #tag_user {{
            color: {theme['accent2']};
            font-size: 10.5px;
            font-weight: 700;
            letter-spacing: 0.5px;
        }}

        #tag_assistant {{
            color: {theme['accent']};
            font-size: 10.5px;
            font-weight: 700;
            letter-spacing: 0.5px;
        }}

        #body_user, #body_assistant {{
            color: {theme['text']};
            font-size: 13.5px;
        }}

        #body_notice {{
            color: #fbbf24;
            font-size: 12px;
            font-style: italic;
        }}

        #body_error {{
            color: #fb7185;
            font-size: 12px;
            font-style: italic;
        }}

        #empty {{
            color: {theme['muted']};
            font-size: 13px;
            padding: 38px 10px;
        }}

        QScrollArea, #feed {{
            background: transparent;
            border: none;
        }}

        QScrollBar:vertical {{
            background: transparent;
            width: 6px;
            margin: 4px 1px;
        }}

        QScrollBar::handle:vertical {{
            background: rgba(255, 255, 255, 0.22);
            border-radius: 3px;
            min-height: 28px;
        }}

        QScrollBar::handle:vertical:hover {{
            background: {theme['accent']};
        }}

        QScrollBar::add-line:vertical,
        QScrollBar::sub-line:vertical {{
            height: 0;
        }}

        QScrollBar::add-page:vertical,
        QScrollBar::sub-page:vertical {{
            background: transparent;
        }}
        """

    # -----------------------------------------------------------------
    # Animated orb (Adapts across Azure / Solar / Vision / Minimal)
    # -----------------------------------------------------------------

    class Orb(QWidget):
        def __init__(self) -> None:
            super().__init__()
            self.setFixedSize(62, 62)
            self.theme: ThemeId = "A"
            self.mode = "idle"
            self.angle = 0.0
            self.phase = 0.0

            self.timer = QTimer(self)
            self.timer.setInterval(35)
            self.timer.timeout.connect(self.animate)
            self.timer.start()

        def animate(self) -> None:
            self.angle = (self.angle + (3.2 if self.mode == "working" else 0.9)) % 360
            speed = 0.09 if self.mode == "working" else 0.035
            self.phase = (self.phase + speed) % 6.283
            self.update()

        def set_theme(self, theme: ThemeId) -> None:
            self.theme = theme
            self.update()

        def set_mode(self, mode: str) -> None:
            self.mode = mode
            self.update()

        def paintEvent(self, _event: Any) -> None:
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            center = QPointF(self.width() / 2, self.height() / 2)
            rad = math.radians(self.angle)

            if self.theme == "A":
                # Theme A (Azure): Double frosted white ring + sky-blue avatar core
                glow = QRadialGradient(center, 29)
                glow.setColorAt(0.0, QColor(255, 255, 255, 115))
                glow.setColorAt(1.0, QColor(56, 189, 248, 0))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(glow)
                p.drawEllipse(center, 29, 29)

                p.setPen(QPen(QColor(255, 255, 255, 190), 2.2))
                p.setBrush(QColor(255, 255, 255, 55))
                p.drawEllipse(center, 22, 22)

                body = QRadialGradient(center.x() - 5, center.y() - 7, 22)
                body.setColorAt(0.0, QColor("#ffffff"))
                body.setColorAt(0.35, QColor("#38bdf8"))
                body.setColorAt(1.0, QColor("#1d4ed8"))
                p.setPen(QPen(QColor(255, 255, 255, 230), 1.4))
                p.setBrush(body)
                p.drawEllipse(center, 16, 16)

                mx = center.x() + 22 * math.cos(rad)
                my = center.y() + 22 * math.sin(rad)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor("#ffffff"))
                p.drawEllipse(QPointF(mx, my), 3.0, 3.0)

            elif self.theme == "B":
                # Theme B (Solar): Glowing Sunset Orange-Crimson core + dashed orbit
                glow = QRadialGradient(center, 30)
                glow.setColorAt(0.0, QColor(255, 42, 85, 120))
                glow.setColorAt(0.6, QColor(255, 123, 0, 45))
                glow.setColorAt(1.0, QColor(0, 0, 0, 0))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(glow)
                p.drawEllipse(center, 30, 30)

                orbit_pen = QPen(QColor(255, 255, 255, 130), 1.1)
                orbit_pen.setStyle(Qt.PenStyle.DashLine)
                p.setPen(orbit_pen)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(center, 23, 23)

                body = QLinearGradient(14, 14, 48, 48)
                body.setColorAt(0.0, QColor("#ff8c00"))
                body.setColorAt(0.55, QColor("#ff2a55"))
                body.setColorAt(1.0, QColor("#991b1b"))
                p.setPen(QPen(QColor(255, 255, 255, 210), 1.3))
                p.setBrush(body)
                p.drawEllipse(center, 16, 16)

                mx = center.x() + 23 * math.cos(rad)
                my = center.y() + 23 * math.sin(rad)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor("#ff8c00"))
                p.drawEllipse(QPointF(mx, my), 3.1, 3.1)

            elif self.theme == "C":
                # Theme C (Vision): iOS / visionOS Frosted Dial Ring + Crisp White Hand
                p.setPen(QPen(QColor(255, 255, 255, 95), 3.2))
                p.setBrush(QColor(255, 255, 255, 32))
                p.drawEllipse(center, 22, 22)

                arc_rect = QRectF(center.x() - 22, center.y() - 22, 44, 44)
                arc_pen = QPen(QColor("#ffffff"), 3.2)
                arc_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                p.setPen(arc_pen)
                p.drawArc(arc_rect, int(-self.angle * 16), int(210 * 16))

                p.setPen(QPen(QColor(255, 255, 255, 220), 2.0))
                hx = center.x() + 13 * math.cos(rad)
                hy = center.y() + 13 * math.sin(rad)
                p.drawLine(center, QPointF(hx, hy))

                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor("#ffffff"))
                p.drawEllipse(center, 3.2, 3.2)

            else:
                # Theme D (Minimal): Exact MinimalOrb from your previous UI
                main_tint = (
                    "#fbbf24"
                    if self.mode == "working"
                    else ("#fb7185" if self.mode == "error" else "#38bdf8")
                )
                pulse = (math.sin(self.phase) + 1.0) * 0.5  # 0.0 -> 1.0

                # Subtle diffused halo
                halo = QRadialGradient(center, 24)
                halo.setColorAt(0.0, rgba(main_tint, int(35 + 20 * pulse)))
                halo.setColorAt(1.0, rgba(main_tint, 0))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(halo)
                p.drawEllipse(center, 24, 24)

                # Delicate glass track
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(rgba("#ffffff", 25), 1.2))
                p.drawEllipse(center, 17, 17)

                # Sleek rotating 110-degree arc
                arc_pen = QPen(rgba(main_tint, int(180 + 75 * pulse)), 1.8)
                arc_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                p.setPen(arc_pen)
                angle_deg = (self.phase * 57.295) * (
                    2.2 if self.mode == "working" else 1.0
                )
                p.drawArc(
                    QRectF(center.x() - 17, center.y() - 17, 34, 34),
                    int(angle_deg * 16),
                    int(110 * 16),
                )

                # Center core dot
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(
                    QColor("#ffffff" if self.mode != "error" else "#fb7185")
                )
                p.drawEllipse(center, 3.0, 3.0)

            p.end()

    # -----------------------------------------------------------------
    # Chat bubble
    # -----------------------------------------------------------------

    class Bubble(QFrame):
        PAD_X = 15
        MIN_INNER = 72  # keeps the "KERSTRO" tag from being squeezed

        def __init__(self, role: str) -> None:
            super().__init__()
            self.role = role
            self.content = ""
            self.max_width = 500

            # Incremental width bookkeeping so streaming stays O(chunk).
            self._done_width = 0   # widest *completed* logical line
            self._tail = ""        # the line currently being written

            self.setObjectName(f"bubble_{role}")

            layout = QVBoxLayout(self)
            layout.setContentsMargins(self.PAD_X, 9, self.PAD_X, 10)
            layout.setSpacing(4)

            if role in ("user", "assistant"):
                tag = QLabel("YOU" if role == "user" else "KERSTRO")
                tag.setObjectName(f"tag_{role}")
                layout.addWidget(tag)

            self.body = QLabel()
            self.body.setObjectName(f"body_{role}")
            self.body.setWordWrap(True)
            self.body.setTextFormat(Qt.TextFormat.PlainText)
            self.body.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextSelectableByMouse
            )
            layout.addWidget(self.body)

        def append(self, text: str) -> None:
            if not text:
                return

            self.body.ensurePolished()  # measure with the stylesheet font
            metrics = self.body.fontMetrics()

            *finished, self._tail = (self._tail + text).split("\n")
            for line in finished:
                self._done_width = max(
                    self._done_width, metrics.horizontalAdvance(line)
                )

            self.content += text
            self.body.setText(soft_wrap(self.content))
            self.fit_content()

        def set_max_width(self, width: int) -> None:
            self.max_width = width
            self.fit_content()

        def fit_content(self) -> None:
            """Shrink-wrap to the text, capped at max_width, with exact height."""
            self.body.ensurePolished()
            metrics = self.body.fontMetrics()

            natural = max(
                self._done_width, metrics.horizontalAdvance(self._tail)
            )
            cap = max(100, self.max_width - self.PAD_X * 2)
            inner = min(cap, max(self.MIN_INNER, natural + 6))

            self.body.setMinimumHeight(0)
            self.body.setMaximumHeight(QWIDGETSIZE_MAX)
            self.body.setFixedWidth(inner)

            height = self.body.heightForWidth(inner)
            if height <= 0:  # empty text
                height = metrics.height()
            self.body.setFixedHeight(height)
            self.setMaximumWidth(self.max_width)

    # -----------------------------------------------------------------
    # Main window
    # -----------------------------------------------------------------

    class KerstroDashboard(QWidget):
        backend_event = Signal(object)

        def __init__(self) -> None:
            super().__init__()

            self.setWindowTitle("Kerstro")
            self.setMinimumSize(MIN_WIDTH, MIN_HEIGHT)

            self.theme: ThemeId = "A"
            self.drag_offset: QPoint | None = None

            self.working = False
            self.status_text = "SYSTEM ONLINE"
            self.status_state = "ready"
            self.voice_enabled = False

            self.assistant_bubble: Bubble | None = None
            self.bubbles: list[Bubble] = []

            self.messages = 0
            self.chunks = 0
            self.turn_started = 0.0
            self.stick_to_bottom = True

            self.outer = QHBoxLayout(self)
            self.outer.setContentsMargins(22, 22, 22, 22)
            self.outer.setSpacing(14)

            self.sidebar = self.build_sidebar()
            self.scroll: QScrollArea = QScrollArea(self)
            self.content = self.build_conversation()

            self.outer.addWidget(self.sidebar)
            self.outer.addWidget(self.content, 1)

            self.clock = QTimer(self)
            self.clock.setInterval(150)
            self.clock.timeout.connect(self.refresh_stats)

            self.backend_event.connect(self.apply_event)

            screen = QApplication.primaryScreen()
            if screen:
                screen.availableGeometryChanged.connect(
                    lambda *_: self.reposition()
                )

            self.set_theme("A")
            self.reposition()
            send_backend({"type": "ready"})

        # -------------------------------------------------------------
        # Window movement
        # -------------------------------------------------------------

        def mousePressEvent(self, event: Any) -> None:
            if event.button() == Qt.MouseButton.LeftButton:
                self.drag_offset = (
                    event.globalPosition().toPoint()
                    - self.frameGeometry().topLeft()
                )
                event.accept()

        def mouseMoveEvent(self, event: Any) -> None:
            if (
                self.drag_offset is not None
                and event.buttons() & Qt.MouseButton.LeftButton
            ):
                self.move(event.globalPosition().toPoint() - self.drag_offset)
                event.accept()

        def mouseReleaseEvent(self, event: Any) -> None:
            if event.button() == Qt.MouseButton.LeftButton:
                self.drag_offset = None

        # -------------------------------------------------------------
        # Theme management
        # -------------------------------------------------------------

        def set_theme(self, theme: ThemeId) -> None:
            self.theme = theme
            self.setStyleSheet(build_stylesheet(THEMES[theme]))
            self.orb.set_theme(theme)

            for key, button in self.theme_buttons.items():
                button.setChecked(key == theme)

            self.set_status(self.status_text, self.status_state)
            self.rebuild_background()
            self.update()

        # -------------------------------------------------------------
        # Sidebar
        # -------------------------------------------------------------

        def build_sidebar(self) -> QFrame:
            panel = QFrame()
            panel.setObjectName("sidebarPanel")
            panel.setFixedWidth(SIDEBAR_WIDTH)

            self.orb = Orb()

            title = QLabel("KERSTRO")
            title.setObjectName("title")

            subtitle = QLabel("INTELLIGENCE SYSTEM")
            subtitle.setObjectName("subtitle")
            subtitle.setWordWrap(True)

            self.status = QLabel()
            self.status.setObjectName("status")
            self.status.setWordWrap(True)

            identity = QVBoxLayout()
            identity.setSpacing(4)
            identity.addWidget(title)
            identity.addWidget(subtitle)
            identity.addSpacing(3)
            identity.addWidget(self.status)

            header = QHBoxLayout()
            header.setSpacing(10)
            header.addWidget(self.orb)
            header.addLayout(identity, 1)

            divider = QFrame()
            divider.setObjectName("divider")

            telemetry = QLabel("LIVE TELEMETRY")
            telemetry.setObjectName("sectionTag")

            stats = QGridLayout()
            stats.setContentsMargins(0, 4, 0, 0)
            stats.setHorizontalSpacing(8)
            stats.setVerticalSpacing(11)

            self.stat_messages = self.stat_row(stats, 0, "Messages")
            self.stat_chunks = self.stat_row(stats, 1, "Streams")
            self.stat_turn = self.stat_row(stats, 2, "Response")

            stop = QPushButton("■   INTERRUPT")
            stop.setObjectName("stop")
            stop.setCursor(Qt.CursorShape.PointingHandCursor)
            stop.clicked.connect(
                lambda *_: send_backend({"type": "input", "text": "/stop"})
            )
            self.stop_btn = stop

            voice = QPushButton("VOICE OFF")
            voice.setObjectName("voiceToggle")
            voice.setCheckable(True)
            voice.setCursor(Qt.CursorShape.PointingHandCursor)
            voice.setToolTip("Enable push-to-talk with the configured key")
            voice.toggled.connect(
                lambda enabled: send_backend({"type": "voice_toggle", "enabled": enabled})
            )
            self.voice_btn = voice

            footer = QLabel("KERSTRO CORE  /  ONLINE")
            footer.setObjectName("subtitle")

            layout = QVBoxLayout(panel)
            layout.setContentsMargins(16, 18, 16, 16)
            layout.setSpacing(14)
            layout.addLayout(header)
            layout.addWidget(divider)
            layout.addWidget(telemetry)
            layout.addLayout(stats)
            layout.addStretch(1)
            layout.addWidget(voice)
            layout.addWidget(stop)
            layout.addSpacing(4)
            layout.addWidget(footer)

            add_shadow(panel, 28, 8, 55)
            return panel

        @staticmethod
        def stat_row(grid: QGridLayout, row: int, label: str) -> QLabel:
            key = QLabel(label)
            key.setObjectName("statKey")

            value = QLabel("0")
            value.setObjectName("statVal")
            value.setAlignment(
                Qt.AlignmentFlag.AlignRight
                | Qt.AlignmentFlag.AlignVCenter
            )

            grid.addWidget(key, row, 0)
            grid.addWidget(value, row, 1)
            grid.setColumnStretch(0, 1)
            return value

        # -------------------------------------------------------------
        # 4-Compartment Theme Selector (AZURE | SOLAR | VISION | MINIMAL)
        # -------------------------------------------------------------

        def build_theme_switcher(self) -> QFrame:
            container = QFrame()
            container.setObjectName("themeSwitch")

            layout = QHBoxLayout(container)
            layout.setContentsMargins(3, 3, 3, 3)
            layout.setSpacing(2)

            group = QButtonGroup(self)
            group.setExclusive(True)

            self.theme_buttons: dict[str, QPushButton] = {}

            theme_options: tuple[tuple[ThemeId, str], ...] = (
                ("A", "AZURE"),
                ("B", "SOLAR"),
                ("C", "VISION"),
                ("D", "MINIMAL"),
            )

            def bind_theme(selected: ThemeId) -> Any:
                def on_click(_checked: bool = False) -> None:
                    self.set_theme(selected)

                return on_click

            for key, label in theme_options:
                button = QPushButton(label)
                button.setObjectName(f"theme{key}")
                button.setCheckable(True)
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                button.setToolTip(f"Switch to {THEMES[key]['name']} theme")
                button.clicked.connect(bind_theme(key))

                group.addButton(button)
                layout.addWidget(button)
                self.theme_buttons[key] = button

            return container

        # -------------------------------------------------------------
        # Main conversation panel
        # -------------------------------------------------------------

        def build_conversation(self) -> QFrame:
            panel = QFrame()
            panel.setObjectName("contentPanel")

            channel = QLabel("MINIMAL FEED")
            channel.setObjectName("sectionTag")

            switcher = self.build_theme_switcher()

            close = QPushButton("✕")
            close.setObjectName("closeBtn")
            close.setCursor(Qt.CursorShape.PointingHandCursor)
            close.setToolTip("Close Kerstro")
            close.clicked.connect(lambda *_: self.close())

            header = QHBoxLayout()
            header.setSpacing(10)
            header.addWidget(channel)
            header.addStretch(1)
            header.addWidget(switcher)
            header.addWidget(close)

            self.scroll.setWidgetResizable(True)
            self.scroll.setFrameShape(QFrame.Shape.NoFrame)
            self.scroll.setHorizontalScrollBarPolicy(
                Qt.ScrollBarPolicy.ScrollBarAlwaysOff
            )
            self.scroll.viewport().setAutoFillBackground(False)

            feed = QWidget()
            feed.setObjectName("feed")

            self.rows = QVBoxLayout(feed)
            self.rows.setContentsMargins(4, 6, 10, 6)
            self.rows.setSpacing(10)

            self.empty = QLabel("All quiet. Type a prompt below.")
            self.empty.setObjectName("empty")
            self.empty.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            self.rows.addWidget(self.empty)
            self.rows.addStretch(1)

            self.scroll.setWidget(feed)

            bar = self.scroll.verticalScrollBar()
            bar.rangeChanged.connect(self.on_scroll_range)
            bar.valueChanged.connect(self.on_scroll_value)

            # Composer
            self.composer = QFrame()
            self.composer.setObjectName("composer")

            prompt = QLabel("›")
            prompt.setObjectName("prompt")

            self.input = QLineEdit()
            self.input.setObjectName("input")
            self.input.setPlaceholderText("Search or ask anything...")
            self.input.setClearButtonEnabled(False)
            self.input.returnPressed.connect(self.submit)
            self.input.installEventFilter(self)

            self.send_btn = QPushButton("Send")
            self.send_btn.setObjectName("send")
            self.send_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.send_btn.clicked.connect(self.submit)

            composer_layout = QHBoxLayout(self.composer)
            composer_layout.setContentsMargins(12, 4, 5, 4)
            composer_layout.setSpacing(8)
            composer_layout.addWidget(prompt)
            composer_layout.addWidget(self.input, 1)
            composer_layout.addWidget(self.send_btn)

            layout = QVBoxLayout(panel)
            layout.setContentsMargins(16, 14, 16, 14)
            layout.setSpacing(11)
            layout.addLayout(header)
            layout.addWidget(self.scroll, 1)
            layout.addWidget(self.composer)

            self.scroll.viewport().installEventFilter(self)

            add_shadow(panel, 30, 9, 60)
            return panel

        # -------------------------------------------------------------
        # Window positioning and per-theme glass background painting
        # -------------------------------------------------------------

        def reposition(self) -> None:
            screen = self.screen() or QApplication.primaryScreen()
            if screen is None:
                return

            area = screen.availableGeometry()

            width = min(
                area.width() - 30,
                max(MIN_WIDTH, round(area.width() * WIDTH_FRACTION)),
            )
            height = min(
                area.height() - 30,
                max(MIN_HEIGHT, round(area.height() * HEIGHT_FRACTION)),
            )

            left = area.left() + (area.width() - width) // 2
            top = area.top() + (area.height() - height) // 2

            self.setGeometry(left, top, width, height)
            self.rebuild_background()

        def rebuild_background(self) -> None:
            self.update()

        def paintEvent(self, _event: Any) -> None:
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            w, h = float(self.width()), float(self.height())

            if self.theme == "A":
                # -----------------------------------------------------
                # Theme A (AZURE): Frosted Sky-to-Royal Blue Glass
                # -----------------------------------------------------
                rect = QRectF(self.rect()).adjusted(4, 4, -4, -4)
                path = QPainterPath()
                path.addRoundedRect(rect, 28, 28)
                p.setClipPath(path)

                base = QLinearGradient(0, 0, w * 0.85, h)
                base.setColorAt(0.0, QColor(186, 230, 253, 210))
                base.setColorAt(0.38, QColor(59, 130, 246, 205))
                base.setColorAt(1.0, QColor(29, 78, 216, 220))
                p.fillRect(self.rect(), base)

                sun = QRadialGradient(w * 0.16, h * 0.16, w * 0.42)
                sun.setColorAt(0.0, QColor(254, 249, 195, 130))
                sun.setColorAt(0.55, QColor(224, 242, 254, 65))
                sun.setColorAt(1.0, QColor(59, 130, 246, 0))
                p.fillRect(self.rect(), sun)

                wave = QLinearGradient(0, h * 0.35, w, 0)
                wave.setColorAt(0.0, QColor(255, 255, 255, 55))
                wave.setColorAt(0.5, QColor(147, 197, 253, 35))
                wave.setColorAt(1.0, QColor(29, 78, 216, 0))
                p.fillRect(self.rect(), wave)

                p.setClipping(False)

                border = QLinearGradient(0, 0, w, h)
                border.setColorAt(0.0, QColor(255, 255, 255, 225))
                border.setColorAt(0.5, QColor(191, 219, 254, 155))
                border.setColorAt(1.0, QColor(255, 255, 255, 110))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(border, 1.5))
                p.drawRoundedRect(rect, 28, 28)

            elif self.theme == "B":
                # -----------------------------------------------------
                # Theme B (SOLAR): Midnight Navy Glass + Sunset Square
                # -----------------------------------------------------
                badge_rect = QRectF(4.0, 4.0, 148.0, 148.0)
                badge_grad = QLinearGradient(
                    badge_rect.topLeft(), badge_rect.bottomRight()
                )
                badge_grad.setColorAt(0.0, QColor(255, 140, 0, 235))
                badge_grad.setColorAt(1.0, QColor(255, 30, 86, 235))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(badge_grad)
                p.drawRoundedRect(badge_rect, 28, 28)

                rect = QRectF(self.rect()).adjusted(14, 14, -6, -6)
                path = QPainterPath()
                path.addRoundedRect(rect, 28, 28)
                p.setClipPath(path)

                base = QLinearGradient(0, 0, w, h)
                base.setColorAt(0.0, QColor(8, 19, 35, 218))
                base.setColorAt(0.55, QColor(6, 15, 29, 226))
                base.setColorAt(1.0, QColor(10, 22, 40, 224))
                p.fillRect(self.rect(), base)

                solar_refract = QRadialGradient(w * 0.14, h * 0.16, w * 0.42)
                solar_refract.setColorAt(0.0, QColor(255, 115, 40, 155))
                solar_refract.setColorAt(0.42, QColor(255, 42, 85, 78))
                solar_refract.setColorAt(1.0, QColor(8, 19, 35, 0))
                p.fillRect(self.rect(), solar_refract)

                corner_sheen = QRadialGradient(w * 0.94, h * 0.94, w * 0.28)
                corner_sheen.setColorAt(0.0, QColor(226, 242, 255, 95))
                corner_sheen.setColorAt(1.0, QColor(8, 19, 35, 0))
                p.fillRect(self.rect(), corner_sheen)

                p.setClipping(False)

                border = QLinearGradient(0, 0, w, h)
                border.setColorAt(0.0, QColor(255, 255, 255, 235))
                border.setColorAt(0.5, QColor(255, 255, 255, 130))
                border.setColorAt(1.0, QColor(226, 242, 255, 195))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(border, 1.4))
                p.drawRoundedRect(rect, 28, 28)

            elif self.theme == "C":
                # -----------------------------------------------------
                # Theme C (VISION): iOS / visionOS Crystal Frosted Glass
                # -----------------------------------------------------
                rect = QRectF(self.rect()).adjusted(4, 4, -4, -4)
                path = QPainterPath()
                path.addRoundedRect(rect, 28, 28)
                p.setClipPath(path)

                base = QLinearGradient(0, 0, w, h)
                base.setColorAt(0.0, QColor(125, 45, 58, 150))
                base.setColorAt(0.45, QColor(58, 36, 44, 155))
                base.setColorAt(1.0, QColor(95, 32, 46, 155))
                p.fillRect(self.rect(), base)

                petal_top = QRadialGradient(w * 0.22, h * 0.12, w * 0.55)
                petal_top.setColorAt(0.0, QColor(225, 29, 72, 135))
                petal_top.setColorAt(0.6, QColor(159, 18, 57, 65))
                petal_top.setColorAt(1.0, QColor(0, 0, 0, 0))
                p.fillRect(self.rect(), petal_top)

                petal_right = QRadialGradient(w * 0.88, h * 0.48, w * 0.48)
                petal_right.setColorAt(0.0, QColor(244, 63, 94, 125))
                petal_right.setColorAt(0.65, QColor(251, 113, 133, 55))
                petal_right.setColorAt(1.0, QColor(0, 0, 0, 0))
                p.fillRect(self.rect(), petal_right)

                dark_core = QRadialGradient(w * 0.26, h * 0.68, w * 0.36)
                dark_core.setColorAt(0.0, QColor(24, 24, 32, 165))
                dark_core.setColorAt(1.0, QColor(24, 24, 32, 0))
                p.fillRect(self.rect(), dark_core)

                frost_veil = QLinearGradient(0, 0, 0, h)
                frost_veil.setColorAt(0.0, QColor(255, 255, 255, 62))
                frost_veil.setColorAt(1.0, QColor(255, 255, 255, 34))
                p.fillRect(self.rect(), frost_veil)

                p.setClipping(False)

                border = QLinearGradient(0, 0, w, h)
                border.setColorAt(0.0, QColor(255, 255, 255, 215))
                border.setColorAt(0.5, QColor(255, 255, 255, 135))
                border.setColorAt(1.0, QColor(255, 255, 255, 180))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(border, 1.3))
                p.drawRoundedRect(rect, 28, 28)

            else:
                # -----------------------------------------------------
                # Theme D (MINIMAL): Your Original Ultra-Minimal Glass UI
                # -----------------------------------------------------
                radius = 26.0
                rect = QRectF(1.5, 1.5, w - 3.0, h - 3.0)
                clip_path = QPainterPath()
                clip_path.addRoundedRect(rect, radius, radius)
                p.setClipPath(clip_path)

                # 1. Base Ultra-Frosted Slate Gradient (Translucent)
                base = QLinearGradient(0, 0, w, h)
                base.setColorAt(0.0, QColor(10, 15, 26, 195))
                base.setColorAt(1.0, QColor(15, 23, 42, 215))
                p.fillRect(self.rect(), base)

                # 2. Diffused Top-Left Cyan & Bottom-Right Violet Ambient Sheen
                ambient_cyan = QRadialGradient(w * 0.20, 0.0, w * 0.60)
                ambient_cyan.setColorAt(0.0, rgba("#38bdf8", 24))
                ambient_cyan.setColorAt(1.0, rgba("#38bdf8", 0))
                p.fillRect(self.rect(), ambient_cyan)

                ambient_violet = QRadialGradient(w * 0.85, h, w * 0.55)
                ambient_violet.setColorAt(0.0, rgba("#a78bfa", 22))
                ambient_violet.setColorAt(1.0, rgba("#a78bfa", 0))
                p.fillRect(self.rect(), ambient_violet)

                p.setClipping(False)

                # 3. Micro-thin Specular Rim Light
                rim = QLinearGradient(0, 0, 0, h)
                rim.setColorAt(0.0, rgba("#ffffff", 70))
                rim.setColorAt(0.35, rgba("#ffffff", 15))
                rim.setColorAt(1.0, rgba("#a78bfa", 20))

                p.setPen(QPen(rim, 1.0))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(rect, radius, radius)

            p.end()

        # -------------------------------------------------------------
        # Events and resizing
        # -------------------------------------------------------------

        def showEvent(self, event: Any) -> None:
            super().showEvent(event)
            self.activateWindow()
            self.input.setFocus()

        def resizeEvent(self, event: Any) -> None:
            super().resizeEvent(event)
            self.update()

        def eventFilter(self, obj: Any, event: Any) -> bool:
            kind = event.type()

            if kind == QEvent.Type.Resize and obj is self.scroll.viewport():
                cap = self.bubble_cap()
                for bubble in self.bubbles:
                    bubble.set_max_width(cap)

            elif (
                kind in (QEvent.Type.FocusIn, QEvent.Type.FocusOut)
                and obj is self.input
            ):
                self.composer.setProperty(
                    "focused",
                    kind == QEvent.Type.FocusIn,
                )
                self.composer.style().unpolish(self.composer)
                self.composer.style().polish(self.composer)

            return super().eventFilter(obj, event)

        def bubble_cap(self) -> int:
            return max(
                230,
                int((self.scroll.viewport().width() - 28) * BUBBLE_MAX_FRACTION),
            )

        # -------------------------------------------------------------
        # Scrolling
        # -------------------------------------------------------------

        def on_scroll_range(self, _low: int, high: int) -> None:
            if self.stick_to_bottom:
                QTimer.singleShot(0, self.scroll_to_bottom)

        def scroll_to_bottom(self) -> None:
            if self.stick_to_bottom:
                bar = self.scroll.verticalScrollBar()
                bar.setValue(bar.maximum())

        def on_scroll_value(self, value: int) -> None:
            bar = self.scroll.verticalScrollBar()
            self.stick_to_bottom = value >= bar.maximum() - 8

        # -------------------------------------------------------------
        # Chat operations
        # -------------------------------------------------------------

        def add_bubble(self, role: str, text: str = "") -> Bubble:
            self.empty.hide()

            bubble = Bubble(role)

            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)

            if role == "user":
                row.addStretch(1)
                row.addWidget(bubble)
            elif role == "assistant":
                row.addWidget(bubble)
                row.addStretch(1)
            else:
                row.addStretch(1)
                row.addWidget(bubble)
                row.addStretch(1)

            self.rows.insertLayout(self.rows.count() - 1, row)

            bubble.set_max_width(self.bubble_cap())
            if text:
                bubble.append(text)

            self.bubbles.append(bubble)

            if role in ("user", "assistant"):
                self.messages += 1
                self.refresh_stats()

            return bubble

        def submit(self, *_: Any) -> None:
            message = self.input.text().strip()
            if not message:
                return

            self.input.clear()
            self.stick_to_bottom = True
            self.add_bubble("user", message)

            send_backend({
                "type": "input",
                "text": message,
            })

        # -------------------------------------------------------------
        # Status and telemetry
        # -------------------------------------------------------------

        def set_status(self, text: str, state: str) -> None:
            self.status_text = text
            self.status_state = state

            theme = THEMES[self.theme]

            tint = {
                "ready": theme["accent"],
                "working": "#fbbf24",
                "error": "#fb7185",
            }.get(state, theme["accent"])

            self.status.setStyleSheet(f"color: {tint};")
            self.status.setText(f"●  {text}")
            self.status.setToolTip(text)

            self.orb.set_mode(
                "idle" if state == "ready" else state
            )

        def refresh_stats(self) -> None:
            if self.working:
                elapsed = time.monotonic() - self.turn_started
                self.stat_turn.setText(f"{elapsed:.1f}s")

            self.stat_messages.setText(str(self.messages))
            self.stat_chunks.setText(str(self.chunks))

        # -------------------------------------------------------------
        # Backend events
        # -------------------------------------------------------------

        @Slot(object)
        def apply_event(self, event: dict[str, Any]) -> None:
            kind = event.get("event")
            payload = event.get("payload")

            if kind == "quit":
                app = QApplication.instance()
                if app:
                    app.quit()
                return

            if kind == "turn_started":
                self.working = True
                self.assistant_bubble = None
                self.chunks = 0
                self.turn_started = time.monotonic()

                self.clock.start()
                self.set_status("THINKING...", "working")
                self.refresh_stats()

            elif kind == "voice_state":
                self.voice_enabled = bool(payload)
                self.voice_btn.blockSignals(True)
                self.voice_btn.setChecked(self.voice_enabled)
                self.voice_btn.setText("VOICE ON" if self.voice_enabled else "VOICE OFF")
                self.voice_btn.blockSignals(False)
                if hasattr(self, "tray_voice_action"):
                    self.tray_voice_action.blockSignals(True)
                    self.tray_voice_action.setChecked(self.voice_enabled)
                    self.tray_voice_action.setText(
                        "Disable voice mode" if self.voice_enabled else "Enable voice mode"
                    )
                    self.tray_voice_action.blockSignals(False)

            elif kind == "chunk":
                if isinstance(payload, dict):
                    chunk = payload.get("text", "")
                else:
                    chunk = str(payload or "")

                if self.assistant_bubble is None:
                    self.assistant_bubble = self.add_bubble("assistant")

                self.assistant_bubble.append(str(chunk))
                self.chunks += 1
                self.refresh_stats()

            elif kind == "turn_done":
                self.working = False
                self.assistant_bubble = None

                self.clock.stop()
                self.refresh_stats()
                self.set_status("READY", "ready")

            elif kind in {
                "notice",
                "status",
                "voice_error",
                "fatal",
            }:
                failed = kind in {"voice_error", "fatal"}

                self.set_status(
                    str(payload),
                    "error" if failed else (
                        "working" if self.working else "ready"
                    ),
                )

                if kind in {"notice", "fatal"}:
                    role = "error" if kind == "fatal" else "notice"
                    self.add_bubble(role, str(payload))

        # -------------------------------------------------------------
        # Closing
        # -------------------------------------------------------------

        def closeEvent(self, event: Any) -> None:
            if getattr(self, "can_hide_to_tray", False):
                event.ignore()
                self.hide()
                self.tray.showMessage(
                    "Kerstro is still running",
                    "Open it from the system tray when you need it.",
                    QSystemTrayIcon.MessageIcon.Information,
                    1800,
                )
                return
            send_backend({"type": "closed"})
            event.accept()
            QTimer.singleShot(0, QApplication.quit)

    # -----------------------------------------------------------------
    # Application startup
    # -----------------------------------------------------------------

    app = QApplication(sys.argv[:1])
    app.setApplicationName("Kerstro")
    app.setQuitOnLastWindowClosed(False)

    window = KerstroDashboard()
    pixmap = QPixmap(32, 32)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#5eead4"))
    painter.drawEllipse(3, 3, 26, 26)
    painter.setBrush(QColor("#10202a"))
    painter.drawEllipse(10, 10, 12, 12)
    painter.end()

    tray = QSystemTrayIcon(QIcon(pixmap), app)
    tray.setToolTip("Kerstro — personal desktop assistant")
    menu = QMenu()
    open_action = menu.addAction("Open Kerstro")
    def open_dashboard() -> None:
        window.show()
        window.raise_()
        window.activateWindow()

    open_action.triggered.connect(open_dashboard)
    menu.addSeparator()
    voice_action = menu.addAction("Enable voice mode")
    voice_action.setCheckable(True)
    voice_action.toggled.connect(lambda enabled: window.voice_btn.setChecked(enabled))
    window.tray_voice_action = voice_action
    quit_action = menu.addAction("Quit Kerstro")

    def quit_application() -> None:
        send_backend({"type": "closed"})
        app.quit()

    quit_action.triggered.connect(quit_application)
    tray.setContextMenu(menu)

    def activate_tray(reason: Any) -> None:
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            open_dashboard()

    tray.activated.connect(activate_tray)
    window.tray = tray
    window.can_hide_to_tray = QSystemTrayIcon.isSystemTrayAvailable()
    tray.show()
    if not window.can_hide_to_tray:
        window.show()

    def read_backend() -> None:
        """Read backend JSON events without blocking the UI thread."""
        quit_sent = False
        try:
            for line in sys.stdin:
                line = line.strip()
                if not line:
                    continue

                try:
                    payload = json.loads(line)
                except json.JSONDecodeError:
                    continue

                if isinstance(payload, dict):
                    window.backend_event.emit(payload)

                    if payload.get("event") == "quit":
                        quit_sent = True
                        return

        finally:
            if not quit_sent:
                window.backend_event.emit({"event": "quit"})

    threading.Thread(
        target=read_backend,
        name="kerstro-backend-reader",
        daemon=True,
    ).start()

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(run())
