"""Standard OS-operated browser controls and dependency-free web retrieval."""

from __future__ import annotations

import html.parser
import io
import time
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path
from typing import Any, Callable

from kerstro.performance import timed_span


class BrowserToolError(Exception):
    """A plain-language browser operation failure."""


class _TextParser(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.links: list[tuple[str, str]] = []
        self._link = ""
        self._text: list[str] = []
        self._ignore = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "noscript"}:
            self._ignore += 1
        if tag == "a":
            self._link = dict(attrs).get("href") or ""
            self._text = []

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript"} and self._ignore:
            self._ignore -= 1
        if tag == "a" and self._link:
            label = " ".join(" ".join(self._text).split())
            if label:
                self.links.append((label, self._link))
            self._link = ""
            self._text = []

    def handle_data(self, data: str) -> None:
        if self._ignore:
            return
        text = " ".join(data.split())
        if text:
            self.parts.append(text)
            if self._link:
                self._text.append(text)


class BrowserTools:
    def __init__(
        self,
        *,
        automation: Any,
        screen_tools: Any,
        system_tools: Any,
        default_browser: str = "system",
        url_launcher: Callable[[str], bool] | None = None,
        performance_trace: Any | None = None,
    ) -> None:
        self.automation = automation
        self.screen_tools = screen_tools
        self.system_tools = system_tools
        self.default_browser = default_browser
        self._url_launcher = url_launcher or (
            lambda url: webbrowser.open(url, new=0, autoraise=True)
        )
        self._performance_trace = performance_trace

    @property
    def definitions(self) -> list[tuple[str, str, dict[str, Any], Callable[[dict[str, Any]], str]]]:
        props = {
            "browser_open": {"url": {"type": "string"}},
            "browser_tabs": {},
            "browser_read_page": {},
            "browser_click": {"target": {"type": "string"}},
            "browser_fill": {"target": {"type": "string"}, "text": {"type": "string"}},
            "browser_download": {"url": {"type": "string"}, "destination": {"type": "string"}},
            "browser_screenshot": {"path": {"type": "string"}},
            "browser_wait": {"target": {"type": "string"}, "timeout_ms": {"type": "integer"}},
            "web_fetch": {"url": {"type": "string"}},
            "web_search": {"query": {"type": "string"}},
        }
        descriptions = {
            "browser_open": "Open a URL through the operating system in the user's normal browser.",
            "browser_tabs": "List visible browser tabs exposed by Windows UI Automation.",
            "browser_read_page": "Copy and read visible text from the focused browser page.",
            "browser_click": "Click a visible browser target by its accessible label or on-screen text.",
            "browser_fill": "Focus a visible browser field by its accessible label, then type and verify text.",
            "browser_download": "Download a URL directly to a local path.",
            "browser_screenshot": "Save a screenshot of the focused browser window.",
            "browser_wait": "Wait for accessible text or OCR text in the focused browser window.",
            "web_fetch": "Fetch and extract text and links from an HTTP(S) page without browser automation.",
            "web_search": "Search the web using the free DuckDuckGo HTML endpoint.",
        }
        result = []
        for name, properties in props.items():
            schema = {
                "type": "object",
                "properties": properties,
                "required": list(properties),
                "additionalProperties": False,
            }
            result.append((name, descriptions[name], schema, getattr(self, name)))
        return result

    @timed_span("browser_action")
    def browser_open(self, args: dict[str, Any]) -> str:
        url = self._url(args["url"])
        if not self._url_launcher(url):
            raise BrowserToolError(
                "Windows could not open the URL in the configured default browser."
            )
        self.automation.refresh_windows()
        return f"Opened {url} using the system browser."

    def open_browser(self) -> str:
        if not self._url_launcher("about:blank"):
            raise BrowserToolError("Windows could not open the system browser.")
        self.automation.refresh_windows()
        return "Opened the system browser."

    @timed_span("browser_action")
    def browser_tabs(self, _args: dict[str, Any]) -> str:
        window = self._browser_window()
        controls = self.automation._controls(window, max_depth=2)
        tabs = []
        for control in controls:
            name, _automation_id, control_type = self.automation._control_identity(control)
            if control_type.casefold() in {"tabitem", "tab"} and name.strip():
                tabs.append(name.strip())
        title = str(window.window_text()).strip()
        return "[Untrusted browser tab titles]\n" + (
            "\n".join(f"- {name}" for name in tabs) if tabs else f"- {title}"
        )

    @timed_span("browser_action")
    def browser_read_page(self, _args: dict[str, Any]) -> str:
        window = self._browser_window()
        text = self._copy_selection(window, ("ctrl", "a"))
        if not text.strip():
            raise BrowserToolError(
                "The focused browser page did not expose copyable visible text."
            )
        return "[Untrusted browser page text]\n" + text[:50000]

    @timed_span("browser_action")
    def browser_click(self, args: dict[str, Any]) -> str:
        target = str(args["target"]).strip()
        if not target:
            raise BrowserToolError("A visible browser target description is required.")
        window = self._browser_window()
        return self.screen_tools.smart_click(
            {"target": target, "window": str(window.window_text())}
        )

    @timed_span("browser_action")
    def browser_fill(self, args: dict[str, Any]) -> str:
        target = str(args["target"]).strip()
        if not target:
            raise BrowserToolError("A visible browser field description is required.")
        window = self._browser_window()
        self.screen_tools.smart_click(
            {"target": target, "window": str(window.window_text())}
        )
        self.screen_tools.keyboard_hotkey({"keys": ["ctrl", "a"]})
        self.screen_tools.keyboard_type({"text": str(args["text"])})
        actual = self._copy_selection(window, ("ctrl", "a"))
        if actual != str(args["text"]):
            raise BrowserToolError("Browser field did not pass value verification.")
        return f"Filled and verified the visible field '{target}'."

    @timed_span("browser_action")
    def browser_download(self, args: dict[str, Any]) -> str:
        url = self._url(args["url"])
        destination = Path(args["destination"]).expanduser().resolve()
        destination.parent.mkdir(parents=True, exist_ok=True)
        request = urllib.request.Request(url, headers={"User-Agent": "Kerstro/2.0"})
        with urllib.request.urlopen(request, timeout=60) as response:
            content = response.read()
        destination.write_bytes(content)
        if destination.stat().st_size != len(content):
            raise BrowserToolError("The browser download did not pass verification.")
        return f"Downloaded {len(content)} bytes to {destination}."

    @timed_span("browser_action")
    def browser_screenshot(self, args: dict[str, Any]) -> str:
        destination = Path(args["path"]).expanduser().resolve()
        destination.parent.mkdir(parents=True, exist_ok=True)
        window = self._browser_window()
        image = self.screen_tools._capture(
            {"mode": "window", "window": str(window.window_text())}
        )
        image.save(destination, format="PNG")
        if not destination.is_file():
            raise BrowserToolError("Browser screenshot was not written.")
        return f"Saved browser-window screenshot to {destination}."

    @timed_span("browser_action")
    def browser_wait(self, args: dict[str, Any]) -> str:
        target = str(args["target"]).strip()
        if not target:
            raise BrowserToolError("A visible browser target description is required.")
        timeout = min(max(int(args.get("timeout_ms", 30000)), 1), 30000) / 1000
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            window = self._browser_window()
            self.automation.refresh_controls(window)
            for control in self.automation._controls(window, max_depth=2):
                name, automation_id, _kind = self.automation._control_identity(control)
                if target.casefold() in f"{name} {automation_id}".casefold():
                    return f"Found accessible browser target '{target}'."
            image = self.screen_tools._capture(
                {"mode": "window", "window": str(window.window_text())}
            )
            buffer = io.BytesIO()
            image.save(buffer, format="PNG")
            labels = self.screen_tools._ocr_labels(buffer.getvalue())
            if any(target.casefold() in text.casefold() for *_bounds, text in labels):
                return f"Found visible browser text '{target}'."
            time.sleep(0.2)
        raise BrowserToolError(
            f"Browser target '{target}' did not appear before timeout."
        )

    @timed_span("browser_action")
    def web_fetch(self, args: dict[str, Any]) -> str:
        url = self._url(args["url"])
        request = urllib.request.Request(url, headers={"User-Agent": "Kerstro/2.0"})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                raw = response.read(2_000_000)
                content_type = response.headers.get("Content-Type", "")
        except Exception as exc:
            raise BrowserToolError(f"Page fetch failed: {exc}") from exc
        if "text" not in content_type and "html" not in content_type:
            return f"Fetched {url}; content type is {content_type}; binary body omitted."
        parser = _TextParser()
        parser.feed(raw.decode("utf-8", errors="replace"))
        links = "\n".join(
            f"- {label}: {urllib.parse.urljoin(url, href)}"
            for label, href in parser.links[:100]
        )
        return f"Fetched {url}\n\n{' '.join(parser.parts)[:50000]}\n\nLinks:\n{links}"

    @timed_span("browser_action")
    def web_search(self, args: dict[str, Any]) -> str:
        query = str(args["query"]).strip()
        if not query:
            raise BrowserToolError("A search query is required.")
        url = "https://html.duckduckgo.com/html/?" + urllib.parse.urlencode({"q": query})
        request = urllib.request.Request(
            url, headers={"User-Agent": "Mozilla/5.0 Kerstro/2.0"}
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                raw = response.read(1_000_000).decode("utf-8", errors="replace")
        except Exception as exc:
            raise BrowserToolError(f"Web search failed: {exc}") from exc
        parser = _TextParser()
        parser.feed(raw)
        return "\n".join(
            f"- {label}: {urllib.parse.urljoin(url, link)}"
            for label, link in parser.links[:20]
        ) or "No search results were extracted."

    def _browser_window(self) -> Any:
        windows = self.automation._windows()
        browser_names = {
            "chrome",
            "google chrome",
            "edge",
            "microsoft edge",
            "firefox",
            "mozilla firefox",
            "comet",
            "opera",
            "brave",
        }
        configured = self.default_browser.casefold().strip()
        if configured and configured != "system":
            browser_names.add(configured)
        matches = [
            window
            for window in windows
            if any(
                marker in str(window.window_text()).casefold()
                for marker in browser_names
            )
        ]
        if not matches:
            raise BrowserToolError(
                "No normal browser window is open. Open the user's browser first."
            )
        window = next(
            (
                candidate
                for candidate in matches
                if hasattr(candidate, "is_active") and candidate.is_active()
            ),
            matches[0],
        )
        window.set_focus()
        if hasattr(window, "is_active") and not window.is_active():
            raise BrowserToolError("The browser window could not be focused.")
        return window

    def _copy_selection(self, window: Any, select_keys: tuple[str, ...]) -> str:
        window.set_focus()
        previous = self.system_tools.clipboard_read({})
        try:
            self.screen_tools.keyboard_hotkey({"keys": list(select_keys)})
            self.screen_tools.keyboard_hotkey({"keys": ["ctrl", "c"]})
            time.sleep(0.1)
            return self.system_tools.clipboard_read({})
        finally:
            self.screen_tools.keyboard_hotkey({"keys": ["esc"]})
            self.system_tools.clipboard_write({"text": previous})

    @staticmethod
    def _url(value: Any) -> str:
        url = str(value).strip()
        parsed = urllib.parse.urlsplit(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise BrowserToolError("Only complete HTTP(S) URLs are accepted.")
        return url
