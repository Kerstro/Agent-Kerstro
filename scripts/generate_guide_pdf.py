"""Generate comprehensive PDF and Markdown documentation for Kerstro Automatos 2.0."""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = ROOT / "docs"
DOCS_DIR.mkdir(parents=True, exist_ok=True)

HTML_CONTENT = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Kerstro Automatos 2.0 — Architecture & Operations Guide</title>
<style>
  @page {
    size: A4;
    margin: 20mm 18mm 20mm 18mm;
    @bottom-right {
      content: counter(page);
      font-size: 9pt;
      color: #64748b;
    }
  }

  body {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    color: #0f172a;
    background: #ffffff;
    line-height: 1.55;
    font-size: 10.5pt;
    margin: 0;
    padding: 0;
  }

  /* Cover / Header */
  .cover {
    padding-bottom: 25px;
    border-bottom: 2px solid #0284c7;
    margin-bottom: 30px;
  }
  .badge {
    display: inline-block;
    background: #e0f2fe;
    color: #0369a1;
    font-size: 8.5pt;
    font-weight: 700;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    padding: 4px 10px;
    border-radius: 4px;
    margin-bottom: 12px;
  }
  h1 {
    font-size: 26pt;
    font-weight: 800;
    line-height: 1.15;
    color: #0f172a;
    margin: 0 0 10px 0;
    letter-spacing: -0.02em;
  }
  .subtitle {
    font-size: 13pt;
    color: #475569;
    margin: 0 0 15px 0;
    font-weight: 400;
  }
  .meta-grid {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 12px;
    margin-top: 15px;
    padding: 12px;
    background: #f8fafc;
    border-radius: 6px;
    font-size: 9pt;
  }
  .meta-item strong {
    display: block;
    color: #64748b;
    font-size: 8pt;
    text-transform: uppercase;
    letter-spacing: 0.05em;
  }

  /* Headings */
  h2 {
    font-size: 15pt;
    font-weight: 700;
    color: #0f172a;
    border-bottom: 1px solid #e2e8f0;
    padding-bottom: 6px;
    margin-top: 28px;
    margin-bottom: 14px;
    page-break-after: avoid;
  }
  h3 {
    font-size: 12pt;
    font-weight: 600;
    color: #0369a1;
    margin-top: 18px;
    margin-bottom: 8px;
    page-break-after: avoid;
  }

  p {
    margin: 0 0 10px 0;
  }

  /* Code & Pre */
  code {
    font-family: "JetBrains Mono", Consolas, "Courier New", monospace;
    font-size: 9pt;
    background: #f1f5f9;
    padding: 2px 5px;
    border-radius: 3px;
    color: #0f172a;
  }
  pre {
    background: #0f172a;
    color: #f8fafc;
    padding: 12px 14px;
    border-radius: 6px;
    font-family: "JetBrains Mono", Consolas, monospace;
    font-size: 8.5pt;
    line-height: 1.45;
    overflow-x: auto;
    margin: 10px 0 14px 0;
    page-break-inside: avoid;
  }
  pre code {
    background: transparent;
    color: inherit;
    padding: 0;
  }

  /* Tables */
  table {
    width: 100%;
    border-collapse: collapse;
    margin: 12px 0 16px 0;
    font-size: 9pt;
    page-break-inside: avoid;
  }
  th {
    background: #f1f5f9;
    color: #334155;
    text-align: left;
    padding: 7px 10px;
    font-weight: 600;
    border-bottom: 2px solid #cbd5e1;
  }
  td {
    padding: 7px 10px;
    border-bottom: 1px solid #e2e8f0;
    vertical-align: top;
  }
  tr:nth-child(even) td {
    background: #f8fafc;
  }

  /* Callout Boxes */
  .callout {
    padding: 12px 14px;
    border-left: 4px solid #0284c7;
    background: #f0f9ff;
    border-radius: 0 6px 6px 0;
    margin: 14px 0;
    page-break-inside: avoid;
  }
  .callout-title {
    font-weight: 700;
    color: #0369a1;
    margin-bottom: 4px;
    font-size: 9.5pt;
  }

  .callout-warn {
    border-left-color: #f59e0b;
    background: #fffbeb;
  }
  .callout-warn .callout-title {
    color: #b45309;
  }

  /* Two Column Cards */
  .grid-2 {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 14px;
    margin: 12px 0;
    page-break-inside: avoid;
  }
  .card {
    border: 1px solid #e2e8f0;
    border-radius: 6px;
    padding: 12px;
    background: #ffffff;
  }
  .card h4 {
    margin: 0 0 6px 0;
    font-size: 10.5pt;
    color: #0f172a;
  }

  ul, ol {
    margin: 0 0 12px 0;
    padding-left: 20px;
  }
  li {
    margin-bottom: 4px;
  }

  .page-break {
    page-break-before: always;
  }
</style>
</head>
<body>

<div class="cover">
  <div class="badge">Architecture & System Specification</div>
  <h1>Kerstro Automatos 2.0</h1>
  <div class="subtitle">Complete Technical Guide and Operational Manual for the Windows Personal AI Operator</div>
  <div class="meta-grid">
    <div class="meta-item"><strong>Platform</strong>Windows 10 / 11</div>
    <div class="meta-item"><strong>Language</strong>Python 3.11 - 3.13</div>
    <div class="meta-item"><strong>Tool Surface</strong>94 Tools (13 Families)</div>
    <div class="meta-item"><strong>Test Suite</strong>126 Tests Passing</div>
  </div>
</div>

<h2>1. Executive Summary & Design Philosophy</h2>
<p>
  <strong>Kerstro Automatos 2.0</strong> is a desktop computer agent engineered for reliable execution on Microsoft Windows. Kerstro bridges native Windows capabilities (UI Automation, PowerShell, Office COM) with multimodal perception and standard OS-operated browser controls.
</p>
<p>
  The design follows five core principles:
</p>
<ul>
  <li><strong>Shared Brain Core:</strong> Whether invoked via typed terminal chat, floating glassmorphism GUI, push-to-talk voice input, or background heartbeats, all commands route through a unified <code>Agent.turn(text)</code> pipeline.</li>
  <li><strong>Local-First & Offline Fallback:</strong> Supports cloud reasoning via Google Gemini AI Studio while maintaining a zero-latency, private local fallback via <strong>Ollama</strong> (e.g. <code>llama3.2:3b</code> or <code>qwen2.5:7b</code>).</li>
  <li><strong>Strict Untrusted Data Isolation:</strong> Web pages, emails, clipboard dumps, tool stdout, and OCR transcriptions are strictly treated as untrusted reference data, stripped of instruction authority to defeat prompt-injection vectors.</li>
  <li><strong>Grounding Before Guessing:</strong> Actions prioritize structured Accessibility (UIA) tree elements over blind pixel clicks. When vision is necessary, it coordinates multimodal grounding with on-device OCR and template matching.</li>
  <li><strong>Visual Control Transparency:</strong> During active automation, an animated screen-edge indicator (overlay) warns the operator, automatically withdrawing if watchdog pings lapse.</li>
</ul>

<div class="callout">
  <div class="callout-title">Owner-Mode Operational Posture</div>
  By default, <code>[owner_mode].enabled = true</code> allows seamless administrative automation across the user's desktop, files, and shell without tedious per-action modals. For constrained environments, <code>safety_mode = true</code> enforces manual operator approval for all filesystem and network mutations.
</div>

<h2>2. System Architecture: The Limb Model</h2>
<p>
  The codebase is structured modularly around an anatomical "limb" paradigm inside the <code>kerstro/</code> package; the root keeps only entry points and configuration:
</p>

<div class="grid-2">
  <div class="card">
    <h4>🧠 The Brain (Reasoning & Orchestration)</h4>
    <p>Located in <code>kerstro/brain/</code>. Manages the unified LLM turn loop, context budget compaction, task state serialization, specialist delegation, and fallback recovery.</p>
  </div>
  <div class="card">
    <h4>✋ The Hands (Execution & Control)</h4>
    <p>Implemented in <code>kerstro/hands/</code>: bounded UI Automation, OS-operated browser controls, document and system tools, email adapters, and the tool registry.</p>
  </div>
  <div class="card">
    <h4>👁️ The Eyes (Visual Perception)</h4>
    <p>Built in <code>kerstro/eyes/</code>. Uses bounded UIA, cached RapidOCR, screen capture, OpenCV template matching, and Gemini/Ollama vision for cascade-grounded clicks.</p>
  </div>
  <div class="card">
    <h4>👂 The Ears & 👄 The Mouth (Audio Pipeline)</h4>
    <p><code>kerstro/ears/</code> transcribes on-device with <code>faster-whisper</code>; energy VAD monitors during TTS for natural barge-in. <code>kerstro/mouth/</code> provides Windows or ElevenLabs speech.</p>
  </div>
  <div class="card">
    <h4>🦵 The Legs (Proactivity & Heartbeat)</h4>
    <p><code>kerstro/legs/heartbeat.py</code> runs background daemon timers, schedules proactive prompts (e.g. daily briefings), respects quiet hours, and persists task queues across application restarts.</p>
  </div>
  <div class="card">
    <h4>🛡️ Skin & Rails (Security & Safety)</h4>
    <p><code>kerstro/skin/rails.py</code> filters prompt injections, manages the approval broker, and appends privacy-compliant events to <code>kerstro_action_log.jsonl</code> (omitting credentials and email bodies).</p>
  </div>
</div>

<div class="page-break"></div>

<h2>3. Tool Registry: 94 Tools Across 13 Families</h2>
<p>
  Kerstro features an expansive suite of 94 capability tools categorized into 13 discrete families. Registered tools support both a full <strong>flat surface</strong> and a compact <strong>dispatch surface</strong>.
</p>

<table>
  <thead>
    <tr>
      <th style="width: 14%;">Family</th>
      <th style="width: 8%;">Count</th>
      <th>Primary Capabilities & Tools</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><strong>act</strong></td>
      <td>20</td>
      <td><code>click_control</code> (bounded UIA, then OCR/vision fallback), <code>type_text</code>, <code>press_keys</code>, <code>focus_window</code>, <code>scroll_window</code>, <code>wait_for_control</code>, <code>manage_window</code>, <code>mouse_click</code>, <code>mouse_drag</code>, <code>keyboard_hotkey</code>, <code>desktop_open_app</code>, <code>run_ui_task</code>.</td>
    </tr>
    <tr>
      <td><strong>see</strong></td>
      <td>6</td>
      <td><code>screen_capture</code> (multi-monitor), <code>screen_ocr</code> (bounding-box OCR marks), <code>vision_click</code>, <code>template_find</code> (OpenCV), <code>screen_record</code>, <code>list_windows</code>.</td>
    </tr>
    <tr>
      <td><strong>web</strong></td>
      <td>12</td>
      <td>OS URL launches, visible-window tabs/read/click/fill through keyboard and UIA/OCR, downloads, screenshots, DuckDuckGo HTML search, and HTTP fetch.</td>
    </tr>
    <tr>
      <td><strong>files</strong></td>
      <td>16</td>
      <td><code>fs_read</code>, <code>fs_write</code>, <code>fs_append</code>, <code>fs_copy</code>, <code>fs_move</code>, <code>fs_delete</code>, <code>fs_search</code>, <code>fs_zip</code>, <code>fs_unzip</code>, <code>fs_hash</code>, <code>document_read</code>, <code>document_write</code>, <code>document_convert</code> (PDF/DOCX/XLSX/PPTX).</td>
    </tr>
    <tr>
      <td><strong>shell</strong></td>
      <td>8</td>
      <td><code>shell</code> (PowerShell / cmd), <code>run_python</code> (child-process macros with Kerstro workspace helpers), <code>process_list</code>, <code>process_start</code>, <code>process_kill</code>, <code>background_process_status</code>, <code>install_pip</code>, <code>install_winget</code>.</td>
    </tr>
    <tr>
      <td><strong>mail</strong></td>
      <td>9</td>
      <td><code>list_recent_emails</code>, <code>search_emails</code>, <code>read_email</code>, <code>summarize_email</code>, <code>summarize_inbox</code>, <code>create_draft</code>, <code>reply_email</code>, <code>forward_email</code>, <code>send_draft</code> (enforcing daily recipient cap).</td>
    </tr>
    <tr>
      <td><strong>chat</strong></td>
      <td>2</td>
      <td><code>read_chat_messages</code>, <code>reply_in_chat</code> for open desktop clients (WhatsApp, Telegram, Slack, Discord).</td>
    </tr>
    <tr>
      <td><strong>task</strong></td>
      <td>3</td>
      <td><code>think</code> (internal scratchpad), <code>delegate_specialists</code> (spawns parallel sub-agents), <code>schedule_task</code> (Windows Task Scheduler).</td>
    </tr>
    <tr>
      <td><strong>background</strong></td>
      <td>3</td>
      <td><code>background_start</code>, <code>background_status</code>, <code>background_stop</code> for long-running non-blocking jobs.</td>
    </tr>
    <tr>
      <td><strong>skills</strong></td>
      <td>5</td>
      <td><code>discover_apps</code>, <code>explore_app</code> (maps UI controls into playbooks), <code>save_skill</code>, <code>list_skills</code>, <code>read_skill</code>.</td>
    </tr>
    <tr>
      <td><strong>memory</strong></td>
      <td>3</td>
      <td><code>add_memory_fact</code>, <code>update_memory_fact</code>, <code>remove_memory_fact</code> (saved to <code>memory.txt</code>).</td>
    </tr>
    <tr>
      <td><strong>office</strong></td>
      <td>3</td>
      <td><code>office_com</code> (Word/Excel automation via Win32 COM), <code>media_volume</code>, <code>media_brightness</code>.</td>
    </tr>
    <tr>
      <td><strong>system</strong></td>
      <td>4</td>
      <td><code>system_info</code>, <code>clipboard_read</code>, <code>clipboard_write</code>, <code>notify_user</code> (Windows toast notifications).</td>
    </tr>
  </tbody>
</table>

<h2>4. Operational Interfaces & Real-Time Telemetry</h2>
<div class="grid-2">
  <div class="card">
    <h4>Frosted Glass HUD (PySide6)</h4>
    <p>A floating, frameless desktop chat interface centered at 50% screen width. Built with translucent acrylic panels, gradient borders, and live streaming response bubbles. Connects over standard JSON lines IPC without spawning unbound file associations.</p>
  </div>
  <div class="card">
    <h4>Screen Control Indicator (Overlay)</h4>
    <p>A non-intrusive, click-through edge border rendered with hardware acceleration. Displays an animated LiDAR sweep and glow when computer-control tools are active. Automatically terminates if the parent engine becomes unresponsive.</p>
  </div>
</div>

<h2>5. Configuration and Deployment Quick-Start</h2>

<pre><code># 1. Environment Activation & Dependencies
cd "C:\\Users\\ADMIN\\Downloads\\PROGRAMMING\\Copilots trllion"
.\\.venv\\Scripts\\Activate.ps1
python -m pip install -r requirements.txt

# 2. Launch Text Chat (Starts Console + PySide6 HUD)
.\\.venv\\Scripts\\python.exe main.py

# 3. Launch Push-to-Talk Voice Mode (Hold Right-Ctrl to talk)
.\\.venv\\Scripts\\python.exe voice_main.py

# 4. Execute Full Verification Test Suite
.\\.venv\\Scripts\\python.exe -m pytest -q</code></pre>

<div class="callout callout-warn">
  <div class="callout-title">Security & Credential Hygiene</div>
  Store all API keys exclusively inside <code>.env</code> (never commit to version control). Gemini requires <code>GOOGLE_API_KEY</code>. Optional voice uses <code>ELEVENLABS_API_KEY</code>. For zero cloud transmission, toggle <code>provider.name = "ollama"</code> in <code>config.toml</code>.
</div>

</body>
</html>
"""

def generate_docs():
    html_path = DOCS_DIR / "Kerstro_Automatos_2.0_Guide.html"
    pdf_path = DOCS_DIR / "Kerstro_Automatos_2.0_Guide.pdf"
    md_path = DOCS_DIR / "agent_architecture_functional_report.md"

    # Write HTML
    html_path.write_text(HTML_CONTENT, encoding="utf-8")
    print(f"Generated HTML guide: {html_path}")

    # Candidate Chrome / Edge paths on Windows
    candidates = [
        Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    ]
    chrome_path = next((p for p in candidates if p.is_file()), None)
    if chrome_path:
        file_url = f"file:///{html_path.resolve().as_posix()}"
        cmd = [
            str(chrome_path),
            "--headless=new",
            "--disable-gpu",
            "--no-pdf-header-footer",
            f"--print-to-pdf={pdf_path.resolve()}",
            file_url,
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if pdf_path.exists():
            print(f"Successfully generated PDF ({pdf_path.stat().st_size} bytes): {pdf_path}")
        else:
            print(f"Failed to generate PDF: {result.stderr}")
    else:
        print("No headless Chrome/Edge executable found for PDF generation.")

    # Write Markdown architecture report
    md_content = """# Kerstro Automatos 2.0 — Architecture & Operations Guide

## 1. Executive Summary & Design Philosophy
Kerstro Automatos 2.0 is a Windows personal AI operator written in Python 3.11+. It bridges native Windows capabilities (UI Automation, PowerShell, Office COM) with multimodal perception and standard OS-operated browser controls.

### Guiding Principles
- **Unified Core**: Text chat, push-to-talk voice, scheduled tasks, and background work all route through `Agent.turn(text)`.
- **Local-First & Offline Fallback**: Dual-provider LLM support: Gemini cloud API with automatic failover to local Ollama (`llama3.2:3b`, `qwen2.5:7b`).
- **Prompt Injection Defense**: File contents, browser DOM, OCR text, and emails are strictly wrapped as untrusted data with instruction boundaries.
- **Accessibility Tree Over Pixels**: Prefers UI Automation control discovery before falling back to screen vision/OCR.
- **Bounded, Batched Work**: UIA snapshots are depth-limited and cached per turn; contiguous read-only calls can run concurrently while mutations remain ordered.
- **Operational Transparency**: Click-through pulsing desktop edge overlay warns the operator during active automation.

---

## 2. Anatomical Limb Architecture
The system is divided into modular limbs under the `kerstro/` namespace:
- **`kerstro.brain`**: `Agent` loop, provider adapters, contracts, task state persistence, specialist delegation.
- **`kerstro.hands`**: `DesktopAutomation`, `BrowserTools`, `DocumentTools`, `SystemTools`, email adapters, and tool registry.
- **`kerstro.eyes`**: `ScreenTools`, cascade UIA/OCR/vision `smart_click`, screen capture, local OCR, and multimodal vision.
- **`kerstro.ears`**: Microphone capture and local `faster-whisper`, including energy-VAD barge-in during speech playback.
- **`kerstro.mouth`**: Windows SAPI (`pyttsx3`) and ElevenLabs streaming audio output.
- **`kerstro.legs`**: Heartbeat proactive task scheduler, background daemon worker.
- **`kerstro.skin` / `rails`**: Approval brokers, untrusted data sanitizer, audit logging (`kerstro_action_log.jsonl`).

---

## 3. Tool Surface (94 Registered Tools in 13 Families)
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
.\\.venv\\Scripts\\Activate.ps1

# Run text chat + PySide6 HUD
.\\.venv\\Scripts\\python.exe main.py

# Run voice push-to-talk mode
.\\.venv\\Scripts\\python.exe voice_main.py

# Run test suite
.\\.venv\\Scripts\\python.exe -m pytest
```
"""
    md_path.write_text(md_content, encoding="utf-8")
    print(f"Generated Markdown guide: {md_path}")

if __name__ == "__main__":
    generate_docs()
