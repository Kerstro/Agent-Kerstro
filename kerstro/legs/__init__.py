"""Time, process, and background-task limb exports."""

__all__ = ["Heartbeat", "HeartbeatError", "PlanningTools"]


def __getattr__(name: str):
    if name in {"Heartbeat", "HeartbeatError"}:
        from .heartbeat import Heartbeat, HeartbeatError

        return {"Heartbeat": Heartbeat, "HeartbeatError": HeartbeatError}[name]
    if name == "PlanningTools":
        from kerstro.legs.planning_tools import PlanningTools

        return PlanningTools
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
