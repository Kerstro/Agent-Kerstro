"""Windows push-to-talk input adapter; recognized text uses the shared runtime."""

from __future__ import annotations

import queue
import threading
from collections.abc import Callable
from typing import Any

from speech import SentenceSpeaker, SpeechError, SpeechOutput
from transcription import Transcriber, TranscriptionError
from performance import timed_span


class VoiceError(Exception):
    """A plain-language Windows voice setup or device error."""


class VoiceController:
    def __init__(
        self,
        *,
        events: queue.Queue[tuple[str, Any]],
        agent_cancel: Callable[[], None],
        speech: SpeechOutput,
        voice_config: dict[str, Any],
        performance_trace: Any | None = None,
    ) -> None:
        try:
            from pynput import keyboard
            import numpy
            import sounddevice
        except ImportError as exc:
            raise VoiceError(
                "Voice dependencies are missing. Run '.\\.venv\\Scripts\\python.exe -m pip install -r requirements.txt'."
            ) from exc
        self._keyboard = keyboard
        self._numpy = numpy
        self._sounddevice = sounddevice
        self.events = events
        self.agent_cancel = agent_cancel
        self.speech = speech
        self._performance_trace = performance_trace
        self.sample_rate = int(voice_config.get("sample_rate", 16000))
        self.channels = int(voice_config.get("channels", 1))
        self.key_name = str(
            voice_config.get("push_to_talk_key", "RIGHT_CTRL")
        ).upper()
        key_names = {
            "F8": "f8",
            "RIGHT_CTRL": "ctrl_r",
        }
        key_attribute = key_names.get(self.key_name)
        if key_attribute is None:
            raise VoiceError(
                "Supported push-to-talk keys are F8 and RIGHT_CTRL."
            )
        self._push_to_talk_key = getattr(self._keyboard.Key, key_attribute)
        self._push_to_talk_label = (
            "right Ctrl" if self.key_name == "RIGHT_CTRL" else "F8"
        )
        self.model_name = str(voice_config.get("stt_model", "base.en"))
        self.device = str(voice_config.get("stt_device", "cpu"))
        self.compute_type = str(voice_config.get("stt_compute_type", "int8"))
        self._listener: Any = None
        self._stream: Any = None
        self._audio_blocks: list[Any] = []
        self._audio_lock = threading.Lock()
        self._capture_lock = threading.RLock()
        self._speech_active = threading.Event()
        self._recording = False
        self._pressed = False
        self._transcriber: Transcriber | None = None
        self.speech.on_speech_start = self._begin_speech
        self.speech.on_speech_end = self._end_speech

    def start(self) -> None:
        self._listener = self._keyboard.Listener(
            on_press=self._on_press, on_release=self._on_release
        )
        self._listener.start()
        self.events.put(
            (
                "status",
                f"Voice ready. Hold {self.key_name} to talk; release to send. Press Esc to interrupt speech.",
            )
        )

    def stop(self) -> None:
        errors = []
        with self._capture_lock:
            if self._stream is not None:
                try:
                    self._stream.stop()
                except Exception as exc:
                    errors.append(exc)
                try:
                    self._stream.close()
                except Exception as exc:
                    errors.append(exc)
                self._stream = None
                self._recording = False
        if self._listener is not None:
            try:
                self._listener.stop()
            except Exception as exc:
                errors.append(exc)
        try:
            self.speech.stop()
        except Exception as exc:
            errors.append(exc)
        try:
            self.speech.close()
        except Exception as exc:
            errors.append(exc)
        if errors:
            raise VoiceError(f"Microphone shutdown failed: {errors[0]}")

    def _on_press(self, key: Any) -> None:
        if key == self._keyboard.Key.esc:
            self.agent_cancel()
            try:
                self.speech.stop()
            except Exception as exc:
                self.events.put(("voice_error", f"Speech could not stop cleanly: {exc}"))
            self.events.put(("status", "Interrupted the current turn or speech."))
            return
        if key != self._push_to_talk_key:
            return
        with self._capture_lock:
            if self._pressed:
                return
            self._pressed = True
            if self._speech_active.is_set() or self.speech.speaking.is_set():
                self._pressed = False
                return
            try:
                self._audio_blocks = []
                self._stream = self._sounddevice.InputStream(
                    samplerate=self.sample_rate,
                    channels=self.channels,
                    dtype="float32",
                    callback=self._capture_audio,
                )
                self._stream.start()
                self._recording = True
                self.events.put(
                    (
                        "status",
                        f"Listening... release {self._push_to_talk_label} to send.",
                    )
                )
            except Exception as exc:
                self._recording = False
                self._pressed = False
                stream = self._stream
                self._stream = None
                if stream is not None:
                    try:
                        stream.close()
                    except Exception as cleanup_error:
                        self.events.put(
                            (
                                "voice_error",
                                f"Microphone cleanup failed: {cleanup_error}",
                            )
                        )
                self.events.put(("voice_error", f"Microphone could not start: {exc}"))

    def _on_release(self, key: Any) -> None:
        if key != self._push_to_talk_key:
            return
        with self._capture_lock:
            if not self._pressed:
                return
            self._pressed = False
            if not self._recording or self._stream is None:
                return
            stream = self._stream
            stop_error = None
            try:
                stream.stop()
            except Exception as exc:
                stop_error = exc
            try:
                stream.close()
            except Exception as exc:
                self.events.put(("voice_error", f"Microphone recording failed: {exc}"))
                self._recording = False
                self._stream = None
                return
            if stop_error is not None:
                self.events.put(
                    ("voice_error", f"Microphone recording failed: {stop_error}")
                )
                self._recording = False
                self._stream = None
                return
            self._stream = None
            self._recording = False
            with self._audio_lock:
                blocks = self._audio_blocks
                self._audio_blocks = []
        if not blocks:
            self.events.put(("status", "No microphone audio was captured."))
            return
        try:
            audio = self._numpy.concatenate(blocks, axis=0).reshape(-1)
        except Exception as exc:
            self.events.put(("voice_error", f"Captured audio could not be prepared: {exc}"))
            return
        threading.Thread(
            target=self._transcribe_and_send,
            args=(audio,),
            name="kerstro-transcription",
            daemon=True,
        ).start()

    def _begin_speech(self) -> None:
        self._speech_active.set()
        with self._capture_lock:
            stream = self._stream
            self._stream = None
            self._recording = False
            with self._audio_lock:
                self._audio_blocks = []
            if stream is not None:
                stop_error = None
                try:
                    stream.stop()
                except Exception as exc:
                    stop_error = exc
                    self.events.put(
                        ("voice_error", f"Microphone could not pause for speech: {exc}")
                    )
                try:
                    stream.close()
                except Exception as exc:
                    raise SpeechError(
                        f"Microphone capture could not stop before speech: {exc}"
                    ) from exc
                if stop_error is not None:
                    raise SpeechError(
                        "Microphone capture could not confirm it had stopped before speech."
                    ) from stop_error

    def _end_speech(self) -> None:
        self._speech_active.clear()

    def _capture_audio(self, indata: Any, _frames: int, _time_info: Any, status: Any) -> None:
        if status:
            self.events.put(("voice_error", f"Microphone status: {status}"))
        with self._audio_lock:
            self._audio_blocks.append(indata.copy())

    @timed_span("transcription")
    def _transcribe_and_send(self, audio: Any) -> None:
        try:
            if self._transcriber is None:
                self.events.put(
                    (
                        "status",
                        f"Loading local speech model '{self.model_name}' "
                        "(first use may download it)...",
                    )
                )
                self._transcriber = Transcriber(
                    model_name=self.model_name,
                    device=self.device,
                    compute_type=self.compute_type,
                )
            self.events.put(("status", "Transcribing locally..."))
            transcript = self._transcriber.transcribe(audio)
            if transcript:
                self.events.put(("transcript", transcript))
            else:
                self.events.put(("status", "No speech was recognized."))
        except TranscriptionError as exc:
            self.events.put(("voice_error", str(exc)))
