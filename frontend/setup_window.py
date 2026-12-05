"""First-launch setup for provider and voice preferences."""

from __future__ import annotations

import re
import sys
from pathlib import Path


def run_setup(root: Path) -> bool:
    """Show a first-run dialog, save choices, and return whether to continue."""
    try:
        from PySide6.QtWidgets import (
            QApplication,
            QComboBox,
            QDialog,
            QFormLayout,
            QLabel,
            QLineEdit,
            QPushButton,
            QVBoxLayout,
        )
    except ImportError:
        print("Install dependencies with: python -m pip install -r requirements.txt")
        return False

    app = QApplication.instance() or QApplication(sys.argv[:1])
    dialog = QDialog()
    dialog.setWindowTitle("Welcome to Kerstro 2.0")
    dialog.setMinimumWidth(500)
    dialog.setStyleSheet("""
        QDialog { background: #101722; color: #e7edf5; }
        QLabel { color: #c7d2df; font-size: 13px; }
        QLineEdit, QComboBox {
            background: #192433; border: 1px solid #34475d; border-radius: 7px;
            padding: 9px; color: #f3f6fa; min-height: 20px;
        }
        QPushButton {
            background: #67d5c2; color: #10201f; border: 0; border-radius: 8px;
            padding: 11px 18px; font-weight: 700;
        }
        QPushButton:hover { background: #8ce5d5; }
    """)
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(28, 25, 28, 25)
    layout.setSpacing(17)
    title = QLabel("Set up Kerstro 2.0")
    title.setStyleSheet("font-size: 24px; font-weight: 700; color: #f4f7fa")
    layout.addWidget(title)
    intro = QLabel(
        "Choose an AI provider to get started. You can edit provider settings later."
    )
    intro.setWordWrap(True)
    layout.addWidget(intro)
    form = QFormLayout()
    provider = QComboBox()
    provider.addItem("Ollama (local, free)", "ollama")
    provider.addItem("Gemini (Google AI Studio)", "gemini")
    provider.addItem("Groq (hosted free tier)", "groq")
    provider.setCurrentIndex(1)
    defaults = {
        "ollama": ("llama3.2:3b", "Optional; Ollama runs on this PC"),
        "gemini": ("gemini-3.1-flash-lite", "Paste your Google AI Studio key"),
        "groq": ("openai/gpt-oss-20b", "Paste your Groq API key"),
    }
    model = QLineEdit(defaults["gemini"][0])
    key = QLineEdit()
    key.setEchoMode(QLineEdit.EchoMode.Password)
    key.setPlaceholderText(defaults["gemini"][1])
    key_label = QLabel("Gemini API key")

    def update_provider(index: int) -> None:
        selected = str(provider.itemData(index))
        if model.text().strip() in {value[0] for value in defaults.values()}:
            model.setText(defaults[selected][0])
        key.setPlaceholderText(defaults[selected][1])
        key.setEnabled(selected != "ollama")
        key_label.setText({"ollama": "Provider key", "gemini": "Gemini API key", "groq": "Groq API key"}[selected])

    provider.currentIndexChanged.connect(update_provider)
    update_provider(provider.currentIndex())
    form.addRow("AI provider", provider)
    form.addRow("Model", model)
    form.addRow(key_label, key)
    layout.addLayout(form)
    note = QLabel(
        "Gemini is selected by default and needs an internet connection and your Google AI Studio key. "
        "Groq also offers a hosted API tier. Ollama runs locally after you install it and download a model. "
        "Cloud providers receive the prompts you send to them."
    )
    note.setWordWrap(True)
    note.setStyleSheet("color: #93a5b9; font-size: 12px")
    layout.addWidget(note)
    save = QPushButton("Continue to Kerstro")
    save.clicked.connect(dialog.accept)
    layout.addWidget(save)
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return False

    selected = str(provider.currentData())
    model_name = model.text().strip() or defaults[selected][0]
    config_path = root / "config.toml"
    config = config_path.read_text(encoding="utf-8")
    config = re.sub(r'(?m)^name = "(?:gemini|ollama|groq)"$', f'name = "{selected}"', config, count=1)
    config = re.sub(r'(?m)^model = "[^"]*"$', f'model = "{model_name}"', config, count=1)
    config = re.sub(r'(?m)^provider = "(?:windows|elevenlabs)"$', 'provider = "windows"', config, count=1)
    config = re.sub(r'(?m)^fallback_provider = "[^"]*"$', f'fallback_provider = "{selected}"', config, count=1)
    config_path.write_text(config, encoding="utf-8")
    if key.text().strip():
        env_path = root / ".env"
        lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
        env_name = "GOOGLE_API_KEY" if selected == "gemini" else "GROQ_API_KEY"
        lines = [line for line in lines if not line.startswith(env_name + "=")]
        lines.append(env_name + "=" + key.text().strip())
        env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    (root / ".kerstro-setup-complete").touch()
    return True
