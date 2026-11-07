"""Optional Playwright browser controls and dependency-free page fetching."""

from __future__ import annotations

import html.parser
import json
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable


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
            label = " ".join("".join(self._text).split())
            if label:
                self.links.append((label[:200], self._link[:1000]))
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
        cdp_url: str = "http://127.0.0.1:9222",
        profile_directory: Path,
        default_browser: str = "comet",
        page_factory: Callable[[], Any] | None = None,
        executable_path: str = "",
    ) -> None:
        self.cdp_url = cdp_url
        self.profile_directory = profile_directory
        self.default_browser = default_browser
        self.executable_path = executable_path
        self._playwright: Any | None = None
        self._browser: Any | None = None
        self._context: Any | None = None
        self._page_factory = page_factory

    @property
    def definitions(self) -> list[tuple[str, str, dict[str, Any], Callable[[dict[str, Any]], str]]]:
        props = {
            "browser_open": {
                "url": {"type": "string"},
                "new_page": {"type": "boolean"},
            },
            "browser_tabs": {},
            "browser_read_page": {"selector": {"type": "string"}},
            "browser_click": {"selector": {"type": "string"}},
            "browser_fill": {"selector": {"type": "string"}, "text": {"type": "string"}},
            "browser_download": {"url": {"type": "string"}, "destination": {"type": "string"}},
            "browser_screenshot": {"path": {"type": "string"}},
            "browser_wait": {"selector": {"type": "string"}, "timeout_ms": {"type": "integer"}},
            "web_fetch": {"url": {"type": "string"}},
            "web_search": {"query": {"type": "string"}},
        }
        descriptions = {
            "browser_open": (
                "Open a URL in the running Comet browser; set new_page=true only "
                "when a new page or explicit browser launch is requested."
            ),
            "browser_tabs": "List browser tabs and their current URLs.",
            "browser_read_page": "Read visible DOM text from the active browser page, optionally restricted to a CSS selector.",
            "browser_click": "Click a CSS selector in the active browser page and report the resulting URL/title.",
            "browser_fill": "Fill a CSS selector in the active browser page with text.",
            "browser_download": "Download a URL directly to a local path.",
            "browser_screenshot": "Save a screenshot of the active browser page.",
            "browser_wait": "Wait for a CSS selector in the active browser page.",
            "web_fetch": "Fetch and extract text and links from an HTTP(S) page without browser automation.",
            "web_search": "Search the web using the free DuckDuckGo HTML endpoint.",
        }
        optional_inputs = {
            "browser_read_page": {"selector"},
            "browser_open": {"new_page"},
        }
        result = []
        for name, properties in props.items():
            required = [
                key for key in properties
                if key not in optional_inputs.get(name, set())
            ]
            schema = {"type": "object", "properties": properties, "required": required, "additionalProperties": False}
            result.append((name, descriptions[name], schema, getattr(self, name)))
        return result

    def browser_open(self, args: dict[str, Any]) -> str:
        url = self._url(args["url"])
        page = self._page(new_page=bool(args.get("new_page", False)))
        page.goto(url, wait_until="domcontentloaded", timeout=60000)
        return f"Opened {page.url}; title: {page.title()}."

    def browser_tabs(self, _args: dict[str, Any]) -> str:
        context = self._context_or_page()
        pages = list(getattr(context, "pages", [context]))
        return json.dumps(
            [{"index": index, "title": page.title(), "url": page.url} for index, page in enumerate(pages)],
            ensure_ascii=False,
        )

    def browser_read_page(self, args: dict[str, Any]) -> str:
        page = self._page()
        locator = page.locator(args["selector"]) if args.get("selector") else page.locator("body")
        return str(locator.inner_text(timeout=15000))

    def browser_click(self, args: dict[str, Any]) -> str:
        page = self._page()
        page.locator(args["selector"]).click(timeout=15000)
        page.wait_for_load_state("domcontentloaded", timeout=15000)
        return f"Clicked selector; current page: {page.title()} ({page.url})."

    def browser_fill(self, args: dict[str, Any]) -> str:
        page = self._page()
        page.locator(args["selector"]).fill(args["text"], timeout=15000)
        actual = page.locator(args["selector"]).input_value(timeout=5000)
        if actual != args["text"]:
            raise BrowserToolError("Browser field did not pass value verification.")
        return f"Filled and verified selector on {page.url}."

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

    def browser_screenshot(self, args: dict[str, Any]) -> str:
        destination = Path(args["path"]).expanduser().resolve()
        destination.parent.mkdir(parents=True, exist_ok=True)
        self._page().screenshot(path=str(destination), full_page=True)
        if not destination.is_file():
            raise BrowserToolError("Browser screenshot was not written.")
        return f"Saved page screenshot to {destination}."

    def browser_wait(self, args: dict[str, Any]) -> str:
        timeout = int(args.get("timeout_ms", 30000))
        self._page().locator(args["selector"]).wait_for(timeout=timeout)
        return f"Found selector on {self._page().url}."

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
        links = "\n".join(f"- {label}: {urllib.parse.urljoin(url, href)}" for label, href in parser.links[:100])
        return f"Fetched {url}\n\n{ ' '.join(parser.parts)[:50000] }\n\nLinks:\n{links}"

    def web_search(self, args: dict[str, Any]) -> str:
        query = str(args["query"]).strip()
        if not query:
            raise BrowserToolError("A search query is required.")
        url = "https://html.duckduckgo.com/html/?" + urllib.parse.urlencode({"q": query})
        request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 Kerstro/2.0"})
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

    def _page(self, *, new_page: bool = False) -> Any:
        if self._page_factory is not None:
            page = self._page_factory()
            self._context = getattr(page, "context", self._context)
            return page
        context = self._context_or_page(allow_launch=new_page)
        if new_page:
            return context.new_page()
        pages = list(getattr(context, "pages", []))
        return pages[-1] if pages else context.new_page()

    def _context_or_page(self, *, allow_launch: bool = False) -> Any:
        if self._context is not None:
            return self._context
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:
            raise BrowserToolError("Browser automation needs Playwright; install requirements.txt.") from exc
        playwright = sync_playwright().start()
        self._playwright = playwright
        try:
            browser = playwright.chromium.connect_over_cdp(
                self.cdp_url, timeout=2500
            )
            self._browser = browser
            contexts = browser.contexts
            self._context = contexts[0] if contexts else browser.new_context()
            return self._context
        except Exception as attach_error:
            if allow_launch:
                try:
                    executable = self._browser_executable()
                    if executable is None:
                        raise BrowserToolError(
                            f"No {self.default_browser} executable was found to open explicitly."
                        )
                    self.profile_directory.mkdir(parents=True, exist_ok=True)
                    self._context = playwright.chromium.launch_persistent_context(
                        user_data_dir=str(self.profile_directory),
                        executable_path=str(executable),
                        headless=False,
                        args=["--no-first-run"],
                    )
                    return self._context
                except BrowserToolError:
                    raise
                except Exception as exc:
                    raise BrowserToolError(
                        f"Could not explicitly open {self.default_browser}: {exc}"
                    ) from exc
            raise BrowserToolError(
                f"Could not attach to the running {self.default_browser} browser at "
                f"{self.cdp_url}. Open {self.default_browser} explicitly, then retry."
            ) from attach_error

    def _browser_executable(self) -> Path | None:
        if self.executable_path:
            candidate = Path(self.executable_path).expanduser()
            return candidate if candidate.is_file() else None
        import os
        local = Path(os.environ.get("LOCALAPPDATA", "C:/missing"))
        program = Path(os.environ.get("ProgramFiles", "C:/missing"))
        program_x86 = Path(os.environ.get("ProgramFiles(x86)", "C:/missing"))
        names = {
            "comet": [
                local / "Perplexity/Comet/Application/comet.exe",
                local / "Programs/Comet/Comet.exe",
                program / "Perplexity/Comet/Application/comet.exe",
            ],
            "chrome": [
                local / "Google/Chrome/Application/chrome.exe",
                program / "Google/Chrome/Application/chrome.exe",
                program_x86 / "Google/Chrome/Application/chrome.exe",
            ],
            "edge": [
                local / "Microsoft/Edge/Application/msedge.exe",
                program / "Microsoft/Edge/Application/msedge.exe",
                program_x86 / "Microsoft/Edge/Application/msedge.exe",
            ],
        }.get(self.default_browser.casefold(), [])
        return next((path for path in names if path.is_file()), None)

    @staticmethod
    def _url(value: Any) -> str:
        url = str(value).strip()
        parsed = urllib.parse.urlsplit(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise BrowserToolError("Only complete HTTP(S) URLs are accepted.")
        return url
