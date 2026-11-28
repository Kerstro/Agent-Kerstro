# Kerstro Automatos 2.0 Refactor Log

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
