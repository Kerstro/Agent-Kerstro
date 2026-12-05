# Kerstro 2.0

Kerstro is a Windows personal AI operator written in plain Python. Typed chat,
local wake-word voice, scheduled prompts, and background work share the same
`Agent.turn(text)` core. Provider, transcription, speech, browser, screen, and
desktop adapters are kept behind small seams for independent maintenance.

## Setup

Requirements: Windows 10/11 and Python 3.11 or newer. Ollama provides local
inference. Gemini and Groq offer hosted API options with free tiers and require
an account, an API key, and an internet connection.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

`requirements.txt` is the single dependency list and includes the desktop,
document, and optional voice capabilities. Microphone, transcription, and
other optional features still require their local hardware or service setup.

On first launch, Kerstro opens a setup window with Gemini, Ollama, and Groq.
Gemini with `gemini-3.1-flash-lite` is preselected; get a key from
[Google AI Studio](https://aistudio.google.com/apikey). Groq is also available
from the [Groq Console](https://console.groq.com/keys). Free hosted tiers have
usage limits, and prompts are sent to the selected provider.
Ollama runs locally after installing it and downloading a model. The setup
window saves your chosen key locally in `.env`. Speech uses the
installed Windows voices by default, with no paid voice account.

Put credentials only in `.env`; do not commit or share it. For Gemini, set
`GOOGLE_API_KEY` to a key copied from Google AI Studio (AI Studio keys normally
begin with `AIza`). Kerstro validates that the value looks like an AI Studio
key before sending a request; it never prints the key. For Groq, set
`GROQ_API_KEY` in `.env`, then set `provider.name = "groq"` in `config.toml`;
the default Groq model is `openai/gpt-oss-20b`. Email summaries have their
own `privacy.summarize_with` and `privacy.summary_model` settings; Groq is
supported there too. Screenshot vision currently supports Gemini or Ollama.
Groq's Free plan is $0 with usage limits; its Developer plan is pay-per-token.
The model's listed token prices apply to paid Developer usage, so stay on the
Free plan and check your Groq billing page before upgrading.
For offline inference, install Ollama and pull a
model (for example `ollama pull llama3.2`), then set
`provider.name = "ollama"` and `provider.model = "llama3.2"` in `config.toml`.
Kerstro retries transient provider errors and can fall back to Ollama.

Text and voice chat share one app and one conversation:

```powershell
.\.venv\Scripts\python.exe main.py
```

The chat window drops from the top, accepts typed or spoken prompts, and
collapses into the task indicator while work is running. Close it to hide it
to the system tray; choose **Open Kerstro** to reopen it or **Quit Kerstro** to
exit. Disable the window with `frontend.enabled = false` in `config.toml`.
If the frontend reports that `PySide6` is missing, launch Kerstro with the
project interpreter shown above. When the current interpreter lacks PySide6
but the project `.venv` has it installed, the frontend automatically uses that
virtual environment.

The `voice_main.py` launcher remains as a compatibility alias to the same app.
Use `--text-only` to disable voice integration.

Enable voice mode in the chat window. Choose wake-word mode and say **“Castro”**
or **“Kest”** followed by a command, or switch to push-to-talk mode and hold the
configured key. Kerstro detects the end of the utterance after a short pause.
The microphone remains active only while voice mode is on.
Audio is segmented and transcribed locally in memory and is not saved; the
recognized command is sent to the configured chat provider like typed input.
The local `tiny.en` faster-whisper model downloads on first use.
Windows SAPI is prewarmed as the default local voice; ElevenLabs is optional
and needs `ELEVENLABS_API_KEY` and `ELEVENLABS_VOICE_ID`. Voice mode requires
a microphone and speakers. Speaking while Kerstro is talking interrupts
playback and captures the new utterance; the **Esc** key and `/stop` also
interrupt current work. `/pause` pauses proactive heartbeat activity.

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
  and window management. The optional PySide6 activity indicator displays a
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
Requests for external integrations without a configured connector are gated;
Kerstro reports that no action was performed rather than inventing a result.
Kerstro cannot elevate itself to control elevated windows; use
`scripts/kerstro_admin.bat` only if one is present and you understand the privilege
implications.

## Configuration and local state

`config.toml` contains provider/model, owner mode, voice, reasoning, paths,
Gmail scope/privacy, shell, browser, OCR, planning, and heartbeat settings.
The `[voice]` section configures the local wake phrase, endpointing, and
transcription model. Continuous microphone listening is enabled only while
voice mode is enabled. The `[overlay]` section configures the control
indicator and its `quiet_tools`;
use `/overlay on`, `/overlay off`, and `/overlay test` in chat. The overlay
requires the free, LGPL-licensed PySide6 package listed in
`requirements.txt`; if unavailable, desktop tasks continue without the glow.
Set Gmail OAuth file names and OAuth scopes in `[privacy]`; Gmail API client
JSON, tokens, memory, task state, playbooks, skills,
downloads, and logs are local and ignored by Git. Gmail API OAuth requires a
Google Cloud Desktop OAuth client with the Gmail API enabled. The optional
IMAP provider requires `GMAIL_IMAP_EMAIL` and `GMAIL_IMAP_APP_PASSWORD`.

Email summarization uses `[privacy].summarize_with = "gemini"`, `"groq"`, or
`"ollama"`. Gemini and Groq send the selected email content to their cloud
models; Ollama keeps the summary request local. Gmail scopes can include read, compose, and modify
permissions. Configure the minimum scopes needed for your use.

Heartbeat starts disabled and quiet. Add tasks under `[[heartbeat.tasks]]`
and set `[heartbeat].enabled = true` to enable scheduling. Quiet hours,
presence behavior, task intervals, progress notices, and provider retries are
configurable. Next-due and background-task state survives restarts. Pause
stops proactive heartbeat activity and active background assistant tasks.

Browser controls use the operating system's default browser and standard
window/input APIs. Keep a normal browser window open for UIA/OCR-based
interaction; no custom browser profile or debugging mode is needed.

## Overlay controls

Use `/overlay on`, `/overlay off`, and `/overlay test` in chat to control the
desktop activity indicator. The test command displays the indicator for three
seconds. The overlay requires PySide6; screen-capture exclusion depends on
Windows support.

### Stop and app reuse

- Press **Esc** to stop the active turn, desktop automation, speech, planning
  task, and managed background processes.
- Kerstro reuses an already-open matching application window by default.
- Browser URL launches use the normal system browser; page actions target its
  visible window through UI Automation, OCR, and keyboard input.

# Tool surfaces

Kerstro exposes the original flat tool surface by default. To use grouped
dispatchers instead, set `tool_surface = "dispatch"` under `[agent]` in
`config.toml`. Dispatchers are `see`, `act`, `web`, `files`, `shell`, `system`,
`mail`, `chat`, `office`, `memory`, `skills`, `task`, and `background`; legacy
tool names remain accepted for compatibility.

The registered-tool inventory is in [docs/tool_map.json](docs/tool_map.json), with a
human-readable view in [docs/tool_map.md](docs/tool_map.md).

## Performance diagnostics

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
