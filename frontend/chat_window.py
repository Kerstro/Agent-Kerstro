"""Floating PySide6 chat strip for the Kerstro backend.

A frameless, always-on-top HUD that docks across the full width of the screen
and takes about a third of its height. The look follows the neon sci-fi
reference: deep navy glass panels, cyan / violet / orange light, glowing edges.

Protocol with the backend is unchanged (JSON lines on stdin / stdout).
"""

from __future__ import annotations

import json
import sys
import threading
import time
from string import Template
from typing import Any, Literal

# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------
STRIP_HEIGHT_FRACTION = 0.33   # share of the screen's usable height
MIN_STRIP_HEIGHT = 250         # never get smaller than this (px)
SIDEBAR_WIDTH = 236            # left status column (px)
BUBBLE_MAX_FRACTION = 0.78     # widest a message card may grow, vs. the feed
DOCK_TO_TOP = False            # start docked to the bottom edge

# ---------------------------------------------------------------------------
# Palette (taken from the reference artwork)
# ---------------------------------------------------------------------------
BG_TOP = "#0a0c17"
BG_BOTTOM = "#190e2c"
CYAN = "#22d3ee"
VIOLET = "#8b5cf6"
MAGENTA = "#d946ef"
ORANGE = "#ff7a45"
RED = "#ff4d6d"
TEXT = "#e8ecff"
MUTED = "#8b93b8"

SANS = '"Segoe UI", "Inter", "SF Pro Text", "Helvetica Neue", "Roboto", "Noto Sans", sans-serif'
MONO = '"JetBrains Mono", "Cascadia Mono", "SF Mono", "Consolas", "Menlo", "DejaVu Sans Mono", monospace'

STYLE = Template(
    """
    QWidget { color: $text; font-family: $sans; font-size: 13px; }
    QLabel { background: transparent; }

    #panel {
        background: rgba(16, 18, 38, 74%);
        border: 1px solid rgba(139, 92, 246, 42%);
        border-radius: 14px;
    }
    #divider {
        min-height: 1px; max-height: 1px; border: none;
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
            stop:0 rgba(34, 211, 238, 0%), stop:0.5 rgba(139, 92, 246, 75%),
            stop:1 rgba(217, 70, 239, 0%));
    }

    #title { font-size: 18px; font-weight: 700; color: $text; }
    #status { font-family: $mono; font-size: 11px; color: $cyan; }
    #sectionTag { font-family: $mono; font-size: 11px; color: $muted; }
    #statKey { font-size: 12px; color: $muted; }
    #statVal { font-family: $mono; font-size: 12px; font-weight: 700; color: $cyan; }
    #empty { font-family: $mono; font-size: 12px; color: $muted; padding-top: 26px; }

    QPushButton { border: none; }
    #stop {
        background: rgba(255, 122, 69, 10%);
        border: 1px solid rgba(255, 122, 69, 70%);
        border-radius: 9px; color: $orange;
        font-weight: 700; padding: 7px 0;
    }
    #stop:hover { background: rgba(255, 122, 69, 26%); }
    #stop:pressed { background: rgba(255, 122, 69, 40%); }

    #iconBtn, #closeBtn {
        background: transparent; color: $muted;
        border: 1px solid rgba(139, 147, 184, 28%); border-radius: 7px;
        min-width: 26px; max-width: 26px; min-height: 22px; max-height: 22px;
        font-size: 12px;
    }
    #iconBtn:hover { color: $cyan; border: 1px solid $cyan; }
    #closeBtn:hover { color: $red; border: 1px solid $red; }

    #composer {
        background: rgba(7, 9, 22, 72%);
        border: 1px solid rgba(139, 92, 246, 48%);
        border-radius: 12px;
    }
    #composer[focused="true"] { border: 1px solid $cyan; }
    #prompt { color: $cyan; font-family: $mono; font-size: 17px; font-weight: 700; }
    #input {
        background: transparent; border: none; padding: 8px 2px;
        font-size: 14px; selection-background-color: $violet;
    }
    #send {
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 $cyan, stop:1 $violet);
        color: #06070f; border-radius: 9px; padding: 8px 22px; font-weight: 800;
    }
    #send:hover {
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #67e8f9, stop:1 #a78bfa);
    }
    #send:pressed { background: $violet; }

    #bubble_user {
        background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
            stop:0 rgba(99, 102, 241, 40%), stop:1 rgba(217, 70, 239, 26%));
        border: 1px solid rgba(167, 139, 250, 62%); border-radius: 12px;
    }
    #bubble_assistant {
        background: rgba(34, 211, 238, 7%);
        border: 1px solid rgba(34, 211, 238, 40%); border-radius: 12px;
    }
    #bubble_notice {
        background: rgba(255, 122, 69, 9%);
        border: 1px solid rgba(255, 122, 69, 48%); border-radius: 10px;
    }
    #bubble_error {
        background: rgba(255, 77, 109, 11%);
        border: 1px solid rgba(255, 77, 109, 58%); border-radius: 10px;
    }
    #tag_user { font-size: 11px; font-weight: 700; color: #c4b5fd; }
    #tag_assistant { font-size: 11px; font-weight: 700; color: $cyan; }
    #body_user, #body_assistant { font-size: 14px; color: $text; }
    #body_notice { font-size: 12px; font-style: italic; color: $orange; }
    #body_error { font-size: 12px; font-style: italic; color: $red; }

    QScrollArea, #feed { background: transparent; border: none; }
    QScrollBar:vertical { background: transparent; width: 9px; margin: 2px 1px; }
    QScrollBar::handle:vertical {
        background: rgba(139, 92, 246, 55%); border-radius: 3px; min-height: 28px;
    }
    QScrollBar::handle:vertical:hover { background: rgba(34, 211, 238, 80%); }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
    """
).substitute(
    text=TEXT, sans=SANS, mono=MONO, cyan=CYAN, violet=VIOLET,
    orange=ORANGE, red=RED, muted=MUTED,
)


def _send(payload: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def run() -> int:
    try:
        from PySide6.QtCore import QEvent, QPointF, QRect, QRectF, Qt, QTimer, Signal
        from PySide6.QtGui import (
            QColor,
            QFont,
            QGuiApplication,
            QLinearGradient,
            QPainter,
            QPainterPath,
            QPen,
            QPixmap,
            QRadialGradient,
        )
        from PySide6.QtWidgets import (
            QApplication,
            QFrame,
            QGridLayout,
            QHBoxLayout,
            QLabel,
            QLineEdit,
            QPushButton,
            QScrollArea,
            QVBoxLayout,
            QWidget,
        )
    except ImportError as exc:
        _send({"type": "error", "message": f"Floating UI requires PySide6: {exc}"})
        return 2

    def colour(hex_value: str, alpha: int = 255) -> QColor:
        c = QColor(hex_value)
        c.setAlpha(alpha)
        return c

    # -- Animated status orb ------------------------------------------------
    class Orb(QWidget):
        """Concentric rotating rings; speeds up and turns orange while working."""

        PALETTE = {
            "idle": (CYAN, VIOLET),
            "working": (ORANGE, MAGENTA),
            "error": (RED, ORANGE),
        }

        def __init__(self) -> None:
            super().__init__()
            self.setFixedSize(66, 66)
            self._mode = "idle"
            self._angle = 0.0
            self._timer = QTimer(self)
            self._timer.timeout.connect(self._tick)
            self._timer.start(40)

        def set_mode(self, mode: str) -> None:
            self._mode = mode
            self.update()

        def _tick(self) -> None:
            self._angle = (self._angle + (6.0 if self._mode == "working" else 1.6)) % 360.0
            self.update()

        def paintEvent(self, _event: Any) -> None:
            main, accent = self.PALETTE[self._mode]
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            c = QPointF(self.width() / 2, self.height() / 2)

            glow = QRadialGradient(c, 31)
            glow.setColorAt(0.0, colour(main, 95))
            glow.setColorAt(0.55, colour(accent, 34))
            glow.setColorAt(1.0, colour(accent, 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(glow)
            p.drawEllipse(c, 31, 31)

            core = QRadialGradient(c, 9)
            core.setColorAt(0.0, QColor("#ffffff"))
            core.setColorAt(0.4, colour(main))
            core.setColorAt(1.0, colour(main, 0))
            p.setBrush(core)
            p.drawEllipse(c, 9, 9)
            p.setBrush(Qt.BrushStyle.NoBrush)

            # (radius, width, arc span, speed, colour, arc count)
            for radius, width, span, speed, tint, arcs in (
                (29, 2.0, 130, 1.0, main, 2),
                (21, 1.6, 60, -1.7, accent, 3),
                (14, 1.2, 40, 2.4, main, 2),
            ):
                rect = QRectF(c.x() - radius, c.y() - radius, radius * 2, radius * 2)
                p.setPen(QPen(colour(tint, 42), 1))
                p.drawEllipse(rect)
                pen = QPen(colour(tint), width)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                p.setPen(pen)
                for i in range(arcs):
                    start = self._angle * speed + i * 360 / arcs
                    p.drawArc(rect, int(start * 16), int(span * 16))
            p.end()

    # -- One message card ---------------------------------------------------
    class Bubble(QFrame):
        PAD_X = 14

        def __init__(self, role: str) -> None:
            super().__init__()
            self.role = role
            self._text = ""
            self._cap = 600
            self.setObjectName(f"bubble_{role}")

            layout = QVBoxLayout(self)
            layout.setContentsMargins(self.PAD_X, 9, self.PAD_X, 11)
            layout.setSpacing(3)
            if role in ("user", "assistant"):
                tag = QLabel("You" if role == "user" else "Kerstro")
                tag.setObjectName(f"tag_{role}")
                layout.addWidget(tag)
            self.body = QLabel()
            self.body.setObjectName(f"body_{role}")
            self.body.setWordWrap(True)
            self.body.setTextFormat(Qt.TextFormat.PlainText)
            self.body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            layout.addWidget(self.body)

        def append(self, text: str) -> None:
            self._text += text
            self.body.setText(self._text)
            self._fit()

        def set_cap(self, cap: int) -> None:
            self._cap = cap
            self._fit()

        def _fit(self) -> None:
            """Shrink-wrap short messages, wrap long ones at the cap."""
            inner = max(80, self._cap - 2 * self.PAD_X)
            self.body.ensurePolished()
            wanted = self.body.fontMetrics().boundingRect(
                QRect(0, 0, inner, 100000), Qt.TextFlag.TextWordWrap, self._text or " "
            )
            self.body.setFixedWidth(max(70, min(inner, wanted.width() + 4)))

    # -- The window ---------------------------------------------------------
    class ChatWindow(QWidget):
        backend_event = Signal(dict)

        def __init__(self) -> None:
            super().__init__()
            self.setWindowTitle("Kerstro")
            self.setWindowFlags(
                Qt.WindowType.Tool
                | Qt.WindowType.WindowStaysOnTopHint
                | Qt.WindowType.FramelessWindowHint
            )
            self._dock_top = DOCK_TO_TOP
            self._working = False
            self._assistant: Bubble | None = None
            self._bubbles: list[Bubble] = []
            self._stick = True
            self._messages = 0
            self._chunks = 0
            self._turn_started = 0.0
            self._bg = QPixmap()

            outer = QHBoxLayout(self)
            outer.setContentsMargins(34, 16, 34, 16)
            outer.setSpacing(16)
            outer.addWidget(self._build_sidebar())
            outer.addWidget(self._build_conversation(), 1)

            self.setStyleSheet(STYLE)
            self._set_status("Ready", "ready")

            self._clock = QTimer(self)
            self._clock.setInterval(200)
            self._clock.timeout.connect(self._refresh_stats)

            self.backend_event.connect(self.apply_event)
            screen = QGuiApplication.primaryScreen()
            if screen is not None:
                screen.availableGeometryChanged.connect(lambda *_: self.dock())
            self.dock()
            _send({"type": "ready"})

        # -- construction ---------------------------------------------------
        def _build_sidebar(self) -> QFrame:
            panel = QFrame()
            panel.setObjectName("panel")
            panel.setFixedWidth(SIDEBAR_WIDTH)

            self.orb = Orb()
            title = QLabel("Kerstro")
            title.setObjectName("title")
            spaced = title.font()
            spaced.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.5)
            title.setFont(spaced)
            self.status = QLabel()
            self.status.setObjectName("status")

            identity = QVBoxLayout()
            identity.setSpacing(2)
            identity.addStretch(1)
            identity.addWidget(title)
            identity.addWidget(self.status)
            identity.addStretch(1)
            head = QHBoxLayout()
            head.setSpacing(12)
            head.addWidget(self.orb)
            head.addLayout(identity, 1)

            divider = QFrame()
            divider.setObjectName("divider")

            stats = QGridLayout()
            stats.setContentsMargins(2, 0, 2, 0)
            stats.setHorizontalSpacing(8)
            stats.setVerticalSpacing(6)
            self.stat_messages = self._stat_row(stats, 0, "Messages")
            self.stat_chunks = self._stat_row(stats, 1, "Chunks streamed")
            self.stat_turn = self._stat_row(stats, 2, "Turn time")
            self._refresh_stats()

            stop = QPushButton("Stop")
            stop.setObjectName("stop")
            stop.setCursor(Qt.CursorShape.PointingHandCursor)
            stop.clicked.connect(lambda *_: _send({"type": "input", "text": "/stop"}))

            layout = QVBoxLayout(panel)
            layout.setContentsMargins(14, 12, 14, 14)
            layout.setSpacing(10)
            layout.addLayout(head)
            layout.addWidget(divider)
            layout.addLayout(stats)
            layout.addStretch(1)
            layout.addWidget(stop)
            return panel

        @staticmethod
        def _stat_row(grid: QGridLayout, row: int, label: str) -> QLabel:
            key = QLabel(label)
            key.setObjectName("statKey")
            value = QLabel("0")
            value.setObjectName("statVal")
            value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            grid.addWidget(key, row, 0)
            grid.addWidget(value, row, 1)
            grid.setColumnStretch(0, 1)
            return value

        def _build_conversation(self) -> QFrame:
            panel = QFrame()
            panel.setObjectName("panel")

            tag = QLabel("Conversation")
            tag.setObjectName("sectionTag")
            self.dock_btn = QPushButton()
            self.dock_btn.setObjectName("iconBtn")
            self.dock_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.dock_btn.clicked.connect(lambda *_: self.toggle_dock())
            close = QPushButton("\u00d7")
            close.setObjectName("closeBtn")
            close.setCursor(Qt.CursorShape.PointingHandCursor)
            close.setToolTip("Close")
            close.clicked.connect(lambda *_: self.close())
            header = QHBoxLayout()
            header.setSpacing(6)
            header.addWidget(tag)
            header.addStretch(1)
            header.addWidget(self.dock_btn)
            header.addWidget(close)

            # Scrolling feed of message cards.
            self.scroll_area = QScrollArea()
            self.scroll_area.setWidgetResizable(True)
            self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)
            self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.scroll_area.viewport().setAutoFillBackground(False)
            self.scroll_area.installEventFilter(self)
            feed = QWidget()
            feed.setObjectName("feed")
            self.rows = QVBoxLayout(feed)
            self.rows.setContentsMargins(2, 4, 10, 4)
            self.rows.setSpacing(8)
            self.empty = QLabel("Your conversation will appear here.")
            self.empty.setObjectName("empty")
            self.rows.addWidget(self.empty, 0, Qt.AlignmentFlag.AlignHCenter)
            self.rows.addStretch(1)
            self.scroll_area.setWidget(feed)
            bar = self.scroll_area.verticalScrollBar()
            bar.rangeChanged.connect(self._on_range)
            bar.valueChanged.connect(self._on_value)

            # Composer.
            self.composer = QFrame()
            self.composer.setObjectName("composer")
            prompt = QLabel("\u203a")
            prompt.setObjectName("prompt")
            self.input = QLineEdit()
            self.input.setObjectName("input")
            self.input.setPlaceholderText("Message Kerstro...")
            self.input.returnPressed.connect(self.submit)
            self.input.installEventFilter(self)
            send = QPushButton("Send")
            send.setObjectName("send")
            send.setCursor(Qt.CursorShape.PointingHandCursor)
            send.clicked.connect(self.submit)
            row = QHBoxLayout(self.composer)
            row.setContentsMargins(14, 5, 5, 5)
            row.setSpacing(8)
            row.addWidget(prompt)
            row.addWidget(self.input, 1)
            row.addWidget(send)

            layout = QVBoxLayout(panel)
            layout.setContentsMargins(14, 10, 14, 12)
            layout.setSpacing(8)
            layout.addLayout(header)
            layout.addWidget(self.scroll_area, 1)
            layout.addWidget(self.composer)
            return panel

        # -- geometry / background -----------------------------------------
        def dock(self) -> None:
            screen = self.screen() or QGuiApplication.primaryScreen()
            if screen is None:
                return
            area = screen.availableGeometry()
            height = max(MIN_STRIP_HEIGHT, round(area.height() * STRIP_HEIGHT_FRACTION))
            top = area.top() if self._dock_top else area.bottom() - height + 1
            self.setGeometry(area.left(), top, area.width(), height)
            self.dock_btn.setText("\u25bc" if self._dock_top else "\u25b2")
            self.dock_btn.setToolTip("Dock to bottom" if self._dock_top else "Dock to top")
            self._rebuild_bg()
            self.update()

        def toggle_dock(self) -> None:
            self._dock_top = not self._dock_top
            self.dock()

        def _rebuild_bg(self) -> None:
            w, h = self.width(), self.height()
            if w <= 0 or h <= 0:
                return
            dpr = self.devicePixelRatioF()
            pm = QPixmap(int(w * dpr), int(h * dpr))
            pm.setDevicePixelRatio(dpr)
            p = QPainter(pm)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)

            base = QLinearGradient(0, 0, 0, h)
            base.setColorAt(0.0, QColor(BG_TOP))
            base.setColorAt(1.0, QColor(BG_BOTTOM))
            p.fillRect(0, 0, w, h, base)

            for cx, cy, tint in ((w * 0.12, 0.0, CYAN), (w * 0.9, float(h), MAGENTA)):
                bloom = QRadialGradient(cx, cy, w * 0.42)
                bloom.setColorAt(0.0, colour(tint, 40))
                bloom.setColorAt(1.0, colour(tint, 0))
                p.fillRect(0, 0, w, h, bloom)

            # Glowing edge on the side that faces the desktop.
            y = 1.0 if not self._dock_top else h - 2.0
            edge = QLinearGradient(0, 0, w, 0)
            edge.setColorAt(0.0, colour(CYAN, 0))
            edge.setColorAt(0.18, colour(CYAN))
            edge.setColorAt(0.55, colour(VIOLET))
            edge.setColorAt(0.85, colour(ORANGE))
            edge.setColorAt(1.0, colour(ORANGE, 0))
            for width, alpha in ((7, 22), (3.5, 50), (1.6, 255)):
                pen = QPen(edge, width)
                pen.setCapStyle(Qt.PenCapStyle.FlatCap)
                p.setPen(pen)
                p.setOpacity(alpha / 255)
                p.drawLine(QPointF(0, y), QPointF(w, y))
            p.setOpacity(1.0)

            # Chamfered side brackets, echoing the framing in the artwork.
            cut = 14
            for x, sign, tint in ((12.0, 1, ORANGE), (w - 12.0, -1, MAGENTA)):
                path = QPainterPath()
                path.moveTo(x + sign * cut, 16)
                path.lineTo(x, 16 + cut)
                path.lineTo(x, h - 16 - cut)
                path.lineTo(x + sign * cut, h - 16)
                for width, alpha in ((5, 40), (1.5, 210)):
                    p.setPen(QPen(colour(tint, alpha), width))
                    p.drawPath(path)
            p.end()
            self._bg = pm

        def paintEvent(self, _event: Any) -> None:
            if not self._bg.isNull():
                QPainter(self).drawPixmap(0, 0, self._bg)

        def resizeEvent(self, event: Any) -> None:
            super().resizeEvent(event)
            self._rebuild_bg()

        def showEvent(self, event: Any) -> None:
            super().showEvent(event)
            self.activateWindow()
            self.input.setFocus()

        # -- events from child widgets -------------------------------------
        def eventFilter(self, obj: Any, event: Any) -> bool:
            kind = event.type()
            if obj is self.scroll_area and kind == QEvent.Type.Resize:
                cap = self._bubble_cap()
                for bubble in self._bubbles:
                    bubble.set_cap(cap)
            elif obj is self.input and kind in (QEvent.Type.FocusIn, QEvent.Type.FocusOut):
                self.composer.setProperty("focused", kind == QEvent.Type.FocusIn)
                self.composer.style().unpolish(self.composer)
                self.composer.style().polish(self.composer)
            return super().eventFilter(obj, event)

        def _bubble_cap(self) -> int:
            return max(260, int((self.scroll_area.width() - 28) * BUBBLE_MAX_FRACTION))

        def _on_range(self, _low: int, high: int) -> None:
            if self._stick:
                self.scroll_area.verticalScrollBar().setValue(high)

        def _on_value(self, value: int) -> None:
            self._stick = value >= self.scroll_area.verticalScrollBar().maximum() - 6

        # -- chat behaviour --------------------------------------------------
        def _add_bubble(self, role: str, text: str = "") -> Bubble:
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
            bubble.set_cap(self._bubble_cap())  # after parenting, so styles apply
            if text:
                bubble.append(text)
            self._bubbles.append(bubble)
            if role in ("user", "assistant"):
                self._messages += 1
                self._refresh_stats()
            return bubble

        def submit(self, *_: Any) -> None:
            text = self.input.text().strip()
            if not text:
                return
            self.input.clear()
            self._stick = True
            self._add_bubble("user", text)
            _send({"type": "input", "text": text})

        def _set_status(
            self, text: str, state: Literal["ready", "working", "error"]
        ) -> None:
            tint = {"ready": CYAN, "working": ORANGE, "error": RED}[state]
            self.status.setStyleSheet(f"color: {tint};")
            label = f"\u25cf {text}"
            self.status.setText(
                self.status.fontMetrics().elidedText(label, Qt.TextElideMode.ElideRight, 124)
            )
            self.status.setToolTip(text)
            self.orb.set_mode("idle" if state == "ready" else state)

        def _refresh_stats(self) -> None:
            if self._working:
                self.stat_turn.setText(f"{time.monotonic() - self._turn_started:.1f}s")
            self.stat_messages.setText(str(self._messages))
            self.stat_chunks.setText(str(self._chunks))

        def apply_event(self, event: dict[str, Any]) -> None:
            kind = event.get("event")
            payload = event.get("payload")
            if kind == "quit":
                app = QApplication.instance()
                if app is not None:
                    app.quit()
            elif kind == "turn_started":
                self._working = True
                self._assistant = None
                self._chunks = 0
                self._turn_started = time.monotonic()
                self._clock.start()
                self._set_status("Working...", "working")
            elif kind == "chunk":
                text = payload.get("text", "") if isinstance(payload, dict) else str(payload or "")
                if self._assistant is None:
                    self._assistant = self._add_bubble("assistant")
                self._assistant.append(str(text))
                self._chunks += 1
            elif kind == "turn_done":
                self._working = False
                self._assistant = None
                self._refresh_stats()
                self._clock.stop()
                self._set_status("Ready", "ready")
            elif kind in {"notice", "status", "voice_error", "fatal"}:
                failed = kind in {"voice_error", "fatal"}
                self._set_status(str(payload), "error" if failed else ("working" if self._working else "ready"))
                if kind in {"notice", "fatal"}:
                    self._add_bubble("error" if kind == "fatal" else "notice", str(payload))

        def closeEvent(self, event: Any) -> None:
            _send({"type": "closed"})
            event.accept()

    app = QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(True)
    window = ChatWindow()
    window.show()

    def read_backend() -> None:
        try:
            for line in sys.stdin:
                try:
                    payload = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if payload.get("event") == "quit":
                    window.backend_event.emit({"event": "quit"})
                    return
                window.backend_event.emit(payload)
        finally:
            window.backend_event.emit({"event": "quit"})

    threading.Thread(target=read_backend, name="kerstro-frontend-reader", daemon=True).start()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(run())