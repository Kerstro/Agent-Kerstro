"""Windows voice input adapter; recognized text uses the shared runtime."""

from __future__ import annotations

import queue
import re
import threading
import time
from collections import deque
from collections.abc import Callable
from typing import Any

from kerstro.mouth.speech import SentenceSpeaker, SpeechError, SpeechOutput
from kerstro.ears.transcription import Transcriber, TranscriptionError
from kerstro.performance import timed_span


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
        self.input_blocksize = int(voice_config.get("input_blocksize", 1024))
        self.input_latency = str(voice_config.get("input_latency", "high"))
        if self.input_blocksize < 0:
            raise VoiceError("voice.input_blocksize must not be negative.")
        if self.input_latency not in {"low", "high"}:
            raise VoiceError("voice.input_latency must be 'low' or 'high'.")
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
        self.model_name = str(voice_config.get("stt_model", "tiny.en"))
        self.device = str(voice_config.get("stt_device", "cpu"))
        self.compute_type = str(voice_config.get("stt_compute_type", "int8"))
        self.beam_size = max(1, int(voice_config.get("stt_beam_size", 1)))
        self.barge_in = bool(voice_config.get("barge_in", True))
        self.wake_word_enabled = bool(voice_config.get("wake_word_enabled", False))
        self.wake_word_phrase = str(
            voice_config.get("wake_word_phrase", "castro")
        ).strip()
        if self.wake_word_enabled and not self.wake_word_phrase:
            raise VoiceError("voice.wake_word_phrase must not be empty.")
        endpoint_ms = max(100, int(voice_config.get("endpoint_silence_ms", 650)))
        self._wake_endpoint_samples = self.sample_rate * endpoint_ms // 1000
        self._wake_timeout_seconds = max(
            1.0, float(voice_config.get("wake_timeout_seconds", 8.0))
        )
        self._wake_max_samples = self.sample_rate * max(
            2, int(voice_config.get("wake_max_utterance_seconds", 12))
        )
        self._listener: Any = None
        self._stream: Any = None
        self._vad_stream: Any = None
        self._wake_stream: Any = None
        self._audio_blocks: list[Any] = []
        self._audio_lock = threading.Lock()
        self._capture_lock = threading.RLock()
        self._transcriber_lock = threading.Lock()
        self._wake_blocks: list[Any] = []
        self._wake_preroll: deque[Any] = deque(maxlen=12)
        self._wake_pending: deque[list[Any]] = deque()
        self._audio_callback_queue: queue.Queue[tuple[Any, Any]] = queue.Queue(
            maxsize=64
        )
        self._audio_worker_stop = threading.Event()
        self._audio_worker: threading.Thread | None = None
        self._last_audio_warning = 0.0
        self._wake_recording = False
        self._wake_transcribing = False
        self._wake_voice_blocks = 0
        self._wake_silence_samples = 0
        self._wake_sample_count = 0
        self._wake_armed_until = 0.0
        self._running = False
        self._speech_active = threading.Event()
        self.vad_energy_threshold = float(
            voice_config.get("vad_energy_threshold", 0.02)
        )
        self.wake_energy_threshold = float(
            voice_config.get("wake_energy_threshold", self.vad_energy_threshold)
        )
        self.wake_silence_threshold = float(
            voice_config.get("wake_silence_threshold", self.wake_energy_threshold)
        )
        self._vad_trigger_blocks = max(1, int(voice_config.get("vad_trigger_blocks", 2)))
        if not 0 < self.vad_energy_threshold <= 1:
            raise VoiceError("voice.vad_energy_threshold must be between 0 and 1.")
        if not 0 < self.wake_energy_threshold <= 1:
            raise VoiceError("voice.wake_energy_threshold must be between 0 and 1.")
        if not 0 < self.wake_silence_threshold <= 1:
            raise VoiceError("voice.wake_silence_threshold must be between 0 and 1.")
        self._recording = False
        self._barge_recording = False
        self._vad_voice_blocks = 0
        self._vad_silence_samples = 0
        self._pressed = False
        self._last_level_event = 0.0
        self._transcriber: Transcriber | None = None
        self.speech.on_speech_start = self._begin_speech
        self.speech.on_speech_end = self._end_speech

    def start(self) -> None:
        if self._listener is not None:
            return
        self._listener = self._keyboard.Listener(
            on_press=self._on_press, on_release=self._on_release
        )
        self._listener.start()
        self._running = True
        try:
            self._start_audio_worker()
            if self.wake_word_enabled:
                with self._capture_lock:
                    self._start_wake_stream_locked()
                self.events.put(
                    (
                        "status",
                        f"Wake word active: say '{self.wake_word_phrase}' followed by a command. "
                        "Audio is processed locally and not saved.",
                    )
                )
            else:
                self.events.put(
                    (
                        "status",
                        f"Voice ready. Hold {self.key_name} to talk; release to send. Speak during Kerstro's reply to interrupt.",
                    )
                )
        except Exception as exc:
            self._running = False
            listener = self._listener
            self._listener = None
            if listener is not None:
                listener.stop()
            self._stop_audio_worker()
            raise VoiceError(f"Wake-word microphone could not start: {exc}") from exc
        self.speech.prewarm()
        threading.Thread(
            target=self._prewarm_transcriber,
            name="kerstro-transcription-prewarm",
            daemon=True,
        ).start()

    def set_mode(self, mode: str) -> None:
        if mode not in {"wake", "push_to_talk"}:
            raise VoiceError("Voice mode must be 'wake' or 'push_to_talk'.")
        wake_word_enabled = mode == "wake"
        if wake_word_enabled == self.wake_word_enabled:
            return
        was_running = self._running
        if was_running:
            self.deactivate()
        self.wake_word_enabled = wake_word_enabled
        if was_running:
            self.start()

    def deactivate(self) -> None:
        """Disable microphone listening without shutting down speech output."""
        self._running = False
        listener = self._listener
        self._listener = None
        if listener is not None:
            listener.stop()
        with self._capture_lock:
            streams = {
                id(stream): stream
                for stream in (self._stream, self._vad_stream, self._wake_stream)
                if stream is not None
            }
            self._stream = None
            self._vad_stream = None
            self._wake_stream = None
            self._recording = False
            self._barge_recording = False
            self._wake_recording = False
            self._wake_armed_until = 0.0
            self._wake_sample_count = 0
            with self._audio_lock:
                self._wake_blocks = []
                self._wake_preroll.clear()
                self._wake_pending.clear()
            for stream in streams.values():
                try:
                    stream.stop()
                finally:
                    stream.close()
            while True:
                try:
                    self._audio_callback_queue.get_nowait()
                except queue.Empty:
                    break
        try:
            self.speech.stop()
        except SpeechError:
            pass

    def stop(self) -> None:
        errors = []
        with self._capture_lock:
            streams = {
                id(stream): stream
                for stream in (self._stream, self._vad_stream, self._wake_stream)
                if stream is not None
            }
            self._stream = None
            self._vad_stream = None
            self._wake_stream = None
            self._recording = False
            self._barge_recording = False
            for stream in streams.values():
                try:
                    stream.stop()
                except Exception as exc:
                    errors.append(exc)
                try:
                    stream.close()
                except Exception as exc:
                    errors.append(exc)
        try:
            self.deactivate()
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
        self._stop_audio_worker()
        if errors:
            raise VoiceError(f"Microphone shutdown failed: {errors[0]}")

    def _start_audio_worker(self) -> None:
        if self._audio_worker is not None and self._audio_worker.is_alive():
            return
        self._audio_worker_stop.clear()
        self._audio_worker = threading.Thread(
            target=self._process_audio_queue,
            name="kerstro-audio-processing",
            daemon=True,
        )
        self._audio_worker.start()

    def _stop_audio_worker(self) -> None:
        self._audio_worker_stop.set()
        worker = self._audio_worker
        if worker is not None:
            worker.join(timeout=1.0)
        self._audio_worker = None

    def _process_audio_queue(self) -> None:
        while not self._audio_worker_stop.is_set():
            try:
                audio, status = self._audio_callback_queue.get(timeout=0.1)
            except queue.Empty:
                continue
            try:
                self._process_audio_block(audio, status)
            except Exception as exc:
                self.events.put(
                    ("voice_error", f"Microphone audio could not be processed: {exc}")
                )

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
        if self.wake_word_enabled:
            return
        with self._capture_lock:
            if self._pressed:
                return
            self._pressed = True
            if self._speech_active.is_set() or self.speech.speaking.is_set():
                if self.barge_in:
                    try:
                        self.speech.stop()
                    except Exception as exc:
                        self.events.put(("voice_error", f"Speech could not stop cleanly: {exc}"))
                    self._speech_active.clear()
                    self.speech.speaking.clear()
                    self.agent_cancel()
                    if self._vad_stream is not None:
                        try:
                            self._vad_stream.stop()
                            self._vad_stream.close()
                        except Exception as exc:
                            self.events.put(
                                ("voice_error", f"Microphone could not switch to listening: {exc}")
                            )
                        self._vad_stream = None
                else:
                    self._pressed = False
                    return
            try:
                self._audio_blocks = []
                self._stream = self._sounddevice.InputStream(
                    samplerate=self.sample_rate,
                    channels=self.channels,
                    dtype="float32",
                    blocksize=self.input_blocksize,
                    latency=self.input_latency,
                    callback=self._capture_audio,
                )
                self._recording = True
                self._stream.start()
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
        if self.wake_word_enabled:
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
            self._stop_wake_stream_locked()
            stream = self._stream
            self._stream = None
            self._recording = False
            with self._audio_lock:
                self._audio_blocks = []
                self._vad_voice_blocks = 0
                self._vad_silence_samples = 0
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
            if self.barge_in and self._vad_stream is None:
                try:
                    self._vad_stream = self._sounddevice.InputStream(
                        samplerate=self.sample_rate,
                        channels=self.channels,
                        dtype="float32",
                        blocksize=self.input_blocksize,
                        latency=self.input_latency,
                        callback=self._capture_audio,
                    )
                    self._vad_stream.start()
                except Exception as exc:
                    self._vad_stream = None
                    raise SpeechError(
                        f"Microphone VAD could not start during speech: {exc}"
                    ) from exc

    def _end_speech(self) -> None:
        self._speech_active.clear()
        with self._capture_lock:
            if self._barge_recording:
                return
            stream = self._vad_stream
            self._vad_stream = None
            if stream is not None:
                try:
                    stream.stop()
                    stream.close()
                except Exception as exc:
                    self.events.put(
                        ("voice_error", f"Microphone VAD could not stop after speech: {exc}")
                    )
            if self.wake_word_enabled and self._running:
                try:
                    self._start_wake_stream_locked()
                except Exception as exc:
                    self.events.put(
                        ("voice_error", f"Wake-word microphone could not restart: {exc}")
                    )

    def _capture_audio(self, indata: Any, _frames: int, _time_info: Any, status: Any) -> None:
        try:
            self._audio_callback_queue.put_nowait((indata.copy(), status))
        except queue.Full:
            now = time.monotonic()
            if now - self._last_audio_warning >= 3.0:
                self._last_audio_warning = now
                self.events.put(
                    (
                        "voice_error",
                        "Microphone processing fell behind and dropped audio. "
                        "Close other apps using the microphone or select another input device.",
                    )
                )

    def _process_audio_block(self, audio: Any, status: Any) -> None:
        if not self._running:
            return
        if status:
            status_text = str(status)
            now = time.monotonic()
            if "overflow" in status_text.casefold():
                if now - self._last_audio_warning >= 3.0:
                    self._last_audio_warning = now
                    self.events.put(
                        (
                            "voice_error",
                            "Microphone input overflow dropped audio. Capture is continuing; "
                            "close other apps using the microphone or select another input device "
                            "if this repeats.",
                        )
                    )
            else:
                self.events.put(("voice_error", f"Microphone status: {status_text}"))
        energy = float(self._numpy.sqrt(self._numpy.mean(self._numpy.square(audio))))
        now = time.monotonic()
        if self._running and now - self._last_level_event >= 0.06:
            self._last_level_event = now
            self.events.put(("voice_activity", min(1.0, energy * 12.0)))
        if self.wake_word_enabled and not self._speech_active.is_set():
            self._capture_wake_audio(audio, energy)
            return
        start_barge = False
        finish_barge = False
        with self._audio_lock:
            if self._speech_active.is_set() and self.barge_in:
                self._vad_voice_blocks = (
                    self._vad_voice_blocks + 1
                    if energy >= self.vad_energy_threshold
                    else 0
                )
                if self._vad_voice_blocks >= self._vad_trigger_blocks:
                    self._barge_recording = True
                    self._recording = True
                    self._audio_blocks = [audio]
                    self._vad_silence_samples = 0
                    self._vad_voice_blocks = 0
                    start_barge = True
            elif self._recording:
                self._audio_blocks.append(audio)
                if self._barge_recording:
                    if energy < self.wake_energy_threshold:
                        self._vad_silence_samples += len(audio)
                    else:
                        self._vad_silence_samples = 0
                    if self._vad_silence_samples >= self.sample_rate // 2:
                        finish_barge = True
        if start_barge:
            self.events.put(("status", "Speech interrupted. Listening..."))
            try:
                self.speech.stop()
            except Exception as exc:
                self.events.put(
                    ("voice_error", f"Speech could not be interrupted cleanly: {exc}")
                )
            self.agent_cancel()
        if finish_barge:
            threading.Thread(
                target=self._finish_barge_recording,
                name="kerstro-barge-in",
                daemon=True,
            ).start()

    def _start_wake_stream_locked(self) -> None:
        if self._wake_stream is not None:
            return
        stream = self._sounddevice.InputStream(
            samplerate=self.sample_rate,
            channels=self.channels,
            dtype="float32",
            blocksize=self.input_blocksize,
            latency=self.input_latency,
            callback=self._capture_audio,
        )
        try:
            stream.start()
        except Exception:
            stream.close()
            raise
        self._wake_stream = stream

    def _stop_wake_stream_locked(self) -> None:
        stream = self._wake_stream
        self._wake_stream = None
        if stream is not None:
            stream.stop()
            stream.close()

    def _capture_wake_audio(self, audio: Any, energy: float) -> None:
        start_worker = False
        with self._audio_lock:
            if self._wake_recording:
                self._wake_blocks.append(audio)
                self._wake_sample_count += len(audio)
                if energy < self.wake_silence_threshold:
                    self._wake_silence_samples += len(audio)
                else:
                    self._wake_silence_samples = 0
            elif energy >= self.wake_energy_threshold:
                self._wake_preroll.append(audio)
                self._wake_voice_blocks += 1
                if self._wake_voice_blocks >= self._vad_trigger_blocks:
                    self._wake_recording = True
                    self._wake_blocks = list(self._wake_preroll)
                    self._wake_sample_count = sum(
                        len(block) for block in self._wake_blocks
                    )
                    self._wake_preroll.clear()
                    self._wake_silence_samples = 0
            else:
                self._wake_voice_blocks = 0
                self._wake_preroll.append(audio)

            if self._wake_recording and (
                self._wake_silence_samples >= self._wake_endpoint_samples
                or self._wake_sample_count >= self._wake_max_samples
            ):
                self._wake_pending.append(self._wake_blocks)
                self._wake_blocks = []
                self._wake_recording = False
                self._wake_silence_samples = 0
                self._wake_voice_blocks = 0
                self._wake_sample_count = 0
                if not self._wake_transcribing:
                    self._wake_transcribing = True
                    start_worker = True

        if start_worker:
            threading.Thread(
                target=self._process_wake_utterances,
                name="kerstro-wake-transcription",
                daemon=True,
            ).start()

    def _process_wake_utterances(self) -> None:
        while True:
            with self._audio_lock:
                if not self._wake_pending:
                    self._wake_transcribing = False
                    return
                blocks = self._wake_pending.popleft()
            try:
                self._transcribe_wake_utterance(blocks)
            except TranscriptionError as exc:
                self.events.put(("voice_error", str(exc)))
            except Exception as exc:
                self.events.put(
                    ("voice_error", f"Wake-word audio could not be processed: {exc}")
                )

    def _transcribe_wake_utterance(self, blocks: list[Any]) -> None:
        audio = self._numpy.concatenate(blocks, axis=0).reshape(-1)
        transcript = self._get_transcriber().transcribe(audio)
        if not transcript:
            return
        if time.monotonic() <= self._wake_armed_until:
            self._wake_armed_until = 0.0
            self.events.put(("transcript", transcript))
            return
        command = _wake_command_after_phrase(transcript, self.wake_word_phrase)
        if command is not None:
            if command:
                self.events.put(("transcript", command))
            else:
                self._wake_armed_until = (
                    time.monotonic() + self._wake_timeout_seconds
                )
                self.events.put(("status", "Wake word heard. Say your command now."))

    def _get_transcriber(self) -> Transcriber:
        with self._transcriber_lock:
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
                    beam_size=self.beam_size,
                )
            return self._transcriber

    def _prewarm_transcriber(self) -> None:
        try:
            self._get_transcriber()
        except TranscriptionError as exc:
            self.events.put(("voice_error", str(exc)))

    def _finish_barge_recording(self) -> None:
        with self._capture_lock:
            stream = self._vad_stream
            self._vad_stream = None
            self._recording = False
            self._barge_recording = False
            with self._audio_lock:
                blocks = self._audio_blocks
                self._audio_blocks = []
            if stream is not None:
                try:
                    stream.stop()
                except Exception as exc:
                    self.events.put(("voice_error", f"Barge-in recording failed: {exc}"))
                try:
                    stream.close()
                except Exception as exc:
                    self.events.put(("voice_error", f"Barge-in microphone cleanup failed: {exc}"))
            if self.wake_word_enabled and self._running and not self._speech_active.is_set():
                try:
                    self._start_wake_stream_locked()
                except Exception as exc:
                    self.events.put(
                        ("voice_error", f"Wake-word microphone could not restart: {exc}")
                    )
        if not blocks:
            return
        try:
            audio = self._numpy.concatenate(blocks, axis=0).reshape(-1)
        except Exception as exc:
            self.events.put(("voice_error", f"Barge-in audio could not be prepared: {exc}"))
            return
        threading.Thread(
            target=self._transcribe_and_send,
            args=(audio,),
            name="kerstro-barge-transcription",
            daemon=True,
        ).start()

    @timed_span("transcription")
    def _transcribe_and_send(self, audio: Any) -> None:
        try:
            transcriber = self._get_transcriber()
            self.events.put(("status", "Transcribing locally..."))
            transcript = transcriber.transcribe(audio)
            if transcript:
                self.events.put(("transcript", transcript))
            else:
                self.events.put(("status", "No speech was recognized."))
        except TranscriptionError as exc:
            self.events.put(("voice_error", str(exc)))


def _wake_command_after_phrase(text: str, phrase: str) -> str | None:
    text_words = list(re.finditer(r"[a-z0-9]+", text.casefold()))
    wake_phrases = (phrase, "castro", "kest", "kastro", "hey castro", "hey kest", "hey kerstro")
    for wake_phrase in dict.fromkeys(wake_phrases):
        phrase_words = re.findall(r"[a-z0-9]+", wake_phrase.casefold())
        if not phrase_words or len(text_words) < len(phrase_words):
            continue
        if [word.group() for word in text_words[:len(phrase_words)]] != phrase_words:
            continue
        command_start = text_words[len(phrase_words) - 1].end()
        return text[command_start:].lstrip(" \t\r\n,.;:!?-")
    return None
