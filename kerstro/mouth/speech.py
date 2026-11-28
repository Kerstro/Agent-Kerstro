"""Text-to-speech adapters; Windows voices are the default free backend."""

from __future__ import annotations

import json
import os
import queue
import threading
import time
import urllib.error
import urllib.request
from typing import Any, Callable

from kerstro.performance import timed_span


class SpeechError(Exception):
    """A user-facing speech synthesis error."""


class _SpeechRequest:
    def __init__(self, text: str) -> None:
        self.text = text
        self.started_at = time.perf_counter()
        self.first_word_ms: float | None = None
        self.completed = threading.Event()
        self.error: SpeechError | None = None


class SpeechOutput:
    def __init__(
        self,
        *,
        provider: str = "windows",
        elevenlabs_voice_id: str = "sORaZLDX8cooqyXRc4BC",
        elevenlabs_model: str = "eleven_flash_v2_5",
        on_notice: Callable[[str], None] | None = None,
        performance_trace: Any | None = None,
    ) -> None:
        self.provider = provider
        self.elevenlabs_voice_id = elevenlabs_voice_id
        self.elevenlabs_model = elevenlabs_model
        self.on_notice = on_notice or (lambda _message: None)
        self._performance_trace = performance_trace
        self.on_speech_start: Callable[[], None] = lambda: None
        self.on_speech_end: Callable[[], None] = lambda: None
        self.speaking = threading.Event()
        self._engine: Any = None
        self._engine_lock = threading.Lock()
        self._windows_queue: queue.Queue[
            tuple[str, _SpeechRequest | None, threading.Event | None]
        ] = queue.Queue()
        self._windows_worker: threading.Thread | None = None
        self._windows_ready = threading.Event()
        self._windows_start_error: SpeechError | None = None
        self._windows_call_lock = threading.Lock()

    @timed_span("speech_output")
    def speak_sentence(self, text: str) -> None:
        if not text.strip():
            return
        self.speaking.set()
        try:
            self.on_speech_start()
            if self.provider == "elevenlabs":
                if self._speak_elevenlabs(text):
                    return
            elif self.provider != "windows":
                raise SpeechError(
                    f"Unknown TTS provider '{self.provider}'. Choose 'windows' or 'elevenlabs'."
                )
            self._speak_windows(text)
        finally:
            self.speaking.clear()
            self.on_speech_end()

    def stop(self) -> None:
        errors = []
        engine = self._engine
        if engine is not None and self._windows_worker is not None:
            acknowledged = threading.Event()
            self._windows_queue.put(("stop", None, acknowledged))
            if not acknowledged.wait(timeout=2):
                errors.append(TimeoutError("Windows speech worker did not stop in time."))
            elif self._windows_start_error:
                errors.append(self._windows_start_error)
        if self.provider == "elevenlabs":
            try:
                import sounddevice

                sounddevice.stop()
            except ImportError:
                pass
            except Exception as exc:
                errors.append(exc)
        if errors:
            raise SpeechError(f"Speech could not be stopped cleanly: {errors[0]}")

    def close(self) -> None:
        if self._windows_worker is None or not self._windows_worker.is_alive():
            return
        acknowledged = threading.Event()
        self._windows_queue.put(("close", None, acknowledged))
        if not acknowledged.wait(timeout=2):
            raise SpeechError("Windows speech worker did not shut down in time.")
        self._windows_worker.join(timeout=1)
        if self._windows_start_error:
            raise self._windows_start_error

    def _speak_windows(self, text: str) -> None:
        with self._windows_call_lock:
            self._ensure_windows_worker()
            request = _SpeechRequest(text)
            self._windows_queue.put(("speak", request, None))
            request.completed.wait()
            if request.error:
                raise request.error

    def _ensure_windows_worker(self) -> None:
        with self._engine_lock:
            if self._windows_worker is None:
                self._windows_worker = threading.Thread(
                    target=self._windows_speech_loop,
                    name="kerstro-windows-speech",
                    daemon=True,
                )
                self._windows_worker.start()
        self._windows_ready.wait()
        if self._windows_start_error:
            raise self._windows_start_error
        if not self._windows_worker.is_alive():
            raise SpeechError("The Windows speech worker stopped unexpectedly.")

    def _windows_speech_loop(self) -> None:
        active_request: _SpeechRequest | None = None

        def on_started_word(_name: str, _location: int, _length: int) -> None:
            request = active_request
            if request is None or request.first_word_ms is not None:
                return
            request.first_word_ms = (
                time.perf_counter() - request.started_at
            ) * 1000
            if self._performance_trace is not None:
                self._performance_trace.record(
                    "speech_output",
                    request.first_word_ms,
                    operation="first_word",
                )

        try:
            import pyttsx3

            engine = pyttsx3.init()
            engine.startLoop(False)
            engine.connect("started-word", on_started_word)
            self._engine = engine
        except Exception as exc:
            self._windows_start_error = SpeechError(
                f"Windows speech voices could not be initialized: {exc}"
            )
            self._windows_ready.set()
            return

        self._windows_ready.set()
        close_requested = False

        try:
            while not close_requested or active_request is not None:
                try:
                    command, request, acknowledged = self._windows_queue.get(
                        timeout=0.01
                    )
                except queue.Empty:
                    command, request, acknowledged = "", None, None

                if command == "speak" and request is not None:
                    if active_request is not None:
                        request.error = SpeechError(
                            "Windows speech is already handling another sentence."
                        )
                        request.completed.set()
                    else:
                        try:
                            active_request = request
                            engine.say(request.text)
                        except Exception as exc:
                            active_request = None
                            request.error = SpeechError(
                                f"Windows speech failed: {exc}"
                            )
                            request.completed.set()
                elif command == "stop":
                    try:
                        engine.stop()
                    except Exception as exc:
                        self._windows_start_error = SpeechError(
                            f"Windows speech could not be interrupted: {exc}"
                        )
                        if active_request:
                            active_request.error = self._windows_start_error
                            active_request.completed.set()
                            active_request = None
                    if acknowledged:
                        acknowledged.set()
                elif command == "close":
                    close_requested = True
                    try:
                        engine.stop()
                    except Exception as exc:
                        self._windows_start_error = SpeechError(
                            f"Windows speech could not stop during shutdown: {exc}"
                        )
                    if active_request:
                        active_request.error = SpeechError(
                            "Windows speech was stopped during shutdown."
                        )
                        active_request.completed.set()
                        active_request = None
                    if acknowledged:
                        acknowledged.set()

                try:
                    engine.iterate()
                    if active_request is not None and not engine.isBusy():
                        active_request.completed.set()
                        active_request = None
                except Exception as exc:
                    if active_request:
                        active_request.error = SpeechError(
                            f"Windows speech failed: {exc}"
                        )
                        active_request.completed.set()
                        active_request = None
                    if not close_requested:
                        self._windows_start_error = SpeechError(
                            f"Windows speech event loop failed: {exc}"
                        )
                        self._fail_queued_windows_requests(self._windows_start_error)
                        return
            try:
                engine.endLoop()
            except Exception as exc:
                self._windows_start_error = SpeechError(
                    f"Windows speech could not close cleanly: {exc}"
                )
        finally:
            self._engine = None

    def _fail_queued_windows_requests(self, error: SpeechError) -> None:
        while True:
            try:
                command, request, acknowledged = self._windows_queue.get_nowait()
            except queue.Empty:
                return
            if request:
                request.error = error
                request.completed.set()
            if acknowledged:
                acknowledged.set()

    def _speak_elevenlabs(self, text: str) -> bool:
        api_key = os.environ.get("ELEVENLABS_API_KEY")
        if not api_key:
            self.on_notice(
                "ELEVENLABS_API_KEY is not set; using the built-in Windows voice."
            )
            return False
        try:
            import numpy as np
            import sounddevice
        except ImportError as exc:
            raise SpeechError(
                "NumPy and sounddevice are needed for ElevenLabs audio playback."
            ) from exc

        payload = {
            "text": text,
            "model_id": self.elevenlabs_model,
            "output_format": "pcm_22050",
        }
        request = urllib.request.Request(
            "https://api.elevenlabs.io/v1/text-to-speech/"
            f"{self.elevenlabs_voice_id}/stream?output_format=pcm_22050",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "xi-api-key": api_key,
                "Content-Type": "application/json",
                "Accept": "audio/pcm",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                audio = response.read()
        except urllib.error.HTTPError as exc:
            error_body = exc.read().decode("utf-8", errors="replace").lower()
            if exc.code in (402, 429):
                self.on_notice(
                    "ElevenLabs credits or rate limit were reached; using the built-in Windows voice."
                )
                return False
            if exc.code == 401:
                if any(
                    term in error_body
                    for term in ("quota_exceeded", "credits", "credit_limit", "monthly_limit")
                ):
                    self.on_notice(
                        "ElevenLabs credits were exhausted; using the built-in Windows voice."
                    )
                    return False
                raise SpeechError(
                    "ElevenLabs rejected ELEVENLABS_API_KEY. Check the key in .env."
                ) from exc
            raise SpeechError(f"ElevenLabs returned HTTP {exc.code}.") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise SpeechError(
                "Could not connect to ElevenLabs. Check your internet connection."
            ) from exc
        if not audio:
            raise SpeechError("ElevenLabs returned an empty audio response.")
        sounddevice.play(
            np.frombuffer(audio, dtype="<i2"), samplerate=22050, blocking=True
        )
        return True


class SentenceSpeaker:
    """Buffer streamed model text and speak complete sentences as they arrive."""

    def __init__(self, output: SpeechOutput) -> None:
        self.output = output
        self._buffer = ""

    def feed(self, chunk: str) -> None:
        self._buffer += chunk
        while True:
            boundary = _sentence_boundary(self._buffer)
            if boundary is None:
                return
            sentence = self._buffer[:boundary].strip()
            self._buffer = self._buffer[boundary:].lstrip()
            if sentence:
                self.output.speak_sentence(sentence)

    def finish(self) -> None:
        remaining = self._buffer.strip()
        self._buffer = ""
        if remaining:
            self.output.speak_sentence(remaining)


def _sentence_boundary(text: str) -> int | None:
    for index, character in enumerate(text):
        if character not in ".!?":
            continue
        if index + 1 == len(text) or text[index + 1].isspace():
            return index + 1
    return None
