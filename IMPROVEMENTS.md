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
| 17 | DOC-01 | Documentation | Low / Low / Low | `README.md` documents current setup and live-validation limits; `BUILD_LOG.md`/`REFACTOR_LOG.md` contain historical records rather than duplicate user instructions. | Added benchmark and opt-in timing instructions to the README. No historical log cleanup needed. |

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
