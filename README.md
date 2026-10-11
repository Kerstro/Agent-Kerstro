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

Put your Google AI Studio key in `.env` as `GOOGLE_API_KEY=...`. The template
also has optional ElevenLabs and IMAP variables; leave them blank if unused.
Do not share or commit `.env`. Gemini is the default free-tier provider.

For offline model inference, install Ollama, download a model such as
`ollama pull llama3.2`, then set `provider.name = "ollama"` and
`provider.model = "llama3.2"` in `config.toml`. The local Ollama HTTP endpoint
defaults to `http://localhost:11434`.

Voice mode uses faster-whisper locally; the selected model is downloaded on
first use and then cached by faster-whisper. Trillion shows a model-loading
status while this happens. The default is the CPU-friendly `base.en` model
with int8 compute. Windows built-in voices use `pyttsx3` and are the fallback.
ElevenLabs is selected in the supplied `config.toml`; add
`ELEVENLABS_API_KEY` and `ELEVENLABS_VOICE_ID` to `.env` to use it. The
configured voice ID is used unless the environment variable overrides it.
Trillion falls back to Windows speech when the key is absent or the service
reports exhausted credits/rate limit. To use only built-in Windows voices, set
`tts.provider = "windows"`.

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
- Read and summarize Gmail inbox messages with the configured read-only
  provider; email summaries use a separate model call with no tools.
- Read visible messages in open WhatsApp, Telegram, Slack, and Discord
  conversations. A chat reply is shown in full and requires per-message
  approval before it is entered and sent.
- Create email drafts, reply/forward drafts, and send a saved draft after an
  exact-content approval. Email sending is disabled only if
  `[privacy].enable_email_compose` is set to `false`.
- Create a new file inside `workspace/`; an existing file is never overwritten.
- Summarize a CSV from `workspace/` into a new `.txt` report there.
- Add, update, and remove individual plain-statement memory facts.

There is no shell or arbitrary executable/URL launcher. The quick app catalog
is fixed, while UI Automation can launch installed Start-menu apps by name;
unavailable apps report an error. Paths for file tools are restricted to the
configured workspace. Chat messages and emails can be sent only by their
dedicated tools after exact, per-action approval; other unimplemented delete,
form-submit, software-install, and upload operations are not available.
Invalid tool inputs and execution failures are returned to the model as plain
text. Tool results and saved facts are treated as untrusted data. Suspicious
embedded instructions are flagged to you and excluded from memory context.

Each tool declares whether it is safe to run. CSV summaries and memory updates
or removals require per-action confirmation because they can access or change
user data. To require confirmation for an otherwise safe tool, list its name in
`[rails].confirmation_required_tools` in `config.toml`. Requests are shown with
`/approve ID` or `/deny ID`; they time out to deny, with the timeout controlled
by `[rails].approval_timeout_seconds`. Tool and approval outcomes are recorded
in `action_log.jsonl` without recording tool arguments. File-size and CSV
row/column limits, and the memory fact length limit, are adjustable in the
`[tools]` section of `config.toml`.

Windows UI Automation can open installed Start menu apps by name, list/focus
windows, inspect a bounded set of controls, and click, enter text, press keys,
scroll, or wait for controls. Before first access to each app in a session,
Trillion asks for approval; `[automation].trusted_apps` can pre-trust app names.
`blocked_apps` blocks sensitive apps, `risky_words` enables per-action
confirmation, `chat_apps` selects which open chat apps expose chat tools, and
`max_steps` bounds desktop operations per turn. Chat reading requires the app
to be open; replies identify the visible conversation and exact message for
approval before sending. Message delivery is reported as verified only if the
sent text appears in the conversation UI; if that cannot be verified, Trillion
will not retry automatically. A task checks each step and only retries safe
read/focus/wait operations. `/stop` or the
**Pause** key interrupts the active agent/UI task. These controls are not a
substitute for manual review of the app screen.

Manual UI Automation checklist (not yet run; use a test conversation for any
message-send check):

- [ ] Notepad: open, inspect controls, enter text, verify the text.
- [ ] File Explorer: open, focus its window, inspect controls, navigate only
  after reviewing the exact target.
- [ ] Calculator: open, enter a harmless calculation, verify the display.
- [ ] VS Code: open, inspect controls, avoid editing or saving files until
  manually confirmed.
- [ ] Comet browser: open, inspect controls, avoid submitting forms or sending
  messages.
- [ ] WhatsApp, Telegram, Slack, or Discord: inspect the open conversation
  controls, read visible messages, and send only a harmless message to a
  controlled test conversation after checking the approval preview.

## Gmail setup

The default read provider is the Gmail API with the read-only OAuth scope. In
Google Cloud, enable the Gmail API and create a Desktop OAuth client; save its
JSON as `gmail_oauth_client.json` in the project folder (or configure
`[privacy].oauth_client_file`). The first Gmail request opens the OAuth consent
flow and stores a local token in the ignored `gmail_token.json`. If API access
is unavailable, the optional read-only IMAP fallback uses
`GMAIL_IMAP_EMAIL` and a Google App Password in `.env`; never use your normal
Google account password.

Inbox/email summaries use `[privacy].summarize_with` and
`[privacy].summary_model`. Choose `"ollama"` to keep email content local, or
`"gemini"` to send the selected email content to the Gemini API for
summarization. Email composition uses a separate Gmail OAuth token and the
`gmail.compose` scope; its first use requires the same Desktop OAuth client and
consent. Drafts, replies, and forwards are previewed and approved before saving;
each send shows the exact recipients, subject, and body. The default daily
recipient cap is 10 and can be changed with
`[privacy].daily_recipient_cap`. No live Gmail sign-in or send was exercised by
the automated tests.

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
workspace path and no-overwrite protections, CSV reports, UI Automation and
chat behavior with fakes, email provider/approval behavior with fakes,
untrusted data, durable memory, heartbeat persistence/quiet hours, and
sentence-by-sentence speech streaming. Live Gemini, Gmail OAuth, microphone/
speaker, desktop UIA, and signed-in chat tests require credentials/devices/apps
and are not simulated by the unit suite.
