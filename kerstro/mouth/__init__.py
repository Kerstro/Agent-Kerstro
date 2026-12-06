"""Outbound communication and speech limb exports."""

__all__ = ["EmailComposer", "SentenceSpeaker", "SpeechError", "SpeechOutput"]


def __getattr__(name: str):
    if name == "EmailComposer":
        from kerstro.hands.email_access import EmailComposer

        return EmailComposer
    if name in {"SentenceSpeaker", "SpeechError", "SpeechOutput"}:
        from .speech import SentenceSpeaker, SpeechError, SpeechOutput

        return {
            "SentenceSpeaker": SentenceSpeaker,
            "SpeechError": SpeechError,
            "SpeechOutput": SpeechOutput,
        }[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
