"""Diagnose why Trillion is silent, using the project's own code and settings.

Put this file in the project folder (next to config.toml) and run:
    python check_voice.py
Listen to each test and answer y/n. Key values are never printed, only
whether they are set. Safe to share the full output.
"""
from __future__ import annotations

import json
import os
import threading
import tomllib
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
results: dict[str, str] = {}


def heard(label: str) -> bool:
    return input(f"  Did you hear {label}? [y/n] ").strip().lower().startswith("y")


def record(name: str, ok: bool, hint: str = "") -> None:
    results[name] = ("PASS" if ok else "FAIL") + (f"  -> {hint}" if hint and not ok else "")


# ---------- Setup report ----------
print("== Setup ==")
try:
    from runtime import load_env  # the project's own .env loader

    load_env(ROOT / ".env")
except Exception as exc:  # keep going; report instead
    print(f"  Could not load the project's .env loader: {type(exc).__name__}: {exc}")

config = tomllib.loads((ROOT / "config.toml").read_text(encoding="utf-8"))
tts = config.get("tts", {})
provider = tts.get("provider", "windows")
voice_id = os.environ.get("ELEVENLABS_VOICE_ID") or tts.get("elevenlabs_voice_id", "")
model = tts.get("elevenlabs_model", "")
api_key_set = bool(os.environ.get("ELEVENLABS_API_KEY"))
print(f"  tts.provider        : {provider}")
print(f"  ElevenLabs voice ID : {voice_id} ({'from ELEVENLABS_VOICE_ID env' if os.environ.get('ELEVENLABS_VOICE_ID') else 'from config.toml'})")
print(f"  ElevenLabs model    : {model}")
print(f"  ELEVENLABS_API_KEY  : {'set' if api_key_set else 'NOT SET'}")
if provider == "elevenlabs" and not api_key_set:
    print("  >> provider is 'elevenlabs' but no key is set, so Trillion falls back to the Windows voice.")

for module in ("pyttsx3", "sounddevice", "numpy"):
    try:
        __import__(module)
        print(f"  import {module:<12}: ok")
    except Exception as exc:
        print(f"  import {module:<12}: FAILED ({type(exc).__name__}: {exc})")

try:
    import sounddevice

    out = sounddevice.query_devices(kind="output")
    print(f"  default output      : {out['name']}")
except Exception as exc:
    print(f"  default output      : could not read ({type(exc).__name__}: {exc})")

# ---------- Test A: raw audio output (no speech involved) ----------
print("\n== Test A: speaker beep (no speech engine) ==")
try:
    import numpy as np
    import sounddevice

    t = np.linspace(0, 0.6, int(22050 * 0.6), endpoint=False)
    sounddevice.play((0.3 * np.sin(2 * np.pi * 440 * t)).astype("float32"), samplerate=22050, blocking=True)
    record("A speaker beep", heard("a short beep"), "audio output/volume/device problem, not Trillion's speech code")
except Exception as exc:
    print(f"  ERROR: {type(exc).__name__}: {exc}")
    record("A speaker beep", False, "sounddevice could not play audio")

# ---------- Test B: Windows voice through Trillion's own SpeechOutput ----------
print("\n== Test B: Windows voice via Trillion's SpeechOutput, three separate turns ==")
try:
    from speech import SentenceSpeaker, SpeechOutput

    notices: list[str] = []
    windows_out = SpeechOutput(provider="windows", on_notice=notices.append)
    errors: list[str] = []

    def one_turn(number: int) -> None:
        try:
            speaker = SentenceSpeaker(windows_out)
            for chunk in (f"Turn {number}. This is the ", "Windows voice. ", "Second sentence."):
                speaker.feed(chunk)
            speaker.finish()
        except Exception as exc:
            errors.append(f"turn {number}: {type(exc).__name__}: {exc}")

    for n in (1, 2, 3):  # a new thread per turn, like runtime._run_turn
        worker = threading.Thread(target=one_turn, args=(n,))
        worker.start()
        worker.join(timeout=60)
        if worker.is_alive():
            errors.append(f"turn {n}: still speaking after 60 s (possible hang)")
    for line in errors + notices:
        print(f"  {line}")
    record("B Windows voice, 3 turns", heard("all three turns") and not errors,
           "Windows voice engine problem; send me the lines above")
    try:
        windows_out.close()
    except Exception:
        pass
except Exception as exc:
    print(f"  ERROR: {type(exc).__name__}: {exc}")
    record("B Windows voice, 3 turns", False, "could not start the Windows speech code")

# ---------- Test C: ElevenLabs ----------
print("\n== Test C: ElevenLabs ==")
if not api_key_set:
    print("  Skipped: ELEVENLABS_API_KEY is not set (add it to .env to test ElevenLabs).")
    results["C ElevenLabs"] = "SKIPPED (no key)"
else:
    # C1: raw request, so the real HTTP status and error are visible
    request = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/stream?output_format=pcm_22050",
        data=json.dumps({"text": "Test.", "model_id": model}).encode(),
        headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"], "Content-Type": "application/json"},
        method="POST",
    )
    raw_ok = False
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            audio = response.read()
            print(f"  C1 raw request: HTTP {response.status}, {len(audio)} bytes of audio")
            raw_ok = len(audio) > 0
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        try:
            detail = json.loads(body).get("detail", body)
        except json.JSONDecodeError:
            detail = body
        print(f"  C1 raw request: HTTP {exc.code}\n  server said: {str(detail)[:300]}")
        hints = {
            401: "key rejected, or free-tier limit hit (see server message)",
            402: "this voice needs a paid plan (library voices often can't be used on the free API)",
            422: "bad voice ID or model name",
            429: "rate limit or too many concurrent requests",
        }
        print(f"  likely meaning: {hints.get(exc.code, 'see server message')}")
    except Exception as exc:
        print(f"  C1 raw request: {type(exc).__name__}: {exc}")

    # C2: through Trillion's own code
    if raw_ok:
        try:
            from speech import SpeechOutput

            notes: list[str] = []
            eleven = SpeechOutput(provider="elevenlabs", elevenlabs_voice_id=voice_id,
                                  elevenlabs_model=model, on_notice=notes.append)
            played = eleven._speak_elevenlabs("This is the ElevenLabs voice.")
            for note in notes:
                print(f"  notice: {note}")
            print(f"  C2 Trillion's ElevenLabs path: {'played audio' if played else 'fell back to Windows voice'}")
            record("C ElevenLabs", played and heard("the ElevenLabs sentence"),
                   "request worked but you heard nothing: check Test A (audio output)")
        except Exception as exc:
            print(f"  C2 ERROR: {type(exc).__name__}: {exc}")
            record("C ElevenLabs", False, "Trillion's ElevenLabs code raised an error")
    else:
        record("C ElevenLabs", False, "ElevenLabs rejected the request; see the server message above")

# ---------- Summary ----------
print("\n== Results ==")
for name, outcome in results.items():
    print(f"  {name:<26} {outcome}")
print("\nHow to read this:")
print("  A fails            -> Windows audio output (device, volume, Bluetooth). Not Trillion.")
print("  A ok, B fails      -> Windows voice engine; send me the lines under Test B.")
print("  A and B ok         -> speech works; use `python voice_main.py`, hold F8 to talk.")
print("                        (typed input is never spoken, and `main.py` has no voice)")
print("  C fails            -> the HTTP status above says why; Trillion then falls back to Windows voice.")
