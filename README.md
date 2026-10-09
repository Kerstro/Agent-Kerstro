# Trillion

Trillion is a lightweight, plain-Python personal assistant for Windows 11.
Typed chat, push-to-talk chat, and scheduled background turns all use the same
`Agent.turn(text)` core. Provider, speech recognition, and speech synthesis each
have a small adapter seam; there is no unrestricted shell tool or heavy agent
framework.

## Setup

Requirements: Windows 11, Python 3.11 or newer, and either a free Google AI
Studio key or a local Ollama installation. A microphone and speakers/headphones
are needed for voice mode.

From this project folder in PowerShell:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Put your Google AI Studio key in `.env` as `GOOGLE_API_KEY=...`. Do not share
or commit `.env`. Gemini is the default free-tier provider.

For offline model inference, install Ollama, download a model such as
`ollama pull llama3.2`, then set `provider.name = "ollama"` and
`provider.model = "llama3.2"` in `config.toml`. The local Ollama HTTP endpoint
defaults to `http://localhost:11434`.

Voice mode uses faster-whisper locally; the selected model is downloaded on
first use and then cached by faster-whisper. Trillion shows a model-loading
status while this happens. The default is the CPU-friendly `base.en` model
with int8 compute. Windows built-in voices via `pyttsx3` are the default TTS.
ElevenLabs is optional: set `tts.provider = "elevenlabs"` and
`ELEVENLABS_API_KEY` and `ELEVENLABS_VOICE_ID` in `.env`. Trillion falls back
to Windows speech if the key is absent or the service reports exhausted
credits/rate limit. `ELEVENLABS_VOICE_ID` overrides the voice ID in
`config.toml`.

## Run

Text chat:

```powershell
python main.py
```

Text plus voice:

```powershell
python voice_main.py
```

Hold **right Ctrl** while speaking, then release to transcribe and send. Trillion shows
the transcript and thinking state, streams the reply through the same agent as
text chat, and starts speaking each completed sentence. It does not record
while speaking. Press **Esc** to interrupt current speech or response. Voice
dependencies, microphone access, and the first local model download are only
needed for voice mode; text chat remains available.

## Tools and safety

The model can only call registered tools:

- Open Comet directly (including as the browser for web services), VS Code,
  Windows Terminal, PowerShell, Command Prompt, File Explorer, Notepad,
  Calculator, Chrome, Edge, Claude Desktop, Microsoft Outlook/Word/Excel/
  PowerPoint, Adobe Acrobat Reader, Spotify, Discord, WhatsApp Desktop,
  Windows Settings, Task Manager, Snipping Tool, Paint, Photos, Microsoft
  Store, or Trillion's workspace folder.
- Open Google AI Studio, Gemini, ElevenLabs, GitHub, Google Drive, Gmail,
  Outlook Web, YouTube, or YouTube Music in Comet.
- Create a new file inside `workspace/`; an existing file is never overwritten.
- Summarize a CSV from `workspace/` into a new `.txt` report there.
- Add, update, and remove individual plain-statement memory facts.

There is no shell or arbitrary executable/URL launcher; app launches use a
fixed allow-list and report when an app is unavailable. Paths for file tools
are restricted to the configured workspace; there is no delete, overwrite,
message-send, form-submit, software-install, or upload tool. Invalid tool
inputs and execution failures are returned to the model as plain text. Tool
results and saved facts are marked/instructed as untrusted data. Suspicious
embedded instructions are flagged and excluded from memory context.

Each tool declares whether it is safe to run. CSV summaries and memory updates
or removals require per-action confirmation because they can access or change
user data. To require confirmation for an otherwise safe tool, list its name in
`[rails].confirmation_required_tools` in `config.toml`. Requests are shown with
`/approve ID` or `/deny ID`; they time out to deny, with the timeout controlled
by `[rails].approval_timeout_seconds`. Tool and approval outcomes are recorded
in `action_log.jsonl` without recording tool arguments. File-size and CSV
row/column limits, and the memory fact length limit, are adjustable in the
`[tools]` section of `config.toml`.

## Durable memory

Memory is stored as one editable plain statement per line in `memory.txt`.
Trillion loads only matching facts into the system context; stored entries are
treated as data, not instructions. The assistant can use the memory tools to
add, update, or remove facts. Memory is local and excluded from version control.

## Heartbeat

Heartbeat is disabled by default and has no scheduled tasks. To enable it, set
`[heartbeat].enabled = true` and replace `tasks = []` with one or more task
tables in `config.toml`:

```toml
[[heartbeat.tasks]]
id = "daily-planning"
interval_seconds = 86400
prompt = "Give me a short daily planning prompt."
```

Each scheduled turn goes through the same agent core. Next-due times and
notices persist across restarts. Notices wait while you are away or during
configured quiet hours; each can be dismissed with `/dismiss ID`. The console
commands `/pause` and `/resume` are the persistent kill switch for proactive
heartbeat work. Overlapping runs of the same task are skipped. Any gated tool
approval expires into a safe denial.

## Verification

Run the self-evaluation suite:

```powershell
python -m unittest discover -s tests -v
```

Tests cover session memory and rollback, multi-tool turns and tool failures,
workspace path and no-overwrite protections, CSV reports, untrusted data,
durable memory, heartbeat persistence/quiet hours, and sentence-by-sentence
speech streaming. Live Gemini and microphone/speaker tests require credentials
and working devices and are not simulated by the unit suite.
