"""Brain limb implementation exports."""

__all__ = ["Agent", "TurnCancelled", "ProviderError", "stream_reply"]


def __getattr__(name: str):
    if name in {"Agent", "TurnCancelled"}:
        from .agent import Agent, TurnCancelled

        return {"Agent": Agent, "TurnCancelled": TurnCancelled}[name]
    if name in {"ProviderError", "stream_reply"}:
        from .providers import ProviderError, stream_reply

        return {"ProviderError": ProviderError, "stream_reply": stream_reply}[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
