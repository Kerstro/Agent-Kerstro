"""Eyes limb compatibility exports."""

from importlib import import_module

__all__ = ["ScreenTools", "VisionProvider"]

_EXPORTS = {
    "ScreenTools": (".screen_tools", "ScreenTools"),
    "VisionProvider": (".vision", "VisionProvider"),
}


def __getattr__(name: str):
    target = _EXPORTS.get(name)
    if target is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module_name, symbol_name = target
    return getattr(import_module(module_name, __name__), symbol_name)
