"""Run opt-in, local Windows smoke checks for Kerstro integrations."""

from __future__ import annotations

import shutil
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from typing import Callable

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from kerstro.hands.browser_tools import BrowserTools  # noqa: E402
from kerstro.brain.contracts import ToolCall  # noqa: E402
from kerstro.hands.document_tools import DocumentTools  # noqa: E402
from kerstro.eyes.screen_tools import ScreenTools  # noqa: E402
from kerstro.hands.system_tools import SystemTools  # noqa: E402
from kerstro.eyes.vision import VisionTarget  # noqa: E402


results: list[tuple[str, str, str]] = []


def run_check(name: str, check: Callable[[], str]) -> None:
    try:
        details = check()
    except Exception as exc:
        results.append((name, "FAIL", f"{type(exc).__name__}: {exc}"))
    else:
        results.append((name, "PASS", details))


def launch_app(app: str) -> str:
    from kerstro.skin.rails import ApprovalBroker
    from kerstro.hands.tool_registry import ToolRegistry

    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        broker = ApprovalBroker(
            timeout_seconds=1,
            notify=lambda _kind, _request: None,
            action_log=root / "action-log.jsonl",
        )
        registry = ToolRegistry(
            workspace=root,
            memory_path=root / "memory.txt",
            action_log=root / "action-log.jsonl",
            approval_broker=broker,
            owner_mode=True,
        )
        return registry.execute(ToolCall("open_approved_app", {"app": app}))


def shell_check() -> str:
    with tempfile.TemporaryDirectory() as folder:
        tools = SystemTools(action_log=Path(folder) / "actions.jsonl")
        result = tools.shell(
            {"command": "Write-Output KERSTRO_SMOKE_OK", "shell": "powershell", "timeout": 20}
        )
        if "KERSTRO_SMOKE_OK" not in result:
            raise RuntimeError(result)
        return "PowerShell command executed and output captured."


def clipboard_check() -> str:
    import pyperclip

    previous = pyperclip.paste()
    marker = "Kerstro clipboard smoke check"
    try:
        pyperclip.copy(marker)
        if pyperclip.paste() != marker:
            raise RuntimeError("Clipboard read-back did not match.")
    finally:
        pyperclip.copy(previous)
    return "Clipboard round-trip passed and the prior clipboard text was restored."


def ocr_check() -> str:
    screen = ScreenTools(
        downloads=ROOT / "downloads",
        automation=SimpleNamespace(),
    )
    result = screen.screen_ocr({"mode": "screen"})
    return f"Local OCR ran; recognized {max(0, len(result.splitlines()) - 1)} lines."


def vision_check() -> str:
    from PIL import Image
    from unittest.mock import patch

    state = {"clicked": False}

    class Mouse:
        def click(self, **_kwargs):
            state["clicked"] = True

    class Vision:
        def locate_target(self, _image, _prompt, *, width, height):
            return VisionTarget(description="smoke target", x=3, y=3)

    screen = ScreenTools(
        downloads=ROOT / "downloads",
        automation=SimpleNamespace(_desktop=lambda: SimpleNamespace(windows=lambda: [])),
        vision_provider=Vision(),
        pyautogui_module=Mouse(),
        screenshot_backend=lambda _args: Image.new(
            "RGB", (10, 10), "white" if state["clicked"] else "black"
        ),
    )
    with patch("kerstro.eyes.screen_tools._numbered_ocr_overlay", return_value=(None, [])), patch(
        "kerstro.eyes.screen_tools._virtual_origin", return_value=(0, 0)
    ), patch("kerstro.eyes.screen_tools.time.sleep"):
        result = screen.vision_click({"target": "the smoke target"})
    if "screen changed" not in result:
        raise RuntimeError(result)
    return "Fake vision target was marked, clicked, and verified through a screen diff."


class _SmokePageHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = b"<html><body>Kerstro browser smoke check</body></html>"
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, _format, *_args):
        return


def browser_check() -> str:
    from kerstro.hands.automation import DesktopAutomation
    from kerstro.skin.rails import ApprovalBroker

    server = ThreadingHTTPServer(("127.0.0.1", 0), _SmokePageHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        action_log = root / "actions.jsonl"
        automation = DesktopAutomation(
            approval_broker=ApprovalBroker(
                timeout_seconds=1,
                notify=lambda _kind, _request: None,
                action_log=action_log,
            ),
            action_log=action_log,
        )
        screen = ScreenTools(downloads=root / "downloads", automation=automation)
        system = SystemTools(action_log=action_log)
        browser = BrowserTools(
            automation=automation,
            screen_tools=screen,
            system_tools=system,
        )
        try:
            url = f"http://127.0.0.1:{server.server_port}/"
            browser.browser_open({"url": url})
            import time

            time.sleep(2)
            text = browser.browser_read_page({})
            if "Kerstro browser smoke check" not in text:
                raise RuntimeError("Browser visible text did not match the local test page.")
            return "The system browser opened and copied visible text from a local page."
        finally:
            server.shutdown()


def office_check() -> str:
    candidates = {
        "Word": shutil.which("WINWORD.EXE"),
        "Excel": shutil.which("EXCEL.EXE"),
    }
    installed = [name for name, path in candidates.items() if path]
    if not installed:
        return "SKIP: Word and Excel executables were not found."
    import win32com.client

    opened = []
    try:
        for name in installed:
            prog_id = "Word.Application" if name == "Word" else "Excel.Application"
            app = win32com.client.Dispatch(prog_id)
            app.Visible = False
            opened.append(app)
        return f"COM automation initialized for {', '.join(installed)}."
    finally:
        for app in opened:
            app.Quit()


def main() -> int:
    if sys.platform != "win32":
        print("This smoke test supports Windows only.")
        return 2

    checks: list[tuple[str, Callable[[], str]]] = [
        ("Notepad launch", lambda: launch_app("notepad")),
        ("Calculator launch", lambda: launch_app("calculator")),
        ("File Explorer launch", lambda: launch_app("file_explorer")),
        ("PowerShell shell", shell_check),
        ("Browser DOM", browser_check),
        ("Screen OCR", ocr_check),
        ("Vision click (fake target)", vision_check),
        ("Clipboard round-trip", clipboard_check),
        ("Office COM when installed", office_check),
    ]
    with tempfile.TemporaryDirectory() as folder:
        docs = DocumentTools(downloads=Path(folder))
        text_path = Path(folder) / "smoke.txt"
        run_check(
            "Document read/write",
            lambda: (
                docs.document_write({"path": str(text_path), "content": "Kerstro smoke"})
                and docs.document_read({"path": str(text_path)})
            ),
        )

    for name, check in checks:
        if name == "Office COM when installed":
            try:
                details = check()
                status = "SKIP" if details.startswith("SKIP:") else "PASS"
                results.append((name, status, details))
            except Exception as exc:
                results.append((name, "FAIL", f"{type(exc).__name__}: {exc}"))
        else:
            run_check(name, check)

    for name, status, details in results:
        print(f"{status:4} | {name}: {details}")
    failures = sum(status == "FAIL" for _name, status, _details in results)
    print(f"\n{len(results) - failures} passed/skipped; {failures} failed.")
    print("Notepad, Calculator, and File Explorer may remain open for inspection.")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
