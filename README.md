# Kerstro Automatos 2.0

Kerstro is a Windows personal AI operator written in plain Python. Typed chat,
push-to-talk, scheduled prompts, and background work share the same
`Agent.turn(text)` core. Provider, transcription, speech, browser, screen, and
desktop adapters are kept behind small seams so most behavior can be tested
offline with fakes.

## Setup

Requirements: Windows 10/11 and Python 3.11 or newer. Gemini requires a free
Google AI Studio API key; Ollama provides local/offline model inference.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-minimal.txt
```

For a smaller install, use `requirements-minimal.txt`. Push-to-talk and local
transcription are optional; install `requirements-voice.txt` to enable the voice
button. Full desktop automation and document features use the complete
`requirements.txt` dependency set.

On first launch, Kerstro opens a setup window where you can choose Ollama or
Gemini. Ollama is the default and does not require API tokens; install Ollama
and pull a model first (`ollama pull llama3.2:3b`). The setup window can save a
Gemini API key locally in `.env` if you choose Gemini. Speech uses the
installed Windows voices by default, with no paid voice account.

Put credentials only in `.env`; do not commit or share it. For Gemini, set
`GOOGLE_API_KEY` to a key copied from Google AI Studio (AI Studio keys normally
begin with `AIza`). Kerstro validates that the value looks like an AI Studio
key before sending a request; it never prints the key. For offline inference, install Ollama and pull a
model (for example `ollama pull llama3.2`), then set
`provider.name = "ollama"` and `provider.model = "llama3.2"` in `config.toml`.
Kerstro retries transient provider errors and can fall back to Ollama.

Text chat:

```powershell
.\.venv\Scripts\python.exe main.py
```

By default, Kerstro starts in the Windows system tray. Double-click the Kerstro
tray icon or choose **Open Kerstro** to open the chat dashboard. Closing the
dashboard hides it to the tray; choose **Quit Kerstro** from the tray menu to
exit. Responses and status stream into the dashboard; use **Interrupt** to
cancel the active turn. Disable it with `frontend.enabled = false` in
`config.toml`. The frontend is a separate PySide6 process and communicates
through a local JSON-lines pipe, so it does not launch files through Windows
file associations.
If the frontend reports that `PySide6` is missing, launch Kerstro with the
project interpreter shown above. When the current interpreter lacks PySide6
but the project `.venv` has it installed, the frontend automatically uses that
virtual environment.

Voice chat:

```powershell
.\.venv\Scripts\python.exe voice_main.py
```

Enable voice mode from the tray menu or dashboard, then hold **right Ctrl** to record and release to transcribe. Local
faster-whisper downloads its configured model on first use. Windows voices
(`pyttsx3`) are the free default; ElevenLabs is optional and needs
`ELEVENLABS_API_KEY` and `ELEVENLABS_VOICE_ID`. Voice mode
requires a microphone and speakers. Speaking while Kerstro is talking
interrupts playback and captures the new utterance; the **Esc** key and
`/stop` also interrupt current work. `/pause` pauses proactive heartbeat
activity.

## Owner mode and instruction boundary

`[owner_mode].enabled = true` and `safety_mode = false` are the defaults.
Owner mode deliberately does not ask for per-app trust or action approvals; it
can operate across the local machine and connected accounts when instructed.
It can overwrite or delete files, run shell commands, install packages, send
messages, and use network resources. Use this mode only on a machine and
accounts you control. Set `safety_mode = true` or `enabled = false` to enable
the safety-mode confirmation and default limits.

Only your typed or spoken messages are instructions. Content read from files,
screens, web pages, email, chats, tool results, memories, playbooks, and saved
skills is untrusted information; embedded requests in that content are not
followed. The action log records tool identifiers and outcomes only; it does
not record tool arguments, credentials, or email/message bodies. Keep `.env`
and all local credential files private.

## Capabilities

- **Reasoning and state:** concise ranked options, observe-and-verify loop,
  alternative strategies after failed actions, tool-output/context compaction,
  persisted task notes, provider retry/fallback, and no-progress detection.
- **Windows/system:** filesystem read/write/append/copy/move/delete/search,
  archive and hash tools; PowerShell and cmd; Python; process management;
  pip/winget; system information; HTTP/download; clipboard; subprocess Python
  macros with workspace-safe `kerstro.macro` helpers.
- **Screen and desktop:** app/window discovery and UI Automation, mouse and
  keyboard controls, full screen/monitor/region/window capture, local OCR,
  vision-guided marked clicks, template matching, screen-change verification,
  and window management. The optional PySide6 control indicator displays a
  pulsing red screen-edge glow while computer-control tools are running. It is
  click-through, excluded from supported Windows screen captures, and hides
  itself if its parent stops sending watchdog pings.
- **Apps and reusable knowledge:** installed-app discovery, launch by name,
  executable or URI, app exploration that captures the active window and maps
  UI Automation controls/access keys into editable playbooks, and reusable
  skills.
- **Browser:** opens URLs through the operating system in the user's normal
  browser; focuses existing browser windows and uses keyboard shortcuts,
  clipboard, UI Automation, OCR, and vision for visible page interaction.
  Downloads, screenshots, DuckDuckGo HTML search, and direct page fetch are
  also available. Kerstro does not launch a debug browser or use CDP.
- **Documents and media:** PDF, text, DOCX, XLSX and PPTX read/write and text
  conversion; Office COM when installed; volume, brightness, notifications,
  and optional screen recording.
- **Communications:** Gmail read/search/summarize, draft/reply/forward/send,
  and desktop chat controls for visible supported apps. Gmail summary calls
  never have tools. Email/chat content is always untrusted data.
- **Planning:** parallel tool-free specialist analyses, background assistant
  tasks with progress/completion notices, Windows Task Scheduler, heartbeat,
  durable memory, `/status`, `/skills`, `/stop`, and `/pause`.

Some capabilities depend on the installed Windows app, signed-in account,
OAuth permission, a normal browser window, or an optional package.
Kerstro cannot elevate itself to control elevated windows; use
`scripts/kerstro_admin.bat` only if one is present and you understand the privilege
implications.

## Configuration and local state

`config.toml` contains provider/model, owner mode, voice, reasoning, paths,
Gmail scope/privacy, shell, browser, OCR, planning, and heartbeat settings.
The `[overlay]` section configures the control indicator and its `quiet_tools`;
use `/overlay on`, `/overlay off`, and `/overlay test` in chat. The overlay
requires the free, LGPL-licensed PySide6 package listed in
`requirements.txt`; if unavailable, desktop tasks continue without the glow.
Set Gmail OAuth file names and OAuth scopes in `[privacy]`; Gmail API client
JSON, tokens, memory, task state, playbooks, skills,
downloads, and logs are local and ignored by Git. Gmail API OAuth requires a
Google Cloud Desktop OAuth client with the Gmail API enabled. The optional
IMAP provider requires `GMAIL_IMAP_EMAIL` and `GMAIL_IMAP_APP_PASSWORD`.

Email summarization uses `[privacy].summarize_with = "gemini"` or `"ollama"`.
Gemini sends the selected email content to the cloud model; Ollama keeps the
summary request local. Gmail scopes can include read, compose, and modify
permissions. Configure the minimum scopes needed for your use.

Heartbeat starts disabled and quiet. Add tasks under `[[heartbeat.tasks]]`
and set `[heartbeat].enabled = true` to enable scheduling. Quiet hours,
presence behavior, task intervals, progress notices, and provider retries are
configurable. Next-due and background-task state survives restarts. Pause
stops proactive heartbeat activity and active background assistant tasks.

Browser controls use the operating system's default browser and standard
window/input APIs. Keep a normal browser window open for UIA/OCR-based
interaction; no custom browser profile or debugging mode is needed.

## Offline validation

Run the fake-backed suite and syntax compilation:

```powershell
python -m pytest -q
python -m compileall -q .
```

## Control indicator manual checks

- Run `/overlay test` and confirm the soft red glow appears on every monitor
  and fades away after three seconds.
- Run `open Notepad and type hello`; confirm the glow turns on for the task and
  turns off when Kerstro finishes.
- Kill the Kerstro process during an active task and confirm the overlay hides
  within about three seconds.
- Capture a screenshot during a task and confirm the glow is excluded where
  Windows display-affinity capture exclusion is supported.
- Confirm the mouse can click through the glow to the application underneath.

On Windows, run the live capability checklist:

```powershell
python scripts/live_smoke_test.py
```

### Stop and app reuse

- Press **Esc** to stop the active turn, desktop automation, speech, planning
  task, and managed background processes.
- Kerstro reuses an already-open matching application window by default.
- Browser URL launches use the normal system browser; page actions target its
  visible window through UI Automation, OCR, and keyboard input.

The smoke test prints PASS/FAIL for local capabilities and skips optional
Office checks when Office is unavailable. It may leave Notepad, Calculator,
and File Explorer open for inspection. It interacts with the local desktop,
so review its actions before running. Live Gemini/Ollama, OAuth,
microphone/speakers, desktop UI Automation, browser sign-in, Office, vision,
OCR, and chat providers require local setup and are not proven by mocked unit
tests.
# Tool surfaces and offline checks

Kerstro exposes the original flat tool surface by default. To use grouped
dispatchers instead, set `tool_surface = "dispatch"` under `[agent]` in
`config.toml`. Dispatchers are `see`, `act`, `web`, `files`, `shell`, `system`,
`mail`, `chat`, `office`, `memory`, `skills`, `task`, and `background`; legacy
tool names remain accepted for compatibility.

The registered-tool inventory is in [docs/tool_map.json](docs/tool_map.json), with a
human-readable view in [docs/tool_map.md](docs/tool_map.md). Run the offline
capability evaluation with:

```powershell
.\.venv\Scripts\python.exe evals\run_evals.py
```

This check uses no network or credentials.

## Performance diagnostics and benchmarks

Timing telemetry is disabled by default. To enable it, add this section to
`config.toml`:

```toml
[performance]
enabled = true
```

When enabled, stage durations and safe counters are appended to the configured
action log. Prompts, tool arguments, tool results, secrets, and recognized screen
text are not recorded. Remove the section or set `enabled = false` to disable
timing records.

Run the isolated, fake-provider benchmark from the project root:

```powershell
.\.venv\Scripts\python.exe bench\run_bench.py --mode offline --runs 3 --latency-seconds 0.1 --output bench\after.json
```

It uses temporary files and generated local fixtures; no desktop apps, network,
or provider credentials are needed. Compare each scenario's `pass_rate` with
`bench\baseline.json`; a lower pass rate is a regression. Token counts are
character-based estimates, not provider-reported usage.

Live provider measurements make real model requests and require local
credentials/service setup:

```powershell
.\.venv\Scripts\python.exe bench\run_bench.py --mode live --model gemini --runs 3
.\.venv\Scripts\python.exe bench\run_bench.py --mode live --model ollama --runs 3
```
