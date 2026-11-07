# Kerstro Agent Architecture and Functional Report

**Assessment date:** 2026-11-07  
**Project:** Kerstro Automatos 2.0  
**Repository:** `Copilots trllion`

## 1. Executive summary

Kerstro is a Windows-focused personal AI operator implemented in Python. Text
chat, push-to-talk voice, scheduled prompts, and background work converge on
the `Agent.turn()` conversational loop. Provider-specific behavior is isolated
behind `providers.py`; capabilities are registered through `ToolRegistry` and
delegated to focused adapters for desktop automation, screen perception,
browser control, documents, communications, planning, and system operations.

The project is operationally mature for offline testing: the repository
contains 36 source Python files, 17 test files, and 94 registered flat tools
according to the current evaluator/tool map. The documentation is strong on
setup, capabilities, safety boundaries, and historical implementation phases.
It is weaker as a single architectural reference: module ownership, lifecycle
sequences, extension contracts, dispatch usage, and live-verification status
are distributed across several files rather than presented in one canonical
guide.

## 2. Verified repository scope

| Area | Evidence |
|---|---:|
| Source Python files | 36 |
| Test Python files | 17 |
| Source lines | 8,771 |
| Test lines | 2,682 |
| Registered flat tools | 94 |
| Dispatch surface | 12 family dispatchers |
| Primary runtime entry points | `main.py`, `voice_main.py` |
| Default provider | Gemini |
| Configured fallback | Ollama |
| Default tool surface | Flat |
| Default operating mode | Owner mode |

Counts exclude the browser profile, virtual environment, and Python cache
directories. Tool counts are derived from the current evaluator and tool map;
they are not an independent static parser count.

## 3. Architectural structure

### 3.1 Runtime composition

```text
main.py / voice_main.py
          |
       runtime.py
          |
   +------+-------------------+
   |                          |
 Agent.turn()            ToolRegistry
   |                          |
   |             +------------+------------------------------+
   |             | system, desktop, screen, browser, files   |
   |             | mail, chat, planning, memory, skills      |
   |             +-------------------------------------------+
   |
 providers.py
   |-- Gemini adapter
   `-- Ollama adapter

 rails.py
   `-- approvals, action logging, untrusted-data wrapping
```

### 3.2 Layer responsibilities

| Layer | Main modules | Responsibility |
|---|---|---|
| Entry points | `main.py`, `voice_main.py` | Start text or voice runtime; support scheduled base64 prompts. |
| Composition/runtime | `runtime.py` | Load TOML/env configuration, construct adapters, migrate legacy state, start heartbeat and voice services. |
| Conversational core | `agent.py` | Maintain history, compact context, call providers, execute tool rounds, retry/fallback, persist task state, handle cancellation. |
| Provider boundary | `providers.py` | Normalize Gemini/Ollama text and tool-call streaming, model overrides, schema sanitization, transport errors. |
| Capability registry | `tools.py`, `contracts.py` | Define tool schemas, family/risk metadata, flat/dispatch surfaces, validation, aliases, execution logging. |
| Safety/data boundary | `rails.py` | Approval broker, action audit records, embedded-instruction detection, untrusted output wrapping. |
| System/desktop adapters | `system_tools.py`, `automation.py`, `screen_tools.py`, `vision.py` | Filesystem, shell, processes, clipboard, UI Automation, mouse/keyboard, capture, OCR, vision. |
| Web/documents | `browser_tools.py`, `document_tools.py` | Browser sessions, DOM actions, web search/fetch, downloads, Office/PDF/document operations. |
| Communications | `email_access.py`, automation chat methods, `speech.py`, `transcription.py` | Gmail/IMAP, visible desktop chat, TTS, speech-to-text. |
| Knowledge/planning | `app_knowledge.py`, `planning_tools.py`, `heartbeat.py`, `storage.py` | App playbooks, reusable skills, specialists, background tasks, Task Scheduler, durable state. |
| Compatibility namespace | `kerstro/*` | Limb-oriented exports while top-level modules remain the compatibility boundary. |

The limb packages currently provide compatibility exports rather than physical
ownership of the implementations. This is documented in the refactor log and
is an important distinction for maintainers.

## 4. Core functional flows

### 4.1 Text turn

1. `main.py` calls `runtime.run()`.
2. `Runtime` loads `config.toml`, environment values, paths, provider settings,
   safety mode, and local state.
3. `Agent.turn(text)` validates the input, begins a tool turn, loads prior task
   state, compacts context when needed, and creates the system prompt.
4. The provider streams text and/or normalized `ToolCall` objects.
5. `ToolRegistry.execute()` validates arguments, applies owner/safety policy,
   invokes the adapter, writes an action result, and wraps returned external
   content as untrusted data.
6. Tool results are added to the pending conversation and the provider is
   called again until a final answer is returned.
7. Successful history and task state are persisted; failed turns are rolled
   back from conversational history.

### 4.2 Provider retry and fallback

The primary provider receives configured retries and backoff delays. If it
cannot complete the turn, `Agent` switches to the configured fallback provider.
The fallback receives the provider-specific model override and may receive the
partial response as continuation context. Current configuration uses Gemini as
primary and Ollama with `llama3.2:3b` as fallback.

### 4.3 Voice flow

`voice_main.py` starts the same runtime with voice enabled. `VoiceController`
captures push-to-talk input, sends transcription to the same `Agent.turn()`
path, and uses speech output for the response. Cancellation and pause signals
are shared with the text runtime.

### 4.4 Desktop operation

Desktop actions use UI Automation where available and raw/screen strategies
where configured. Screen capture, OCR, template matching, and vision-guided
clicks are exposed as separate tool strategies. The activity indicator is
started around active computer-control work and is configured to remain quiet
for selected low-risk/background tools.

### 4.5 Browser and web flow

`BrowserTools` attaches to the running Comet browser through Playwright/CDP,
then manages tabs, navigation, visible DOM reads, selectors, downloads,
screenshots, DuckDuckGo HTML search, and direct HTTP page extraction. It does
not launch a browser after an attachment failure. A new page, including an
explicit profile launch when no running browser is available, requires
`new_page=true`. Browser profile and CDP settings are externalized in
`[browser]`.

### 4.6 Mail and chat flow

Email reading supports Gmail API and optional IMAP fallback. Summarization is
isolated from tool execution and can use Gemini or Ollama. Compose, reply,
forward, and send operations use explicit approval/read-back safeguards and a
daily recipient cap. Desktop chat reads visible messages and verifies replies;
message content is treated as untrusted data.

### 4.7 Planning and background flow

Planning tools record notes, delegate independent specialist analyses, start
background assistant tasks, report status, stop tasks, and manage Windows Task
Scheduler entries. Background state is persisted and task results are surfaced
through notices rather than silently discarded.

## 5. Tool and safety model

The flat surface exposes individual legacy-compatible tool names. The dispatch
surface groups them into family dispatchers such as `act`, `files`, `web`,
`mail`, `shell`, `system`, `task`, and `background`. Flat mode remains the
default.

Each registered tool carries:

- a family;
- a risk label (`read`, `write`, `destructive`, `outbound`, or `system`);
- a compatibility `safe_to_run` value;
- a schema with explicit required fields;
- a handler and optional legacy alias behavior.

Owner mode is enabled by default and intentionally permits local-machine
operations. Safety mode is opt-in and derives approval requirements from risk,
while retaining explicit configured confirmation overrides. Action logs record
tool identifiers and outcomes, not arguments, credentials, or message bodies.

External content is wrapped once at the tool boundary. Embedded instruction
patterns are flagged and displayed as data rather than instructions.

## 6. Configuration and state

`config.toml` controls:

- provider/model selection and Ollama context/timeout;
- owner/safety mode;
- workspace, memory, task, playbook, skill, download, and action-log paths;
- voice transcription and TTS;
- retry, compaction, and no-progress behavior;
- desktop chat applications and operation timeout;
- Gmail provider, OAuth scopes, summaries, and compose enablement;
- shell/network behavior;
- browser CDP/profile settings;
- OCR/vision settings;
- planning, overlay, and heartbeat behavior.

The active action log is `kerstro_action_log.jsonl`. Runtime state includes
task state, heartbeat state, background-task state, memory, skills, playbooks,
downloads, browser profile data, and optional Gmail credentials/tokens.

## 7. Documentation inventory

| Document | Role | Assessment |
|---|---|---|
| `README.md` | User setup, capabilities, safety, configuration, validation, manual checks | Strong user-facing guide; should explicitly document dispatch examples and current interpreter commands. |
| `BUILD_LOG.md` | Historical implementation and validation record | Useful provenance; chronological stages are not a substitute for current architecture. |
| `REFACTOR_LOG.md` | Refactor decisions, compatibility promises, verification history | Captures intent and trade-offs; some entries describe earlier counts and should be read historically. |
| `docs/tool_map.md` | Human-readable registry inventory | Good flat-tool index; does not fully explain schemas, examples, or dispatcher invocation. |
| `tool_map.json` | Machine-readable tool metadata and mapping | Good automation source; should be treated as generated/validated output. |
| `evals/run_evals.py` and `evals/baseline_offline.json` | Offline capability evaluation | Useful baseline; capability-presence checks do not prove live UI, network, mail, or provider behavior. |
| `tests/golden/tools_flat.json` | Flat surface snapshot | Protects tool-list drift and schema compatibility. |
| `config.toml` comments | Operational configuration reference | Accurate for local configuration; secrets and environment prerequisites remain external. |

## 8. Functional coverage

### Covered and testable offline

- agent history, cancellation, provider retry behavior, and task-state
  rollback;
- Gemini schema sanitization and Ollama message/tool-call normalization;
- filesystem operations and CSV/document adapters with fakes;
- tool registration, validation, dispatch aliases, risk metadata, and
  untrusted-data wrapping;
- planning/background state with fake runners;
- browser operations with fake pages;
- email composition/read-back logic with fake providers;
- desktop automation with fake UIA/mouse/vision seams.

### Environment-dependent

- Gemini API authentication and live model responses;
- live Ollama tool-call behavior with the configured model;
- Gmail OAuth/IMAP and actual send/read operations;
- Comet/CDP and Playwright browser attachment;
- Windows UI Automation against installed applications;
- OCR, screen capture, vision provider, Office COM, microphone, speakers, and
  signed-in desktop chat sessions.

## 9. Documentation gaps and risks

1. **No single canonical architecture guide.** The README is user-oriented,
   while build/refactor logs are historical. This report fills that gap but
   should become the navigation point for maintainers.
2. **Dispatcher usage is under-documented.** The configuration switch exists,
   but the README does not show a complete `action` plus JSON `arguments`
   example or explain legacy alias behavior.
3. **Extension contracts are implicit.** Adapter constructor expectations and
   the `(name, description, schema, handler)` definition tuple are discoverable
   from source but not documented as stable plugin contracts.
4. **Risk labels need operational examples.** The tool map lists risk values,
   but it does not explain which labels trigger safety-mode approval and how
   explicit overrides interact with them.
5. **Current vs historical verification is mixed.** Build/refactor logs contain
   multiple test counts. Each historical section should retain its count, but a
   current status section would reduce ambiguity.
6. **Live validation boundaries are scattered.** README and BUILD_LOG both list
   unverified capabilities; a single checklist with date, command, environment,
   and result would be easier to maintain.
7. **Physical architecture differs from conceptual limb architecture.** The
   `kerstro` packages are compatibility namespaces, not the implementation
   locations. New contributors could incorrectly add code to the exports
   instead of the owning top-level adapter.
8. **Operational safety guidance should mention file association restrictions.**
   Source and log files are intentionally blocked from Windows association
   launching; this behavior should be described alongside file/shell guidance.

## 10. Recommended documentation maintenance

1. Keep this report as the maintainer-oriented architecture baseline.
2. Add a short “Dispatcher surface” section and examples to `README.md`.
3. Add a “Current verification status” table to `README.md` with the project
   interpreter commands and live capability checklist.
4. Document the adapter definition tuple and `ToolSpec`/`ToolCall` contracts.
5. Mark `BUILD_LOG.md` and historical `REFACTOR_LOG.md` sections explicitly as
   historical records.
6. Generate `docs/tool_map.md` and `tool_map.json` from one checked-in command
   or test to prevent manual drift.
7. Add a module ownership diagram or table whenever implementations are
   physically moved into limb packages.

## 11. Verification evidence

The report was based on the current repository documentation, source layout,
configuration, tool map, evaluator, and test inventory. The latest recorded
offline validation after the recent repairs is:

```text
114 passed
compileall passed
```

Those results establish offline regression health only. They do not certify
external provider credentials, live Windows UI behavior, browser attachment,
mail access, or voice hardware.
