"""Inbound communication and transcription limb exports."""

__all__ = ["EmailAssistant", "Transcriber", "TranscriptionError"]


def __getattr__(name: str):
    if name == "EmailAssistant":
        from kerstro.hands.email_access import EmailAssistant

        return EmailAssistant
    if name in {"Transcriber", "TranscriptionError"}:
        from .transcription import Transcriber, TranscriptionError

        return {
            "Transcriber": Transcriber,
            "TranscriptionError": TranscriptionError,
        }[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
