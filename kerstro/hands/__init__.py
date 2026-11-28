"""Desktop, browser, document, system, and email actuation adapters."""

from importlib import import_module

_EXPORTS = {
    "BrowserTools": (".browser_tools", "BrowserTools"),
    "DesktopAutomation": (".automation", "DesktopAutomation"),
    "DocumentTools": (".document_tools", "DocumentTools"),
    "EmailAssistant": (".email_access", "EmailAssistant"),
    "EmailComposer": (".email_access", "EmailComposer"),
    "SystemTools": (".system_tools", "SystemTools"),
}
__all__ = list(_EXPORTS)


def __getattr__(name: str):
    target = _EXPORTS.get(name)
    if target is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module_name, symbol_name = target
    return getattr(import_module(module_name, __name__), symbol_name)
