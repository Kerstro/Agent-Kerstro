# Consolidated project logs

This archive combines the build log, refactor log, optimization log, and improvement audit. Its test and benchmark results describe earlier runs; those tools have been removed from the current checkout. See [RELEASE_NOTES.md](./RELEASE_NOTES.md) for release readiness steps.

---

## Archived from BUILD_LOG.md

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

## Kerstro 2.0 — S0–S10 owner-mode upgrade

- **Decision:** Kerstro is the user-visible assistant name; the product is Kerstro 2.0. Owner mode is enabled by default. Legacy state files are copied to the Kerstro names without deleting the originals. Safety-mode confirmation behavior remains available only when explicitly re-enabled.
- **S0–S1:** Updated user-facing branding, owner-mode wiring, untrusted-data prompt boundaries, ranked strategy guidance, task-state persistence, context compaction, provider retry/fallback, and no-progress strategy changes. Fixed specialist cancellation propagation into its shared Agent turn.
- **S2–S3:** Added filesystem, shell, Python, process, install, network, clipboard, mouse, keyboard, capture, OCR, template, and vision adapters. Numbered OCR marks now resolve to local target coordinates; the click is verified with a screen diff. Action logs record tool identifiers and outcomes, not arguments.
- **S4–S5:** Added installed-app discovery, app launching, editable playbooks and reusable skills, active-window screenshots and UIA access/accelerator-key hints during app exploration, plus normal-browser UI controls, search, fetch, and download tools.
- **S6–S7:** Added document/PDF/Office adapters, media controls, notifications and optional recording; Gmail read/summarize and optional draft/send flows; and UIA chat readers/repliers. Message/file/screen content remains reference data, never instructions.
- **S8–S10:** Added specialist tool subsets, cancellable background work, progress/completion notices, Windows Task Scheduler integration, `/status`, `/skills`, `/stop`, Pause, the Windows smoke script, setup documentation, and pytest as a test dependency.
- **Final review:** `python -m pytest -q` passed (**85 tests**); `python -m compileall -q .` passed; `config.toml` parsed successfully. Pylance found no errors in the updated agent, planning, or vision modules. The selected environment does not currently resolve optional screen modules (`rapidocr_onnxruntime`, `cv2`, `mss`, and `pyautogui`); they are declared in `requirements.txt` and need installation for those live capabilities.
- **Not verified live:** Gemini/Ollama connectivity, Gmail OAuth and actual mailbox access/send, normal browser interaction, microphone/speakers, UI Automation against installed apps, local OCR/vision, Office COM, and chat sessions. `scripts/live_smoke_test.py` was not run because it opens/interacts with local desktop apps.

---

## Archived from REFACTOR_LOG.md

# Kerstro 2.0 Refactor Log

## Decisions

- The existing top-level modules remain the compatibility boundary; the refactor
  does not replace the agent core or alter owner-mode defaults.
- The default tool surface is `flat`. A dispatch surface is available by setting
  `[agent].tool_surface = "dispatch"` in `config.toml`.
- Tool metadata now records a family and a safe/risky risk classification.
- Dispatch actions accept a canonical `action` and a JSON-string `arguments`
  field so the Gemini schema remains provider-compatible.
- Legacy tool names continue to resolve when dispatch mode is selected.
- Offline evaluation uses fake/local construction only and never sends provider
  requests.
- Generated test data was removed from disposable runtime directories. The
  persistent `memory.txt` file was preserved.

## Step 1 baseline

- Flat snapshot: `tests/golden/tools_flat.json`
- Complete registry map: `docs/tool_map.json` and `docs/tool_map.md`
- Offline evaluator: `evals/run_evals.py`
- Baseline output: `evals/baseline_offline.json`
- Tests: 107 passing
- Compile check: passing

The offline evaluator is a capability-presence check, not a live Windows
verification. Live UI Automation, Gmail credentials, normal browser interaction, and
provider behavior remain environment-dependent.

## Step 2 completion

- Every registered tool carries family and risk metadata with compatibility
  defaults.
- Specialist preset names are configurable under `[agent].specialist_presets`.
- Existing owner-mode execution behavior is preserved.

## Step 3 and Step 5 completion

- Dispatch and flat execution share one handler execution path.
- Read-output wrapping is centralized and idempotent; regression tests cover
  instruction detection and double wrapping.

## Step 4 completion

- Added `kerstro` limb namespace exports for brain, hands, eyes, memory, and
  rails while retaining all existing top-level imports as compatibility shims.

## Step 1 completion

- Full suite: 107 passed.
- Compileall: passed.
- Offline baseline generated for flat and dispatch surfaces.
- Disposable pytest/cache/workspace/download artifacts cleaned; memory.txt preserved.

## Final verification

- Full suite: 112 passed.
- Compileall: passed.
- Flat and dispatch offline evaluations: passed capability checks.
- Gemini schema compatibility and alias coverage: passed through the test suite.

---

## Archived from OPTIMIZE_LOG.md

# Optimization log

## Start

- Worked on branch `optimize/audit-speed`; start tag `pre-optimize`.
- Preserved pre-existing user edits in `config.toml`, `frontend/desktop_app.py`,
  `kerstro_overlay.py`, and `vision.py`.
- Excluded local credentials, memory, logs, task state, browser profiles, saved
  skills/playbooks, and downloaded screenshots from inspection and edits.

## Phase A - instrumentation and baseline

- Added opt-in monotonic timing records. The recorder accepts only a fixed set
  of stages and safe scalar metadata; prompts, tool arguments/results, secrets,
  and recognized screen text are not recorded.
- Added a benchmark harness with 16 offline scenarios and live `gemini` /
  `ollama` modes. The selected provider identity is carried separately from
  the model name in live mode.
- Recorded `bench/baseline.json` before the OCR optimization, using three runs
  and 0.1 s simulated latency per model call. During final review, the output
  token estimator was corrected to include tool-call names/arguments; both
  baseline and after files were regenerated with the same estimator. The
  benchmark's OCR scenario is fixture-backed, so this refresh does not measure
  or hide the OCR optimization. All 16 scenarios passed.
- Baseline prompt/tool size: 1,530 prompt characters (~383 estimated tokens)
  plus 26,404 tool-declaration characters (~6,601 estimated tokens), ~6,984
  combined. Counts are character-based estimates.
- Baseline reference measurements: flat tool surface 37/38 (97.37%), dispatch
  36/38 (94.74%); runtime constructor about 14.36 ms; warmed overlay render
  about 33-34 ms against a 16 ms refresh interval.
- Initial baseline test suite: 115 passed in 12.79 s.

## Phase B - audit

- Reviewed model-call flow, prompt/tool size, latency-sensitive adapters,
  startup, retries, caching, concurrency, config reads, logs/untrusted-data
  boundaries, and duplicate code/capabilities.
- `vulture` found no high-confidence dead code. Exact-file hash scan found no
  duplicates. AST scan found the duplicated `project_file` helper plus
  protocol/test-fake matches; only the production helper was consolidated.
- Kept flat as the default because dispatch had a lower measured capability
  pass rate. Kept UIA enumeration, retry policy, and overlay rendering unchanged
  because proposed alternatives require live or ordering-sensitive validation.
- Full ranked evidence and the backlog are in the improvement audit section in this archive.

## Phase C - measured speed fix

- Added a regression test first; before the implementation, two OCR operations
  constructed two `RapidOCR` engines.
- Reused one lazily constructed engine per `ScreenTools` instance under a lock.
  Recognition output and error handling are unchanged.
- Synthetic 320x180 image measurements, three calls each: new engine per call
  averaged 1,930.92 ms; the reused tool averaged 952.75 ms including its first
  call; its two warmed calls averaged 498.86 ms. The initial call remained
  similar, while subsequent calls avoided repeated session initialization.
- After the optimization, the complete test suite passed (121 tests before the
  duplicate-helper regression test was added).

## Phase D - duplicate cleanup

- Ran the full suite immediately before removal: 122 passed.
- Consolidated the two identical nested `project_file` functions in
  `email_access.py` into `_project_file`. Reader and draft providers still use
  their existing distinct token-file keys and defaults; project-root escape
  checks remain in place.
- The new factory regression test passed before the refactor.
- No files were removed. The diff removed 26 source lines while replacing the
  duplicate helper bodies with one shared implementation.

## Phase E - final verification

- Full suite after duplicate cleanup and Windows TTS first-word instrumentation:
  123 passed.
- Python compile check passed.
- Three-run offline benchmark after changes: all 16 scenarios passed. Model
  calls and estimated tokens per scenario were unchanged; no broad prompt or
  round-trip reduction was claimed.
- Runtime startup: 14.5 ms baseline versus 26.2 ms after. This is noisy at
  three samples and does not demonstrate a startup improvement.
- OCR speedup is measured separately from the benchmark's simulated OCR step.
- The fake Windows TTS engine verifies first-word timing is logged without
  speech content. Live Windows/ElevenLabs speech latency was not measured.
- Duplicate scan: no identical files; no remaining duplicated production
  function bodies identified. Remaining AST matches are protocol stubs and
  intentional test fixtures/fakes. Golden files and tests were retained.
- Gemini/Ollama live requests, live Windows UIA/overlay, live voice latency,
  browser attachment, live screenshots/vision, and Windows token ACL behavior
  remain unverified.

## Reproduction

Run from the repository root:

```powershell
.\.venv\Scripts\python.exe bench\run_bench.py --mode offline --runs 3 --latency-seconds 0.1 --output bench\after.json
.\.venv\Scripts\python.exe bench\run_bench.py --mode live --model gemini --runs 3
.\.venv\Scripts\python.exe bench\run_bench.py --mode live --model ollama --runs 3
```

Compare scenario `pass_rate` values with `bench\baseline.json`; a lower value
is a regression. Live token estimates are character-based and should not be
treated as provider-reported token usage.

## Follow-up - frontend PySide6 interpreter mismatch

- Reproduced the reported frontend import failure: system Python 3.12 had no
  `PySide6`, while the project `.venv` had PySide6 6.12 and imported every
  frontend Qt module successfully.
- Updated the frontend launcher to use the current interpreter when it can
  import PySide6, or fall back to `.venv\Scripts\python.exe` when the current
  interpreter lacks Qt and the project virtual environment contains it.
- Added interpreter-selection tests for all three cases and documented the
  behavior in README.
- Live window display was not opened during validation; Qt imports and all
  project tests are checked separately.

---

## Archived from IMPROVEMENTS.md

# Whole-project audit and improvement report

## Scope and baseline

The review covered the Python application, tool/provider surfaces, runtime
configuration, tests, and current documentation. It did not open or modify
`.env`, memory, logs, task state, browser profiles, saved skills/playbooks, or
downloaded screenshots.

- Branch: `optimize/audit-speed`; starting tag: `pre-optimize`.
- Pre-change full suite: 115 passed in 12.79 s. Final full suite: 123 passed.
- Default flat tool surface: 94 tools, 37/38 capability checks passed (97.37%).
- Dispatch surface: 12 tools, 36/38 checks passed (94.74%). It was not made
  the default because the measured pass rate was lower.
- System prompt: 1,530 characters, about 383 tokens at 4 characters/token.
- Flat tool declarations: 26,404 characters, about 6,601 tokens. Combined
  prompt-plus-tools estimate: about 6,984 tokens. These are size estimates,
  not provider tokenization results.
- `bench/baseline.json` and `bench/after.json` each cover 16 isolated scenarios,
  three runs, and a scripted provider with 0.1 s simulated latency per call.
  Both scored 100% pass rate. Model calls and estimated prompt sizes were
  unchanged. Startup measured 14.5 ms in the baseline and 26.2 ms afterward;
  the small sample is noisy and does not demonstrate a startup improvement.
- OCR component measurement on a generated 320x180 image: constructing a new
  engine per call averaged 1,930.92 ms over three calls. Reusing the engine
  averaged 952.75 ms across the first and two warmed calls; the latter two
  averaged 498.86 ms. This synthetic measurement is separate from the benchmark
  harness's simulated OCR scenario.

## Ranked findings

Rank reflects expected impact relative to effort. "Implemented" changes are
behavior-preserving and covered by tests or a benchmark. Backlog items are
intentionally not included in this change.

| Rank | ID | Category | Impact / effort / risk | Evidence and finding | Proposed fix / status |
|---:|---|---|---|---|---|
| 1 | PERF-01 | Tool latency | High / Low / Low | [`screen_tools.py`, `ScreenTools.screen_ocr`](screen_tools.py) created `RapidOCR()` for every request. Synthetic-image calls averaged 1,930.92 ms with a new engine each time. | Keep one lazily initialized engine per `ScreenTools` instance and serialize access with a lock. Implemented; repeat calls averaged 498.86 ms after the first call. |
| 2 | DUP-01 | Duplication / path safety | Low / Low / Low | [`email_access.py`, `create_email_provider` and `create_draft_provider`](email_access.py) each contained the same project-relative path validation helper. | Extracted `_project_file`; reader and draft path keys/defaults remain distinct. Implemented; path resolution and escape tests pass. |
| 3 | PROMPT-01 | Prompt weight / capability | High / High / High | [`kerstro/brain/agent.py`, `Agent._system_prompt`](kerstro/brain/agent.py) plus 94 flat declarations estimate to 6,984 tokens. Dispatch cuts the declarations to 12 tools and about 2,452 estimated tokens, but its capability score is 2.63 percentage points lower. | Keep flat as default. Consider task-aware tool selection only after a capability benchmark proves no pass-rate loss. Backlog. |
| 4 | MODEL-01 | Model round trips | High / High / High | [`kerstro/brain/agent.py`, `Agent.turn`](kerstro/brain/agent.py) executes tool calls one-by-one; the model is called again for each tool round. The benchmark's multi-step file scenarios use three model calls. | Parallelize only independent, explicitly safe operations or build a verified local macro path. Preserve ordering, verification, approvals, and recovery. Backlog. |
| 5 | UIA-01 | Tool latency | Medium / Medium / Medium | [`automation.py`, `DesktopAutomation._controls`](automation.py) fetches all `window.descendants()` before slicing to the configured control limit. | Investigate bounded tree traversal supported by pywinauto and retain complete matching semantics. Backlog; changing enumeration order or reachability could break automation. |
| 6 | VERIFY-01 | Reliability / latency | Medium / Low / Medium | [`screen_tools.py`, `ScreenTools.vision_click`](screen_tools.py) waits a fixed 350 ms and takes one screenshot to verify a click. | Replace with wait-until polling and a bounded timeout, with tests for immediate, delayed, and absent changes. Backlog; not changed without deterministic timing tests. |
| 7 | CONFIG-01 | Configuration correctness | Medium / Low / Medium | The checked-in `config.toml` has keys `reasoning.plan_strategy_order`, `system.network_timeout_seconds`, `screen.ocr_provider`, `screen.vision_enabled`, and `screen.template_dir` with no matching Python reads. `screen.human_like_delay_ms` is read and is not included here. | Wire each key or remove it in a dedicated config change. The file already had user edits and was left untouched. Backlog. |
| 8 | RETRY-01 | Retry / fallback latency | Medium / Medium / Medium | [`kerstro/brain/agent.py`, `Agent._provider_events`](kerstro/brain/agent.py) retries only errors marked retryable, then can fall back; configured backoff is 1, 3, and 7 seconds. A full retry sequence can add 11 seconds before fallback. | Keep non-retryable errors fail-fast; measure live failure classes before changing backoff or fallback policy. Backlog; no live provider was available. |
| 9 | CACHE-01 | Caching / latency | Medium / Medium / Medium | Window/app discovery is repeated during `open_app` verification; read-only tool results are not cached within a turn. | Consider short-lived, turn-scoped caches only for demonstrably idempotent reads, with invalidation after actions. Backlog; stale UI state could be harmful. |
| 10 | CONC-01 | Concurrency | Medium / High / High | Multiple calls returned in one model response are dispatched sequentially in `Agent.turn`. | Add concurrency only for disjoint, read-only calls with explicit safety classification and deterministic result ordering. Backlog. |
| 11 | START-01 | Startup | Low / Medium / Low | Runtime construction measured about 14.36 ms in the initial check and 16.0/15.6 ms in the three-run benchmark. Optional adapters already defer their heavyweight imports or external connections until use. | No startup change justified by measurements; keep as a monitoring item. |
| 12 | OVERLAY-01 | Rendering | Medium / Medium / High | [`kerstro_overlay.py`](kerstro_overlay.py), launched by `activity_indicator.py`, is the only live edge-overlay renderer. Red OCR marks in `screen_tools.py` are drawn only on screenshot copies. The pre-existing user-edited renderer took about 33-34 ms warmed for a 16 ms refresh interval. | No duplicate live overlay file was found. Profile rendering separately with the owner's color-remapping and animated LiDAR edits preserved. Not changed. |
| 13 | SECURITY-01 | Secret storage | Low / Medium / Medium | Gmail token files are project-relative and ignored by Git; no explicit restrictive Windows ACL is set by the application. | Consider an explicit user-only ACL at token creation and test on supported Windows versions. Backlog; do not inspect existing token files. |
| 14 | SECURITY-02 | Logs / untrusted data | Low / Low / Low | [`kerstro/skin/rails.py`](kerstro/skin/rails.py) logs action outcomes without arguments; untrusted email/chat data is flagged and the corresponding tests pass. New timing records allow only stage names, durations, counters, and validated identifiers. | No additional change indicated by this review. Keep privacy tests for every new log field. |
| 15 | DUP-02 | Duplicate capabilities | Low / Medium / Low | `vision_click`, UIA click/automation, and raw mouse click overlap conceptually but differ in grounding and verification. `create_new_file` is workspace-scoped while `fs_write` accepts broader paths. Browser attachment and HTTP fetch are also different workflows. | Keep these distinct; the overlap is intentional and merging would change scope or safety semantics. |
| 16 | QUALITY-01 | Dead code / exact duplicates | Low / Low / Low | Vulture reported no high-confidence dead code. Hash scan found no identical project files. After `DUP-01`, AST matches are protocol stubs and test fakes/fixtures, including three identical `show_sent_message` fixtures. | Keep protocol contracts and test fixtures; tests/golden files are protected. No further removal indicated. |
| 17 | DOC-01 | Documentation | Low / Low / Low | `README.md` documents current setup; this archive contains historical engineering records rather than duplicate user instructions. | Added benchmark and opt-in timing instructions to the README. No historical log cleanup needed. |

## Implemented

- Added opt-in, privacy-constrained timing records for model attempts, tool
  calls, compaction, screen/OCR/vision, UIA/window enumeration, browser actions,
  transcription, speech output, Windows TTS first-word latency, and startup.
- Added the offline/live benchmark harness and saved three-run offline
  baseline/results.
- Reused the OCR engine per `ScreenTools` instance with serialized lazy
  initialization.
- Extracted the duplicate Gmail project-path resolver without changing either
  provider's keys/defaults.
- Documented telemetry opt-in, benchmark commands, estimate limitations, and
  pass-rate comparison in the README.

## Backlog and unverified items

The ranked findings above remain the backlog unless marked implemented or
explicitly "no change indicated." In particular, live Gemini/Ollama latency,
provider token counts, provider retry behavior, Windows UIA timing, live
screenshots/vision, microphone/transcription, live Windows/ElevenLabs TTS
latency, browser attachment, and token-file ACL behavior were not verified in
this run. The offline benchmark's OCR, UIA, browser, and capture adapters use
isolated fixtures; the separate OCR measurement used the real local OCR package
on a generated image.


---

## Cleanup and overlay check - 2026-11-28

- Consolidated the historical build, refactor, optimization, and improvement records into this file.
- Removed the tracked unit tests, golden snapshot, live smoke script, offline evaluator, benchmark harness/results, and split dependency files. The remaining dependency list is `requirements.txt`.
- Before removal, the focused overlay controller suite passed 10 tests. A live overlay subprocess accepted `ON` and `QUIT` and exited with code 0. Windows reported that screen-capture exclusion is unsupported, and the desktop window list did not expose `KerstroOverlay`; visible rendering still needs confirmation on a target Windows display.
- Preserved ignored local app state, including `memory.txt` and `kerstro_action_log.jsonl`.
