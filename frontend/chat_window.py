"""Small floating PySide6 chat window for the Kerstro backend."""

from __future__ import annotations

import json
import sys
from typing import Any


def _send(payload: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def run() -> int:
    try:
        from PySide6.QtCore import Qt, Signal
        from PySide6.QtWidgets import (
            QApplication,
            QHBoxLayout,
            QLabel,
            QLineEdit,
            QPushButton,
            QTextBrowser,
            QVBoxLayout,
            QWidget,
        )
    except ImportError as exc:
        _send({"type": "error", "message": f"Floating UI requires PySide6: {exc}"})
        return 2

    class ChatWindow(QWidget):
        backend_event = Signal(dict)

        def __init__(self) -> None:
            super().__init__()
            self.setWindowTitle("Kerstro")
            self.setWindowFlags(
                Qt.WindowType.Tool
                | Qt.WindowType.WindowStaysOnTopHint
                | Qt.WindowType.WindowCloseButtonHint
            )
            self.resize(430, 560)
            self.setMinimumSize(360, 420)
            self._working = False
            self._assistant_started = False

            title = QLabel("Kerstro")
            title.setObjectName("title")
            self.status = QLabel("Ready")
            self.status.setObjectName("status")
            stop = QPushButton("Stop")
            stop.clicked.connect(lambda: _send({"type": "input", "text": "/stop"}))
            header = QHBoxLayout()
            header.addWidget(title)
            header.addWidget(self.status, 1)
            header.addWidget(stop)

            self.transcript = QTextBrowser()
            self.transcript.setOpenExternalLinks(False)
            self.transcript.setPlaceholderText("Your conversation will appear here.")
            self.input = QLineEdit()
            self.input.setPlaceholderText("Message Kerstro...")
            self.input.returnPressed.connect(self.submit)
            send = QPushButton("Send")
            send.clicked.connect(self.submit)
            composer = QHBoxLayout()
            composer.addWidget(self.input, 1)
            composer.addWidget(send)

            layout = QVBoxLayout(self)
            layout.addLayout(header)
            layout.addWidget(self.transcript, 1)
            layout.addLayout(composer)
            self.setStyleSheet(
                """
                QWidget { background: #17191f; color: #f3f4f6; }
                #title { font-size: 18px; font-weight: 700; }
                #status { color: #9ca3af; }
                QTextBrowser, QLineEdit { background: #232630; border: 1px solid #3b4252; border-radius: 8px; padding: 8px; }
                QPushButton { background: #4f46e5; border: 0; border-radius: 7px; padding: 8px 12px; }
                QPushButton:hover { background: #6366f1; }
                """
            )
            self.backend_event.connect(self.apply_event)
            _send({"type": "ready"})

        def submit(self) -> None:
            text = self.input.text().strip()
            if not text:
                return
            self.input.clear()
            self.transcript.append(f"<b>You</b><br>{_escape(text)}")
            _send({"type": "input", "text": text})

        def apply_event(self, event: dict[str, Any]) -> None:
            kind = event.get("event")
            payload = event.get("payload")
            if kind == "quit":
                QApplication.instance().quit()
            elif kind == "turn_started":
                self._working = True
                self._assistant_started = False
                self.status.setText("Working...")
            elif kind == "chunk":
                if not self._assistant_started:
                    self.transcript.append("<b>Kerstro</b>")
                    self._assistant_started = True
                self.transcript.insertPlainText(str(payload.get("text", "")))
                self.transcript.ensureCursorVisible()
            elif kind == "turn_done":
                self._working = False
                self.status.setText("Ready")
                if self._assistant_started:
                    self.transcript.append("")
            elif kind in {"notice", "status", "voice_error", "fatal"}:
                self.status.setText(str(payload))
                if kind in {"notice", "fatal"}:
                    self.transcript.append(f"<i>{_escape(str(payload))}</i>")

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

    import threading

    threading.Thread(target=read_backend, name="kerstro-frontend-reader", daemon=True).start()
    return app.exec()


def _escape(value: str) -> str:
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace("\n", "<br>")
    )


if __name__ == "__main__":
    raise SystemExit(run())
