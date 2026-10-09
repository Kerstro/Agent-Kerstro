"""Check that Trillion can hear you: microphone -> push-to-talk -> transcription.

Put next to config.toml and run:  python check_mic.py
It uses the project's own voice settings and Transcriber (faster-whisper),
the same pieces voice_main.py uses. Nothing is sent over the network except the
one-time download of the speech model on first use.
"""
from __future__ import annotations

import threading
import time
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
results: dict[str, str] = {}


def record(name: str, ok: bool, hint: str = "") -> None:
    results[name] = "PASS" if ok else f"FAIL  -> {hint}"


def analyze(audio) -> dict:
    """Length and loudness of a mono float32 recording (values range -1..1)."""
    import numpy as np

    if audio.size == 0:
        return {"seconds": 0.0, "peak": 0.0, "rms": 0.0}
    return {
        "seconds": audio.size / SAMPLE_RATE,
        "peak": float(np.max(np.abs(audio))),
        "rms": float(np.sqrt(np.mean(np.square(audio)))),
    }


def verdict(stats: dict) -> str:
    if stats["seconds"] < 0.3:
        return "too short (hold the key while you talk)"
    if stats["peak"] < 0.01:
        return "SILENT: wrong microphone, muted, or Windows is blocking mic access"
    if stats["peak"] < 0.05:
        return "very quiet: raise the mic volume or move closer"
    if stats["peak"] > 0.98:
        return "clipping: too loud, lower the mic volume"
    return "good level"


config = tomllib.loads((ROOT / "config.toml").read_text(encoding="utf-8"))
voice = config.get("voice", {})
SAMPLE_RATE = int(voice.get("sample_rate", 16000))
CHANNELS = int(voice.get("channels", 1))

# ---------- Setup ----------
print("== Setup ==")
key_name = str(voice.get("push_to_talk_key", "RIGHT_CTRL")).upper()
push_to_talk_labels = {"RIGHT_CTRL": "right Ctrl", "F8": "F8"}
if key_name not in push_to_talk_labels:
    raise ValueError(f"Unsupported push-to-talk key in config.toml: {key_name}")
key_label = push_to_talk_labels[key_name]
print(f"  push-to-talk key : {key_label}")
print(f"  sample rate      : {SAMPLE_RATE} Hz, channels: {CHANNELS}")
print(f"  speech model     : {voice.get('stt_model', 'base.en')} on {voice.get('stt_device', 'cpu')} ({voice.get('stt_compute_type', 'int8')})")

try:
    import numpy as np
    import sounddevice
    from pynput import keyboard

    key = {
        "RIGHT_CTRL": keyboard.Key.ctrl_r,
        "F8": keyboard.Key.f8,
    }[key_name]
    devices = sounddevice.query_devices()
    default_in = sounddevice.default.device[0]
    inputs = [(i, d) for i, d in enumerate(devices) if d["max_input_channels"] > 0]
    print(f"  input devices    : {len(inputs)}")
    for i, d in inputs:
        print(f"    {'*' if i == default_in else ' '} [{i}] {d['name']}")
    print("  (* = the default Trillion uses)")
    if not inputs:
        raise RuntimeError("Windows reports no microphone")
    libs_ok = True
except Exception as exc:
    print(f"  ERROR: {type(exc).__name__}: {exc}")
    record("Setup (mic + key libraries)", False, "install requirements, or plug in / enable a microphone")
    libs_ok = False

if libs_ok:
    # ---------- Test 1: microphone level, no key needed ----------
    print("\n== Test 1: microphone level ==")
    input("  Press Enter, then talk normally for 3 seconds... ")
    try:
        data = sounddevice.rec(int(3 * SAMPLE_RATE), samplerate=SAMPLE_RATE, channels=CHANNELS, dtype="float32")
        sounddevice.wait()
        stats = analyze(data.reshape(-1))
        print(f"  peak {stats['peak']:.3f}, average {stats['rms']:.4f}  ->  {verdict(stats)}")
        record("1 microphone level", verdict(stats) == "good level", verdict(stats))
    except Exception as exc:
        print(f"  ERROR: {type(exc).__name__}: {exc}")
        record("1 microphone level", False, "the microphone could not be opened at this sample rate")

    # ---------- Test 2: push-to-talk -> record -> transcribe ----------
    print(f"\n== Test 2: hold {key_label}, speak, release (what Trillion does) ==")
    pressed, released = threading.Event(), threading.Event()
    blocks: list = []
    state = {"stream": None, "presses": 0}

    def callback(indata, _frames, _time, _status):
        blocks.append(indata.copy())

    def on_press(k):
        if k == key and not pressed.is_set():
            state["presses"] += 1
            try:
                blocks.clear()
                state["stream"] = sounddevice.InputStream(
                    samplerate=SAMPLE_RATE, channels=CHANNELS, dtype="float32", callback=callback
                )
                state["stream"].start()
            except Exception as exc:
                state["error"] = exc
            pressed.set()

    def on_release(k):
        if k == key and pressed.is_set():
            stream = state["stream"]
            if stream is not None:
                stream.stop()
                stream.close()
            released.set()

    transcriber = None
    try:
        listener = keyboard.Listener(on_press=on_press, on_release=on_release)
        listener.start()
        print(f"  Click away from this window if you like; {key_label} is detected anywhere.")
        print(f"  Hold {key_label}, say a sentence, then release (30 s to start).")
        key_seen = pressed.wait(30)
        record(
            "2a push-to-talk key detected",
            key_seen,
            f"{key_label} not seen: another app may capture it",
        )
        if not key_seen:
            raise TimeoutError(f"{key_label} was never pressed")
        if "error" in state:
            raise state["error"]
        released.wait(60)
        listener.stop()

        audio = np.concatenate(blocks, axis=0).reshape(-1) if blocks else np.zeros(0, dtype="float32")
        stats = analyze(audio)
        print(f"  captured {stats['seconds']:.1f} s, peak {stats['peak']:.3f}  ->  {verdict(stats)}")
        record(
            f"2b audio captured while {key_label} held",
            stats["seconds"] >= 0.3 and stats["peak"] >= 0.01,
            verdict(stats),
        )

        from transcription import Transcriber

        print(f"  Loading speech model '{voice.get('stt_model', 'base.en')}' (first run downloads it; may take a minute)...")
        transcriber = Transcriber(
            model_name=str(voice.get("stt_model", "base.en")),
            device=str(voice.get("stt_device", "cpu")),
            compute_type=str(voice.get("stt_compute_type", "int8")),
        )
        start = time.monotonic()
        text = transcriber.transcribe(audio)
        took = time.monotonic() - start
        print(f"  Transcription ({took:.1f} s): {text!r}" if text else "  Transcription: <nothing recognized>")
        if text:
            matched = input("  Is that what you said? [y/n] ").strip().lower().startswith("y")
            record("2c transcription correct", matched, "heard you but got words wrong: try stt_model = \"small.en\" in config.toml")
        else:
            record("2c transcription correct", False, "audio was captured but no speech recognized: speak louder/closer, or check Test 1")
    except TimeoutError:
        pass
    except Exception as exc:
        print(f"  ERROR: {type(exc).__name__}: {exc}")
        record("2 capture/transcribe", False, "see the error line above")

# ---------- Summary ----------
print("\n== Results ==")
for name, outcome in results.items():
    print(f"  {name:<34} {outcome}")
print("\nIf all pass, your voice reaches Trillion. Run `python voice_main.py`,")
print(f"hold {key_label}, speak, release: you should see 'You (voice): ...' with your words.")
print("Replies are spoken only for voice input; typed input stays silent.")
