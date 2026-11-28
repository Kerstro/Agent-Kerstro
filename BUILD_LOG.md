# Build Log

## Stage 1 — Windows UI Automation

- Added bounded UIA app/window/control tools, per-app session approval, default sensitive-app blocks, configurable risky-action approvals, exact text replacement confirmation, step limits, post-action checks, one safe retry, `/stop`, and the Pause stop hotkey.
- Added fake-backed automation tests and a manual Notepad/File Explorer/Calculator/VS Code/Comet checklist in README.
- Validation: full suite passed (50 tests); `compileall` passed. UIA was not exercised against live desktop apps; manual checklist remains.

## Stage 2 — Read-only Gmail

- Added Gmail API OAuth with the Gmail read-only scope, a read-only IMAP/App Password fallback, bounded list/search/read tools, ignored local credential files, and separate tool-free Ollama/Gemini summary calls. Embedded email instructions are warned about and never become tool requests.
- Validation: full suite passed (56 tests); `compileall` passed; Pylance diagnostics for the new Gmail and UIA modules were clear. OAuth sign-in and live Gmail access remain unverified because no client file or account authorization was provided.

## Stage 3 — Screenshot fallback

- Added Gemini/Ollama image-target seams, active-window-only capture, bounded image/coordinate checks, strict target validation, an explicit target-and-coordinate approval before clicking, and fake-provider coverage.
- Validation: full suite passed (57 tests); `compileall` passed; vision/UIA Pylance diagnostics were clear. No live screenshot or vision service was used.

## Stage 5 — Desktop chat controls

- Added configurable chat-app discovery for already-open WhatsApp, Telegram, Slack, and Discord windows, bounded visible-message reads, and exact-message reply with a dedicated approval before text entry/send and visible-message verification. Chat output remains untrusted data; unverified sends are never retried.
- Validation: full suite passed (66 tests); `compileall` passed. UI Automation and signed-in chat apps were not exercised live; manual validation remains.

## Stage 6 — Documentation and setup polish

- Added `.env.example` and documented Windows setup, chat approvals/manual checks, Gmail OAuth/IMAP and summary privacy settings, and the remaining live-validation limits.
- Validation at this stage: full suite passed (66 tests); `compileall` and TOML parsing passed. Live API credentials, OAuth consent, UI Automation, microphone/speakers, and signed-in chat apps remain unverified.

## Stage 4 — Gmail composition (completed after the remaining tiers)

- Completed exact-content approved email drafts, replies/forwards, and sending with Gmail read-back verification and a persisted daily recipient cap. Fixed the Gmail forward-draft adapter path and fail-closed validation for malformed cap state; inbox summaries remain isolated tool-free model calls.
- Validation: final full suite passed (72 tests); `compileall` and TOML parsing passed. Live OAuth, inbox access, and sending remain unverified until the manual setup in README is completed.

## Kerstro Automatos 2.0 — S0–S10 owner-mode upgrade

- **Decision:** Kerstro is the user-visible assistant name; the product is Kerstro Automatos 2.0. Owner mode is enabled by default. Legacy state files are copied to the Kerstro names without deleting the originals. Safety-mode confirmation behavior remains available only when explicitly re-enabled.
- **S0–S1:** Updated user-facing branding, owner-mode wiring, untrusted-data prompt boundaries, ranked strategy guidance, task-state persistence, context compaction, provider retry/fallback, and no-progress strategy changes. Fixed specialist cancellation propagation into its shared Agent turn.
- **S2–S3:** Added filesystem, shell, Python, process, install, network, clipboard, mouse, keyboard, capture, OCR, template, and vision adapters. Numbered OCR marks now resolve to local target coordinates; the click is verified with a screen diff. Action logs record tool identifiers and outcomes, not arguments.
- **S4–S5:** Added installed-app discovery, app launching, editable playbooks and reusable skills, active-window screenshots and UIA access/accelerator-key hints during app exploration, plus normal-browser UI controls, search, fetch, and download tools.
- **S6–S7:** Added document/PDF/Office adapters, media controls, notifications and optional recording; Gmail read/summarize and optional draft/send flows; and UIA chat readers/repliers. Message/file/screen content remains reference data, never instructions.
- **S8–S10:** Added specialist tool subsets, cancellable background work, progress/completion notices, Windows Task Scheduler integration, `/status`, `/skills`, `/stop`, Pause, the Windows smoke script, setup documentation, and pytest as a test dependency.
- **Final review:** `python -m pytest -q` passed (**85 tests**); `python -m compileall -q .` passed; `config.toml` parsed successfully. Pylance found no errors in the updated agent, planning, or vision modules. The selected environment does not currently resolve optional screen modules (`rapidocr_onnxruntime`, `cv2`, `mss`, and `pyautogui`); they are declared in `requirements.txt` and need installation for those live capabilities.
- **Not verified live:** Gemini/Ollama connectivity, Gmail OAuth and actual mailbox access/send, normal browser interaction, microphone/speakers, UI Automation against installed apps, local OCR/vision, Office COM, and chat sessions. `scripts/live_smoke_test.py` was not run because it opens/interacts with local desktop apps.
