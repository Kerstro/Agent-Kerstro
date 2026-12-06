"""Kerstro's unified chat and voice overlay."""

from __future__ import annotations

import json
import math
import sys
import threading
import time
from typing import Any


def configure_stdio() -> None:
    for stream in (sys.stdin, sys.stdout):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="replace")


def send_backend(payload: dict[str, Any]) -> None:
    if sys.stdout is None:
        return
    try:
        sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
        sys.stdout.flush()
    except (OSError, ValueError):
        pass


def run() -> int:
    configure_stdio()
    try:
        from PySide6.QtCore import (
            QEasingCurve,
            QParallelAnimationGroup,
            QPointF,
            QPropertyAnimation,
            QRect,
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
            QFrame,
            QGraphicsOpacityEffect,
            QHBoxLayout,
            QLabel,
            QLineEdit,
            QMenu,
            QPushButton,
            QScrollArea,
            QStackedLayout,
            QSystemTrayIcon,
            QVBoxLayout,
            QWidget,
        )
    except ImportError as exc:
        send_backend({"type": "error", "message": f"PySide6 is required: {exc}"})
        return 2

    class TaskOrb(QWidget):
        def __init__(self) -> None:
            super().__init__()
            self.setFixedSize(36, 36)
            self.angle = 0.0
            self.phase = 0.0
            self.mode = "ready"
            self.timer = QTimer(self)
            self.timer.setInterval(35)
            self.timer.timeout.connect(self.animate)
            self.timer.start()

        def animate(self) -> None:
            self.angle = (self.angle + (3.2 if self.mode == "working" else 0.9)) % 360
            self.phase = (self.phase + (0.09 if self.mode == "working" else 0.035)) % math.tau
            self.update()

        def set_mode(self, mode: str) -> None:
            self.mode = mode
            self.update()

        def paintEvent(self, event: Any) -> None:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            scale = min(self.width(), self.height()) / 62.0
            painter.translate(
                (self.width() - 62 * scale) / 2,
                (self.height() - 62 * scale) / 2,
            )
            painter.scale(scale, scale)
            center = QPointF(31, 31)

            halo = QRadialGradient(center, 29)
            halo.setColorAt(0.0, QColor(255, 255, 255, 115))
            halo.setColorAt(1.0, QColor(56, 189, 248, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(halo)
            painter.drawEllipse(center, 29, 29)

            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(255, 255, 255, 190), 2.2))
            painter.setBrush(QColor(255, 255, 255, 55))
            painter.drawEllipse(center, 22, 22)

            body = QRadialGradient(center.x() - 5, center.y() - 7, 22)
            body.setColorAt(0.0, QColor("#ffffff"))
            body.setColorAt(0.35, QColor("#38bdf8"))
            body.setColorAt(1.0, QColor("#1d4ed8"))
            painter.setPen(QPen(QColor(255, 255, 255, 230), 1.4))
            painter.setBrush(body)
            painter.drawEllipse(center, 16, 16)

            angle = math.radians(self.angle)
            orbit = QPointF(
                center.x() + 22 * math.cos(angle),
                center.y() + 22 * math.sin(angle),
            )

            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#ffffff"))
            painter.drawEllipse(orbit, 3.0, 3.0)
            painter.end()
            event.accept()

    class VoiceWave(QWidget):
        def __init__(self) -> None:
            super().__init__()
            self.setMinimumSize(80, 24)
            self.setMaximumHeight(30)
            self.level = 0.0
            self.enabled = False
            self.phase = 0.0
            self.timer = QTimer(self)
            self.timer.setInterval(36)
            self.timer.timeout.connect(self.animate)
            self.timer.start()

        def animate(self) -> None:
            self.phase = (self.phase + 0.16) % math.tau
            self.level *= 0.82
            if self.level < 0.012:
                self.level = 0.0
            self.update()

        def set_level(self, value: float) -> None:
            self.level = max(0.0, min(1.0, value))
            self.update()

        def set_enabled(self, enabled: bool) -> None:
            self.enabled = enabled
            if not enabled:
                self.level = 0.0
            self.update()

        def paintEvent(self, event: Any) -> None:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            count = 25
            mid = self.height() / 2
            span = max(1.0, self.width() - 8)
            step = span / count
            gradient = QLinearGradient(0, 0, self.width(), 0)
            gradient.setColorAt(0.0, QColor("#5eead4"))
            gradient.setColorAt(0.55, QColor("#8b9cff"))
            gradient.setColorAt(1.0, QColor("#ff7597"))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(gradient)
            for index in range(count):
                position = index / max(1, count - 1)
                wave = abs(math.sin(self.phase + index * 0.43))
                envelope = 0.32 + 0.68 * math.sin(math.pi * position)
                idle_motion = wave * (2.2 if self.enabled else 0.8)
                voice_motion = self.level * wave * 20.0
                height = max(2.0, (2.0 + idle_motion + voice_motion) * envelope)
                x = 4 + index * step
                painter.drawRoundedRect(
                    QRectF(x, mid - height / 2, max(1.6, step * 0.42), height),
                    2.0,
                    2.0,
                )
            painter.end()
            event.accept()

    class MessageBubble(QFrame):
        def __init__(self, role: str, text: str = "") -> None:
            super().__init__()
            self.setObjectName(f"message_{role}")
            self.setMaximumWidth(590)
            layout = QVBoxLayout(self)
            layout.setContentsMargins(15, 10, 15, 11)
            layout.setSpacing(5)
            self.title = QLabel(
                "YOU" if role == "user" else "KERSTRO" if role == "assistant" else role.upper()
            )
            self.title.setObjectName("messageTitle")
            self.body = QLabel(text)
            self.body.setObjectName("messageBody")
            self.body.setWordWrap(True)
            self.body.setTextFormat(Qt.TextFormat.PlainText)
            self.body.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextSelectableByMouse
            )
            layout.addWidget(self.title)
            layout.addWidget(self.body)

        def append(self, text: str) -> None:
            self.body.setText(self.body.text() + text)

    class ChatOverlay(QWidget):
        backend_event = Signal(object)

        def __init__(self) -> None:
            super().__init__()
            self.setWindowTitle("Kerstro")
            self.setWindowFlags(
                Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.WindowStaysOnTopHint
                | Qt.WindowType.Tool
            )
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
            self.setMinimumSize(560, 340)

            self.voice_enabled = False
            self.voice_mode = "wake"
            self.voice_level = 0.0
            self.working = False
            self.status_text = "READY"
            self.turn_started = 0.0
            self.current_reply: MessageBubble | None = None
            self.messages: list[MessageBubble] = []
            self._expanded_geometry: QRect | None = None
            self._expanded_minimum_size = (560, 340)
            self._animation: QParallelAnimationGroup | None = None
            self._has_dropped = False
            self.drag_offset: QPointF | None = None
            self.tray_voice_action: Any | None = None

            self._build_ui()
            self.update_voice_mode_label()
            self.backend_event.connect(self.apply_event)
            self.clock = QTimer(self)
            self.clock.setInterval(80)
            self.clock.timeout.connect(self.refresh_working_state)
            self.visualizer_clock = QTimer(self)
            self.visualizer_clock.setInterval(36)
            self.visualizer_clock.timeout.connect(self.update)
            self.visualizer_clock.start()

            self.setStyleSheet(
                """
                QWidget {
                    color: #eef4ff;
                    font-family: "Segoe UI", "Inter", sans-serif;
                    font-size: 13px;
                }
                QLabel { background: transparent; }
                #brandMark {
                    color: #101725; background: #dce8ff; border-radius: 14px;
                    font-size: 16px; font-weight: 900; min-width: 34px;
                    max-width: 34px; min-height: 34px; max-height: 34px;
                }
                #brandName { font-size: 17px; font-weight: 750; color: #f7f9ff; }
                #brandCaption {
                    color: #8594ae; font-size: 9px; font-weight: 700;
                    letter-spacing: 1.4px;
                }
                #status {
                    color: #8debd9; font-size: 10px; font-weight: 700;
                    letter-spacing: 1px;
                }
                #voiceCaption {
                    color: #a7b3c9; font-size: 9px; font-weight: 700;
                    letter-spacing: 1px;
                }
                #voiceButton, #modeButton, #closeButton, #interruptButton {
                    border-radius: 12px; padding: 9px 13px; font-size: 10px;
                    font-weight: 750; letter-spacing: 0.4px;
                }
                #voiceButton {
                    background: rgba(124, 145, 180, 0.10);
                    border: 1px solid rgba(185, 202, 232, 0.17);
                    color: #aab8cf;
                }
                #voiceButton:checked {
                    background: rgba(94, 234, 212, 0.13);
                    border: 1px solid rgba(94, 234, 212, 0.44);
                    color: #86f3df;
                }
                #modeButton {
                    background: rgba(143, 157, 255, 0.09);
                    border: 1px solid rgba(143, 157, 255, 0.24);
                    color: #bbc4ff;
                }
                #closeButton {
                    background: rgba(255,255,255,0.055);
                    border: 1px solid rgba(210,222,247,0.12);
                    color: #aab6cb; min-width: 30px; max-width: 30px;
                    min-height: 30px; max-height: 30px; padding: 0;
                }
                #closeButton:hover { color: #ff91a8; }
                #conversation {
                    background: rgba(9, 15, 26, 0.26);
                    border: 1px solid rgba(174, 193, 225, 0.10);
                    border-radius: 20px;
                }
                #feed, QScrollArea { background: transparent; border: none; }
                QScrollBar:vertical {
                    background: transparent; width: 5px; margin: 3px 0;
                }
                QScrollBar::handle:vertical {
                    background: rgba(185, 202, 232, 0.25);
                    border-radius: 2px; min-height: 24px;
                }
                QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                    height: 0;
                }
                #emptyState {
                    color: #8695ae; font-size: 13px; padding: 32px 12px;
                }
                #message_user {
                    background: rgba(77, 116, 189, 0.22);
                    border: 1px solid rgba(129, 166, 236, 0.25);
                    border-radius: 16px;
                }
                #message_assistant {
                    background: rgba(22, 31, 48, 0.77);
                    border: 1px solid rgba(173, 194, 229, 0.12);
                    border-radius: 16px;
                }
                #message_notice {
                    background: rgba(251, 191, 36, 0.08);
                    border: 1px solid rgba(251, 191, 36, 0.23);
                    border-radius: 13px;
                }
                #message_error {
                    background: rgba(251, 113, 133, 0.10);
                    border: 1px solid rgba(251, 113, 133, 0.27);
                    border-radius: 13px;
                }
                #messageTitle {
                    color: #93a6c4; font-size: 9px; font-weight: 800;
                    letter-spacing: 0.9px;
                }
                #messageBody { color: #edf2fb; font-size: 13px; }
                #composer {
                    background: rgba(16, 24, 39, 0.90);
                    border: 1px solid rgba(176, 196, 230, 0.17);
                    border-radius: 17px;
                }
                #promptInput {
                    color: #f0f5ff; background: transparent; border: none;
                    padding: 10px 6px; font-size: 13px;
                    selection-background-color: #3c7286;
                }
                #sendButton {
                    color: #10221f; background: #a9f3e5; border: none;
                    border-radius: 12px; padding: 9px 17px;
                    font-size: 10px; font-weight: 800;
                }
                #sendButton:hover { background: #d0fff5; }
                #hint { color: #71819b; font-size: 9px; }
                #compactStatus { color: #e8effb; font-weight: 750; }
                #compactMeta { color: #a2b1c9; font-size: 11px; }
                #interruptButton {
                    color: #ff9aab; background: rgba(251, 113, 133, 0.10);
                    border: 1px solid rgba(251, 113, 133, 0.25);
                }
                """
            )
            self.reposition()
            send_backend({"type": "ready"})

        def _build_ui(self) -> None:
            root = QStackedLayout(self)
            root.setContentsMargins(0, 0, 0, 0)
            root.setStackingMode(QStackedLayout.StackingMode.StackAll)

            self.expanded = QWidget(self)
            expanded_layout = QVBoxLayout(self.expanded)
            expanded_layout.setContentsMargins(24, 48, 24, 18)
            expanded_layout.setSpacing(13)

            header = QHBoxLayout()
            header.setSpacing(11)
            mark = QLabel("K")
            mark.setObjectName("brandMark")
            mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
            heading = QVBoxLayout()
            heading.setSpacing(2)
            title = QLabel("Kerstro")
            title.setObjectName("brandName")
            caption = QLabel("GEMINI  ·  PERSONAL AI")
            caption.setObjectName("brandCaption")
            self.provider_caption = caption
            heading.addWidget(title)
            heading.addWidget(caption)
            header.addWidget(mark)
            header.addLayout(heading)
            header.addStretch(1)

            self.mode_button = QPushButton()
            self.mode_button.setObjectName("modeButton")
            self.mode_button.setCursor(Qt.CursorShape.PointingHandCursor)
            self.mode_button.clicked.connect(self.cycle_voice_mode)
            header.addWidget(self.mode_button)

            self.voice_button = QPushButton("VOICE OFF")
            self.voice_button.setObjectName("voiceButton")
            self.voice_button.setCheckable(True)
            self.voice_button.setCursor(Qt.CursorShape.PointingHandCursor)
            self.voice_button.setToolTip("Enable or disable microphone input")
            self.voice_button.toggled.connect(self.send_voice_state)
            header.addWidget(self.voice_button)

            close = QPushButton("×")
            close.setObjectName("closeButton")
            close.setCursor(Qt.CursorShape.PointingHandCursor)
            close.setToolTip("Exit Kerstro")
            close.clicked.connect(self.close)
            header.addWidget(close)
            expanded_layout.addLayout(header)

            signal_row = QHBoxLayout()
            self.status = QLabel("READY")
            self.status.setObjectName("status")
            signal_row.addWidget(self.status)
            signal_row.addStretch(1)
            activity_label = QLabel("VOICE ACTIVITY")
            activity_label.setObjectName("voiceCaption")
            signal_row.addWidget(activity_label)
            self.wave = VoiceWave()
            self.wave.setFixedWidth(116)
            signal_row.addWidget(self.wave)
            self.voice_caption = QLabel("MIC OFF")
            self.voice_caption.setObjectName("voiceCaption")
            self.voice_caption.setMinimumWidth(74)
            signal_row.addWidget(self.voice_caption)
            expanded_layout.addLayout(signal_row)

            self.conversation = QFrame()
            self.conversation.setObjectName("conversation")
            conversation_layout = QVBoxLayout(self.conversation)
            conversation_layout.setContentsMargins(12, 12, 10, 12)
            self.chat_scroll = QScrollArea()
            self.chat_scroll.setWidgetResizable(True)
            self.chat_scroll.setFrameShape(QFrame.Shape.NoFrame)
            self.chat_scroll.setHorizontalScrollBarPolicy(
                Qt.ScrollBarPolicy.ScrollBarAlwaysOff
            )
            self.chat_scroll.setAutoFillBackground(False)
            self.feed = QWidget()
            self.feed.setObjectName("feed")
            self.messages_layout = QVBoxLayout(self.feed)
            self.messages_layout.setContentsMargins(4, 3, 8, 3)
            self.messages_layout.setSpacing(10)
            self.empty_state = QLabel(
                "A clear signal. Ask anything, or turn on voice to speak naturally."
            )
            self.empty_state.setObjectName("emptyState")
            self.empty_state.setWordWrap(True)
            self.empty_state.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.messages_layout.addWidget(self.empty_state)
            self.messages_layout.addStretch(1)
            self.chat_scroll.setWidget(self.feed)
            self.chat_scroll.verticalScrollBar().rangeChanged.connect(
                lambda *_: QTimer.singleShot(0, self.scroll_to_bottom)
            )
            conversation_layout.addWidget(self.chat_scroll)
            expanded_layout.addWidget(self.conversation, 1)

            self.composer = QFrame()
            self.composer.setObjectName("composer")
            composer_layout = QHBoxLayout(self.composer)
            composer_layout.setContentsMargins(14, 4, 6, 4)
            composer_layout.setSpacing(9)
            prompt = QLabel("✳")
            prompt.setStyleSheet("color:#a9f3e5;font-size:16px;font-weight:700;")
            composer_layout.addWidget(prompt)
            self.input = QLineEdit()
            self.input.setObjectName("promptInput")
            self.input.setPlaceholderText("Message Kerstro…")
            self.input.returnPressed.connect(self.submit)
            composer_layout.addWidget(self.input, 1)
            send = QPushButton("Send  ↗")
            send.setObjectName("sendButton")
            send.setCursor(Qt.CursorShape.PointingHandCursor)
            send.clicked.connect(self.submit)
            composer_layout.addWidget(send)
            expanded_layout.addWidget(self.composer)

            footer = QHBoxLayout()
            self.voice_hint = QLabel("Voice is off · microphone stays inactive")
            self.voice_hint.setObjectName("hint")
            footer.addWidget(self.voice_hint)
            footer.addStretch(1)
            footer_note = QLabel("ENTER SENDS  ·  STOP APPEARS WHILE WORKING")
            footer_note.setObjectName("hint")
            footer.addWidget(footer_note)
            expanded_layout.addLayout(footer)
            root.addWidget(self.expanded)
            self._expanded_opacity = QGraphicsOpacityEffect(self.expanded)
            self.expanded.setGraphicsEffect(self._expanded_opacity)

            self.compact = QWidget(self)
            compact_layout = QHBoxLayout(self.compact)
            compact_layout.setContentsMargins(18, 30, 18, 8)
            compact_layout.setSpacing(9)
            self.orb = TaskOrb()
            compact_layout.addWidget(self.orb)
            compact_labels = QVBoxLayout()
            compact_labels.setSpacing(3)
            self.compact_status = QLabel("WORKING")
            self.compact_status.setObjectName("compactStatus")
            self.compact_meta = QLabel("Kerstro is thinking")
            self.compact_meta.setObjectName("compactMeta")
            compact_labels.addWidget(self.compact_status)
            compact_labels.addWidget(self.compact_meta)
            compact_layout.addLayout(compact_labels)
            self.compact_wave = VoiceWave()
            self.compact_wave.setFixedWidth(92)
            compact_layout.addWidget(self.compact_wave)
            compact_layout.addStretch(1)
            self.elapsed = QLabel("0.0s")
            self.elapsed.setObjectName("compactMeta")
            compact_layout.addWidget(self.elapsed)
            interrupt = QPushButton("STOP")
            interrupt.setObjectName("interruptButton")
            interrupt.setCursor(Qt.CursorShape.PointingHandCursor)
            interrupt.clicked.connect(
                lambda *_: send_backend({"type": "input", "text": "/stop"})
            )
            compact_layout.addWidget(interrupt)
            self.compact.hide()
            root.addWidget(self.compact)
            self._compact_opacity = QGraphicsOpacityEffect(self.compact)
            self.compact.setGraphicsEffect(self._compact_opacity)
            root.setCurrentWidget(self.expanded)

        def reposition(self) -> None:
            screen = self.screen() or QApplication.primaryScreen()
            if screen is None:
                return
            area = screen.availableGeometry()
            width = min(max(560, round(area.width() * 0.38)), 720, area.width() - 24)
            height = min(max(340, round(area.height() * 0.40)), 440, area.height() - 24)
            left = area.left() + (area.width() - width) // 2
            top = area.top() + 12
            self._expanded_geometry = QRect(left, top, width, height)
            self._expanded_minimum_size = (min(560, width), min(340, height))
            if self.working:
                self._animate_geometry(self.compact_geometry())
            else:
                self.setMinimumSize(*self._expanded_minimum_size)
                self.setGeometry(self._expanded_geometry)

        def compact_geometry(self) -> QRect:
            target = self._expanded_geometry or self.geometry()
            width = min(target.width(), 440)
            return QRect(
                target.x() + (target.width() - width) // 2,
                target.y(),
                width,
                84,
            )

        def _animate_geometry(self, target: QRect, duration: int = 260) -> None:
            if self._animation is not None:
                self._animation.stop()
            animation = QParallelAnimationGroup(self)
            geometry = QPropertyAnimation(self, b"geometry", animation)
            geometry.setDuration(duration)
            geometry.setStartValue(self.geometry())
            geometry.setEndValue(target)
            geometry.setEasingCurve(QEasingCurve.Type.OutCubic)
            animation.addAnimation(geometry)
            self._animation = animation
            animation.start()

        def _transition_view(
            self,
            entering: QWidget,
            leaving: QWidget,
            target: QRect,
            minimum_size_after: tuple[int, int] | None = None,
        ) -> None:
            if self._animation is not None:
                self._animation.stop()
            entering_effect = (
                self._compact_opacity if entering is self.compact else self._expanded_opacity
            )
            leaving_effect = (
                self._compact_opacity if leaving is self.compact else self._expanded_opacity
            )
            entering_effect.setOpacity(0.0)
            entering.show()
            entering.raise_()

            animation = QParallelAnimationGroup(self)
            geometry = QPropertyAnimation(self, b"geometry", animation)
            geometry.setDuration(300)
            geometry.setStartValue(self.geometry())
            geometry.setEndValue(target)
            geometry.setEasingCurve(QEasingCurve.Type.InOutCubic)
            fade_in = QPropertyAnimation(entering_effect, b"opacity", animation)
            fade_in.setDuration(220)
            fade_in.setStartValue(0.0)
            fade_in.setEndValue(1.0)
            fade_in.setEasingCurve(QEasingCurve.Type.InOutCubic)
            fade_out = QPropertyAnimation(leaving_effect, b"opacity", animation)
            fade_out.setDuration(180)
            fade_out.setStartValue(leaving_effect.opacity())
            fade_out.setEndValue(0.0)
            fade_out.setEasingCurve(QEasingCurve.Type.InOutCubic)
            animation.addAnimation(geometry)
            animation.addAnimation(fade_in)
            animation.addAnimation(fade_out)
            def finish_transition() -> None:
                leaving.hide()
                leaving_effect.setOpacity(1.0)
                if minimum_size_after is not None:
                    self.setMinimumSize(*minimum_size_after)

            animation.finished.connect(finish_transition)
            self._animation = animation
            animation.start()

        def showEvent(self, event: Any) -> None:
            super().showEvent(event)
            if not self._has_dropped and self._expanded_geometry is not None:
                target = self._expanded_geometry
                self.setGeometry(
                    QRect(
                        target.x(),
                        target.y() - target.height() + 32,
                        target.width(),
                        target.height(),
                    )
                )
                self._animate_geometry(target, 380)
                self._has_dropped = True
            self.activateWindow()
            self.input.setFocus()

        def paintEvent(self, event: Any) -> None:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            w, h = self.width(), self.height()
            cx = w / 2.0

            path = QPainterPath()
            path.moveTo(24, 2)
            path.lineTo(cx - 100, 2)
            path.cubicTo(cx - 82, 2, cx - 86, 17, cx - 69, 26)
            path.cubicTo(cx - 49, 39, cx + 49, 39, cx + 69, 26)
            path.cubicTo(cx + 86, 17, cx + 82, 2, cx + 100, 2)
            path.lineTo(w - 24, 2)
            path.cubicTo(w - 9, 2, w - 2, 9, w - 2, 24)
            path.lineTo(w - 2, h - 24)
            path.cubicTo(w - 2, h - 9, w - 9, h - 2, w - 24, h - 2)
            path.lineTo(24, h - 2)
            path.cubicTo(9, h - 2, 2, h - 9, 2, h - 24)
            path.lineTo(2, 24)
            path.cubicTo(2, 9, 9, 2, 24, 2)
            path.closeSubpath()

            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(9, 15, 27, 247))
            painter.drawPath(path)

            interior = QLinearGradient(0, 0, w * 0.8, h)
            interior.setColorAt(0.0, QColor(22, 37, 61, 110))
            interior.setColorAt(0.5, QColor(10, 18, 31, 38))
            interior.setColorAt(1.0, QColor(28, 29, 55, 80))
            painter.setBrush(interior)
            painter.drawPath(path)

            edge = QLinearGradient(0, 0, w, h)
            edge.setColorAt(0.0, QColor(122, 172, 245, 110))
            edge.setColorAt(0.5, QColor(170, 190, 228, 50))
            edge.setColorAt(1.0, QColor(114, 132, 205, 86))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(edge, 1.2))
            painter.drawPath(path)

            notch = QPainterPath()
            notch.moveTo(cx - 100, 3)
            notch.cubicTo(cx - 82, 3, cx - 86, 18, cx - 69, 27)
            notch.cubicTo(cx - 49, 40, cx + 49, 40, cx + 69, 27)
            notch.cubicTo(cx + 86, 18, cx + 82, 3, cx + 100, 3)
            glow = QLinearGradient(cx - 100, 0, cx + 100, 0)
            glow.setColorAt(0.0, QColor(255, 105, 139, 90))
            glow.setColorAt(0.5, QColor(255, 126, 172, 220))
            glow.setColorAt(1.0, QColor(126, 155, 255, 130))
            glow_pen = QPen(glow, 2.0)
            glow_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(glow_pen)
            painter.drawPath(notch)

            glow_area = QRadialGradient(QPointF(cx, 22), 102)
            glow_area.setColorAt(0.0, QColor(255, 87, 144, 32 + int(self.voice_level * 64)))
            glow_area.setColorAt(1.0, QColor(255, 87, 144, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(glow_area)
            painter.drawEllipse(QRectF(cx - 100, 1, 200, 48))

            for row in range(3):
                for column in range(15):
                    offset = (column - 7) / 7.0
                    x = cx + offset * 68
                    curve = 20 + 10 * (1.0 - offset * offset)
                    y = 10 + row * 7
                    if y <= curve:
                        shimmer = (math.sin(self.voice_level * 12 + column + row) + 1) / 2
                        color = QColor(255, 148, 183, int(28 + shimmer * 95))
                        painter.setBrush(color)
                        painter.drawEllipse(QPointF(x, y), 1.1 + shimmer * 0.6, 1.1 + shimmer * 0.6)

            painter.end()
            event.accept()

        def add_message(self, role: str, text: str = "") -> MessageBubble:
            self.empty_state.hide()
            bubble = MessageBubble(role, text)
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            if role in {"user", "error"}:
                row.addStretch(1)
                row.addWidget(bubble)
            else:
                row.addWidget(bubble)
                row.addStretch(1)
            self.messages_layout.insertLayout(self.messages_layout.count() - 1, row)
            self.messages.append(bubble)
            QTimer.singleShot(0, self.scroll_to_bottom)
            return bubble

        def scroll_to_bottom(self) -> None:
            bar = self.chat_scroll.verticalScrollBar()
            bar.setValue(bar.maximum())

        def submit(self, *_: Any) -> None:
            text = self.input.text().strip()
            if not text:
                return
            self.input.clear()
            self.add_message("user", text)
            send_backend({"type": "input", "text": text})

        def send_voice_state(self, enabled: bool) -> None:
            send_backend(
                {
                    "type": "voice_toggle",
                    "enabled": enabled,
                    "mode": self.voice_mode,
                }
            )

        def cycle_voice_mode(self, *_: Any) -> None:
            self.voice_mode = (
                "push_to_talk" if self.voice_mode == "wake" else "wake"
            )
            self.update_voice_mode_label()
            send_backend(
                {
                    "type": "voice_toggle",
                    "enabled": self.voice_enabled,
                    "mode": self.voice_mode,
                }
            )

        def update_voice_mode_label(self) -> None:
            label = "WAKE WORD" if self.voice_mode == "wake" else "HOLD TO TALK"
            self.mode_button.setText(label)
            self.mode_button.setToolTip(
                "Switch to push-to-talk" if self.voice_mode == "wake" else "Switch to wake word"
            )
            key_hint = "Say “Castro” or “Kest” to speak" if self.voice_mode == "wake" else "Hold Right Ctrl to speak"
            self.voice_hint.setText(
                key_hint if self.voice_enabled else "Voice is off · microphone stays inactive"
            )

        @Slot(object)
        def apply_event(self, event: dict[str, Any]) -> None:
            kind = event.get("event")
            payload = event.get("payload")

            if kind == "quit":
                app = QApplication.instance()
                if app is not None:
                    app.quit()
            elif kind == "provider_state":
                if isinstance(payload, dict):
                    provider = str(payload.get("name", "gemini")).upper()
                    model = str(payload.get("model", "")).upper()
                    suffix = f"  ·  {model}" if model else ""
                    self.provider_caption.setText(f"{provider}{suffix}")
            elif kind == "voice_state":
                if isinstance(payload, dict):
                    self.voice_enabled = bool(payload.get("enabled"))
                    self.voice_mode = str(payload.get("mode", self.voice_mode))
                else:
                    self.voice_enabled = bool(payload)
                self.voice_button.blockSignals(True)
                self.voice_button.setChecked(self.voice_enabled)
                self.voice_button.setText(
                    "VOICE ON" if self.voice_enabled else "VOICE OFF"
                )
                self.voice_button.blockSignals(False)
                self.wave.set_enabled(self.voice_enabled)
                self.compact_wave.set_enabled(self.voice_enabled)
                self.voice_caption.setText(
                    "LISTENING" if self.voice_enabled else "MIC OFF"
                )
                if self.tray_voice_action is not None:
                    self.tray_voice_action.blockSignals(True)
                    self.tray_voice_action.setChecked(self.voice_enabled)
                    self.tray_voice_action.setText(
                        "Disable voice mode" if self.voice_enabled else "Enable voice mode"
                    )
                    self.tray_voice_action.blockSignals(False)
                self.update_voice_mode_label()
            elif kind == "voice_activity":
                self.voice_level = max(0.0, min(1.0, float(payload or 0.0)))
                self.wave.set_level(self.voice_level)
                self.compact_wave.set_level(self.voice_level)
                if self.voice_enabled:
                    self.voice_caption.setText(
                        "VOICE IN" if self.voice_level >= 0.08 else "LISTENING"
                    )
                self.update()
            elif kind == "transcript":
                self.add_message("user", str(payload or ""))
            elif kind == "turn_started":
                self.working = True
                self.current_reply = None
                self.turn_started = time.monotonic()
                self.clock.start()
                self.status.setText("WORKING")
                self.orb.set_mode("working")
                self.compact_status.setText("WORKING")
                self.compact_meta.setText("Kerstro is thinking")
                self.compact_wave.set_enabled(self.voice_enabled)
                self.setMinimumSize(360, 84)
                self._transition_view(
                    self.compact, self.expanded, self.compact_geometry()
                )
            elif kind == "chunk":
                text = (
                    str(payload.get("text", ""))
                    if isinstance(payload, dict)
                    else str(payload or "")
                )
                if self.current_reply is None:
                    self.current_reply = self.add_message("assistant")
                self.current_reply.append(text)
                self.scroll_to_bottom()
            elif kind == "turn_done":
                self.working = False
                self.clock.stop()
                self.status.setText("READY")
                self.orb.set_mode("ready")
                if self._expanded_geometry is not None:
                    self._transition_view(
                        self.expanded,
                        self.compact,
                        self._expanded_geometry,
                        minimum_size_after=self._expanded_minimum_size,
                    )
            elif kind in {"notice", "status", "voice_error", "fatal"}:
                text = str(payload or "")
                self.status.setText(
                    "VOICE ISSUE" if kind == "voice_error" else "ATTENTION" if kind == "fatal" else "READY" if not self.working else "WORKING"
                )
                self.status.setToolTip(text)
                if kind in {"notice", "voice_error", "fatal"}:
                    self.add_message(
                        "error" if kind in {"voice_error", "fatal"} else "notice",
                        text,
                    )

        def refresh_working_state(self) -> None:
            if not self.working:
                return
            elapsed = max(0.0, time.monotonic() - self.turn_started)
            self.elapsed.setText(f"{elapsed:.1f}s")
            self.compact_meta.setText(
                "Kerstro is speaking" if self.voice_enabled else "Kerstro is thinking"
            )

        def mousePressEvent(self, event: Any) -> None:
            if event.button() == Qt.MouseButton.LeftButton:
                self.drag_offset = event.globalPosition() - self.frameGeometry().topLeft()
                event.accept()

        def mouseMoveEvent(self, event: Any) -> None:
            if (
                self.drag_offset is not None
                and event.buttons() & Qt.MouseButton.LeftButton
            ):
                self.move(
                    (event.globalPosition() - self.drag_offset).toPoint()
                )
                event.accept()

        def mouseReleaseEvent(self, event: Any) -> None:
            if event.button() == Qt.MouseButton.LeftButton:
                self.drag_offset = None

        def closeEvent(self, event: Any) -> None:
            send_backend({"type": "input", "text": "/exit"})
            event.accept()
            QTimer.singleShot(0, QApplication.quit)

    app = QApplication(sys.argv[:1])
    app.setApplicationName("Kerstro")
    app.setQuitOnLastWindowClosed(False)

    window = ChatOverlay()
    tray = QSystemTrayIcon(app)
    pixmap = QPixmap(32, 32)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#a9f3e5"))
    painter.drawEllipse(3, 3, 26, 26)
    painter.setBrush(QColor("#142033"))
    painter.drawEllipse(10, 10, 12, 12)
    painter.end()
    tray.setIcon(QIcon(pixmap))
    tray.setToolTip("Kerstro · AI assistant")
    menu = QMenu()
    open_action = menu.addAction("Open Kerstro")
    open_action.triggered.connect(
        lambda: (window.show(), window.raise_(), window.activateWindow())
    )
    voice_action = menu.addAction("Enable voice mode")
    voice_action.setCheckable(True)
    voice_action.toggled.connect(
        lambda enabled: window.voice_button.setChecked(enabled)
    )
    quit_action = menu.addAction("Quit Kerstro")

    def quit_application() -> None:
        send_backend({"type": "input", "text": "/exit"})
        app.quit()

    quit_action.triggered.connect(quit_application)
    tray.setContextMenu(menu)

    def activate_tray(reason: Any) -> None:
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            window.show()
            window.raise_()
            window.activateWindow()

    tray.activated.connect(activate_tray)
    window.tray_voice_action = voice_action
    tray.show()
    window.show()

    def read_backend() -> None:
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
        name="kerstro-ui-backend-reader",
        daemon=True,
    ).start()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(run())
