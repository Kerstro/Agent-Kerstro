# Preparing a Kerstro download

Keep the full repository as the developer workspace. A public app download
should be a separate release artifact containing the launcher, `kerstro/`,
`frontend/`, `config.toml`, the README, and either a packaged build or the
installer and runtime dependencies. Keep `tests/`, `bench/`, `evals/`, internal
architecture reports, build/refactor logs, and `.git/` in the developer
repository; users do not need them to run the app.

For a first release, publish a signed Windows installer or portable ZIP built
from a clean release branch. A ZIP with `main.py` alone is not an installable
app: users also need Python, dependencies, and optionally Ollama. The simplest
user experience is a Windows installer that bundles the app runtime, offers an
optional Ollama install/model download, and creates a Start Menu shortcut.
Publish the SHA-256 checksum, version, supported Windows versions, and clear
microphone/network permission notes beside the download. Do not include `.env`,
memory, action logs, task state, OAuth credentials/tokens, browser profiles, or
the developer's downloaded models.

The lightweight dependency split is `requirements-minimal.txt` for chat and
Windows text-to-speech, `requirements-voice.txt` for optional microphone input
and local transcription, and `requirements.txt` for the full developer feature
set. Build releases from a clean checkout so local state and development files
cannot leak into the artifact.
