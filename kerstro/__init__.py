"""Kerstro's limb-oriented public namespace."""

from kerstro.brain.contracts import ToolCall, ToolSpec

__all__ = ["Agent", "ToolCall", "ToolSpec", "ToolRegistry"]


def __getattr__(name: str):
    if name == "Agent":
        from .brain import Agent

        return Agent
    if name == "ToolRegistry":
        from kerstro.hands.tool_registry import ToolRegistry

        return ToolRegistry
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
