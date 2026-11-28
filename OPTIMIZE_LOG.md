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
- Full ranked evidence and the backlog are in `IMPROVEMENTS.md`.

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
