"""Safety, risk, untrusted-content, and audit limb exports."""

from kerstro.brain.contracts import ToolSpec

__all__ = ["ApprovalBroker", "ToolSpec", "append_action_log", "untrusted_tool_data"]


def __getattr__(name: str):
    if name == "ToolSpec":
        return ToolSpec
    if name in {"ApprovalBroker", "append_action_log", "untrusted_tool_data"}:
        from .rails import ApprovalBroker, append_action_log, untrusted_tool_data

        return {
            "ApprovalBroker": ApprovalBroker,
            "append_action_log": append_action_log,
            "untrusted_tool_data": untrusted_tool_data,
        }[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
