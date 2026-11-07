"""Compatibility namespace for Kerstro's limb-oriented architecture."""

from agent import Agent
from contracts import ToolCall, ToolSpec
from tools import ToolRegistry

__all__ = ["Agent", "ToolCall", "ToolSpec", "ToolRegistry"]
