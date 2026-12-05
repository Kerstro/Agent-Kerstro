"""Local faster-whisper adapter for captured microphone audio."""

from __future__ import annotations

from typing import Any


class TranscriptionError(Exception):
    """A plain-language speech-recognition error."""


class Transcriber:
    def __init__(
        self,
        *,
        model_name: str = "tiny.en",
        device: str = "cpu",
        compute_type: str = "int8",
        beam_size: int = 1,
    ) -> None:
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise TranscriptionError(
                "faster-whisper is missing. Install the project requirements first."
            ) from exc
        try:
            self._model: Any = WhisperModel(
                model_name, device=device, compute_type=compute_type
            )
            self._beam_size = max(1, beam_size)
        except Exception as exc:
            raise TranscriptionError(
                f"Could not load the local speech model '{model_name}': {exc}"
            ) from exc

    def transcribe(self, audio: Any) -> str:
        try:
            segments, _info = self._model.transcribe(
                audio,
                beam_size=self._beam_size,
                vad_filter=True,
                condition_on_previous_text=False,
            )
            return " ".join(segment.text.strip() for segment in segments).strip()
        except Exception as exc:
            raise TranscriptionError(f"Speech recognition failed: {exc}") from exc
