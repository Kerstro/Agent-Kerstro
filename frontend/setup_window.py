"""First-launch setup for provider and voice preferences."""

from __future__ import annotations

import sys
from pathlib import Path

import tomlkit

from kerstro.credentials import store_api_key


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
            QMessageBox,
            QPushButton,
            QVBoxLayout,
        )
    except ImportError:
        print("Install dependencies with: python -m pip install -r requirements.txt")
        return False

    _app = QApplication.instance() or QApplication(sys.argv[:1])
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
    config_path = root / "config.toml"
    config = tomlkit.parse(config_path.read_text(encoding="utf-8"))
    provider_config = config["provider"]
    provider = QComboBox()
    provider.addItem("Ollama (local, free)", "ollama")
    provider.addItem("Gemini (Google AI Studio)", "gemini")
    provider.addItem("Groq (hosted free tier)", "groq")
    provider.setCurrentIndex(1)
    key_placeholders = {
        "ollama": "Optional; Ollama runs on this PC",
        "gemini": "Paste your Google AI Studio key",
        "groq": "Paste your Groq API key",
    }
    configured_models = {
        name: str(provider_config.get(name, {}).get("model", ""))
        for name in ("ollama", "gemini", "groq")
    }
    configured_models[str(provider_config.get("name", ""))] = str(
        provider_config.get("model", "")
    )
    model = QLineEdit(str(provider_config.get("model", "")))
    key = QLineEdit()
    key.setEchoMode(QLineEdit.EchoMode.Password)
    key.setPlaceholderText(key_placeholders["gemini"])
    key_label = QLabel("Gemini API key")

    def update_provider(index: int) -> None:
        selected = str(provider.itemData(index))
        if model.text().strip() in set(configured_models.values()):
            model.setText(configured_models[selected])
        key.setPlaceholderText(key_placeholders[selected])
        key.setEnabled(selected != "ollama")
        key_label.setText({"ollama": "Provider key", "gemini": "Gemini API key", "groq": "Groq API key"}[selected])

    provider.currentIndexChanged.connect(update_provider)
    current_provider_index = provider.findData(provider_config.get("name"))
    if current_provider_index >= 0:
        provider.setCurrentIndex(current_provider_index)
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
    model_name = model.text().strip() or configured_models[selected]
    if not model_name:
        QMessageBox.critical(dialog, "Model required", "Choose a model configured for this provider.")
        return False
    env_name = {"gemini": "GOOGLE_API_KEY", "groq": "GROQ_API_KEY"}.get(selected)
    if env_name and key.text().strip():
        try:
            store_api_key(env_name, key.text().strip())
        except (OSError, RuntimeError) as exc:
            QMessageBox.critical(dialog, "Could not save API key", str(exc))
            return False

    provider_config["name"] = selected
    provider_config["model"] = model_name
    reasoning = config.setdefault("reasoning", tomlkit.table())
    if reasoning.get("fallback_provider") == selected:
        reasoning["fallback_provider"] = ""
    config_path.write_text(tomlkit.dumps(config), encoding="utf-8")
    (root / ".kerstro-setup-complete").touch()
    return True
