# Kerstro 2.0 — Architecture & Operations Guide

## 1. Executive Summary & Design Philosophy
Kerstro 2.0 is a Windows personal AI operator written in Python 3.11+. It bridges native Windows capabilities (UI Automation, PowerShell, Office COM) with multimodal perception and standard OS-operated browser controls.

### Guiding Principles
- **Unified Core**: Text chat, local wake-word voice (or configurable push-to-talk), scheduled tasks, and background work all route through `Agent.turn(text)`.
- **Provider choice**: Use hosted Gemini or Groq APIs, or run a model locally with Ollama. Cloud providers need a key and internet; local models need Ollama and a model download.
- **Prompt Injection Defense**: File contents, browser DOM, OCR text, and emails are strictly wrapped as untrusted data with instruction boundaries.
- **Accessibility Tree Over Pixels**: Prefers UI Automation control discovery before falling back to screen vision/OCR.
- **Bounded, Batched Work**: UIA snapshots are depth-limited and cached per turn; contiguous read-only calls can run concurrently while mutations remain ordered.
- **Operational Transparency**: The top-drop chat drawer accepts prompts and collapses to an animated orb while working; the click-through desktop edge overlay warns during active automation.

---

## 2. Anatomical Limb Architecture
The system is divided into modular limbs under the `kerstro/` namespace:
- **`kerstro.brain`**: `Agent` loop, provider adapters, contracts, task state persistence, specialist delegation.
- **`kerstro.hands`**: `DesktopAutomation`, `BrowserTools`, `DocumentTools`, `SystemTools`, email adapters, and tool registry.
- **`kerstro.eyes`**: `ScreenTools`, cascade UIA/OCR/vision `smart_click`, screen capture, local OCR, and multimodal vision.
- **`kerstro.ears`**: Local endpoint-based wake-word listening and `tiny.en` faster-whisper transcription, including energy-VAD barge-in during speech playback.
- **`kerstro.mouth`**: Prewarmed local Windows SAPI and optional ElevenLabs streaming audio output.
- **`kerstro.legs`**: Heartbeat proactive task scheduler, background daemon worker.
- **`kerstro.skin` / `rails`**: Approval brokers, untrusted data sanitizer, audit logging (`kerstro_action_log.jsonl`).

---

## 3. Tool Surface (95 Registered Tools in 13 Families)
1. **`act` (20 tools)**: UI Automation & inputs (`click_control`, `type_text`, `press_keys`, `focus_window`, `mouse_click`, `run_ui_task`).
2. **`see` (6 tools)**: Screen capture, on-device OCR (`screen_ocr`), vision grounding (`vision_click`), template matching (`template_find`).
3. **`web` (12 tools)**: OS URL launches, visible browser-window navigation through keyboard/UIA/OCR, downloads, DuckDuckGo search, and HTTP fetch.
4. **`files` (16 tools)**: Filesystem I/O, hash checks, archive management, document conversion (PDF/DOCX/XLSX/PPTX).
5. **`shell` (8 tools)**: PowerShell/cmd command execution, python execution, process supervision, winget/pip installs.
6. **`mail` (9 tools)**: Gmail OAuth & IMAP integration: search, read, summarize, draft, reply, and send with daily recipient limits.
7. **`chat` (2 tools)**: Desktop chat integration for WhatsApp, Telegram, Slack, Discord.
8. **`task` (3 tools)**: Internal reflection (`think`), multi-agent specialist delegation, Windows Task Scheduler.
9. **`background` (3 tools)**: Asynchronous task lifecycle (`background_start`, `background_status`, `background_stop`).
10. **`skills` (5 tools)**: App discovery, UI exploration into playbooks, skill persistence.
11. **`memory` (3 tools)**: Persistent fact storage (`memory.txt`).
12. **`office` (3 tools)**: Office COM automation, system volume, display brightness.
13. **`system` (4 tools)**: System hardware info, clipboard read/write, native Windows notifications.

---

## 4. UI & Telemetry
- **Desktop chat UI** (`frontend/desktop_app.py`): PySide6 dashboard opened from a system-tray icon.
- **Activity Indicator** (`kerstro/skin/activity_indicator.py`, `kerstro/skin/kerstro_overlay.py`): Edge-screen glow showing active computer control.

---

## 5. Quick Start
```powershell
# Activate environment
.\.venv\Scripts\Activate.ps1

# Run text and voice chat + desktop overlay
.\.venv\Scripts\python.exe main.py

```
