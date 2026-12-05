# Kerstro 2.0 — development status

## Current development state

- Removed app artwork, icon assets, and Windows installer/build packaging from
  the working tree while development continues. Revisit these items during
  shipping preparation.
- Kept the visible-on-launch dashboard and first-run provider setup in source.
- Added Groq's OpenAI-compatible API as a hosted free-tier option. It needs an
  internet connection, a provider account, and the user's API key. Gemini and
  local Ollama remain available.
- Replaced current-checkout product branding in code, docs, logs, generated
  guides, and filenames. Existing Git history was not rewritten.

## Revisit when preparing a release

- Obtain a trusted code-signing certificate and sign the installer and
  uninstaller; this build is unsigned. Then verify signatures on the final
  files.
- Install on clean Windows 10 and 11 accounts. Check first launch, provider
  setup, app shortcut, upgrade, preservation of user settings, and uninstall.
- Confirm hosted-provider requests and tool calls with a test key. Test the
  local Ollama path on supported hardware. Test voice input/output and desktop
  actions on the target Windows versions.
- Confirm the overlay is visibly rendered on supported displays, stays
  click-through, shuts down with its watchdog, and behaves correctly during
  screen capture. A previous live controller check passed; visible rendering
  still needs confirmation.
- Decide whether the 142 MB download and roughly 490 MB installed footprint
  are acceptable. Consider a smaller core installer with optional voice/OCR
  downloads if not.
- Restore an automated release gate outside the installer, or document a full
  manual acceptance run. The unit tests, evaluation harness, and benchmarks
  were removed from this checkout; there is no automated regression suite.
- Create a release, publish supported Windows versions and release notes, and
  provide a SHA-256 checksum for distributed files.
- Rebuild from a clean checkout and review the dependency license notices.
  Keep credentials, local memory, action logs, OAuth data, and browser profiles
  out of the installer and public release.
