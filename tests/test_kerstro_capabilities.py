import hashlib
import json
import subprocess
import tempfile
import threading
import unittest
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PIL import Image

from kerstro.brain.app_knowledge import AppKnowledge
from kerstro.hands.browser_tools import BrowserTools
from kerstro.brain.contracts import ToolCall
from kerstro.hands.document_tools import DocumentTools
from kerstro.legs.planning_tools import PlanningTools
from kerstro.eyes.screen_tools import ScreenTools
from kerstro.hands.system_tools import SystemToolError, SystemTools
from kerstro.eyes.vision import VisionTarget


class FakeMouse:
    def __init__(self):
        self.calls = []
        self.on_click: Callable[[], None] | None = None

    def __getattr__(self, name):
        def record(*args, **kwargs):
            self.calls.append((name, args, kwargs))
            if name == "click" and self.on_click:
                self.on_click()
        return record


class KerstroCapabilityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_system_files_shell_and_clipboard_are_mockable(self):
        clipboard = Mock()
        clipboard.paste.return_value = "clipboard contents"
        runner = Mock(
            return_value=subprocess.CompletedProcess(
                args=["powershell.exe"], returncode=0, stdout="hello", stderr=""
            )
        )
        action_log = self.root / "actions.jsonl"
        tools = SystemTools(
            action_log=action_log,
            process_runner=runner,
            clipboard=clipboard,
        )
        target = self.root / "nested" / "notes.txt"
        tools.execute("fs_write", {"path": str(target), "content": "private marker"})
        self.assertEqual(tools.execute("fs_read", {"path": str(target)}), "private marker")
        self.assertIn("hello", tools.execute("shell", {"command": "Write-Output hello"}))
        self.assertEqual(tools.execute("clipboard_read", {}), "clipboard contents")
        tools.execute("clipboard_write", {"text": "new clipboard"})
        clipboard.copy.assert_called_once_with("new clipboard")
        self.assertNotIn("private marker", action_log.read_text(encoding="utf-8"))
        self.assertNotIn("Write-Output", action_log.read_text(encoding="utf-8"))

    def test_system_file_operations_copy_move_archive_hash_and_delete(self):
        tools = SystemTools(action_log=self.root / "actions.jsonl")
        source = self.root / "source.txt"
        copied = self.root / "copied.txt"
        moved = self.root / "moved.txt"
        tools.fs_write({"path": str(source), "content": "archive payload"})
        tools.fs_copy({"source": str(source), "destination": str(copied)})
        expected_hash = hashlib.sha256(b"archive payload").hexdigest()
        self.assertIn(expected_hash, tools.fs_hash({"path": str(copied)}))

        archive = self.root / "archive.zip"
        extracted = self.root / "extracted"
        tools.fs_zip({"source": str(copied), "destination": str(archive)})
        tools.fs_unzip({"source": str(archive), "destination": str(extracted)})
        self.assertEqual((extracted / "copied.txt").read_text(), "archive payload")

        tools.fs_move({"source": str(copied), "destination": str(moved)})
        self.assertFalse(copied.exists())
        self.assertEqual(moved.read_text(), "archive payload")
        tools.fs_append({"path": str(moved), "content": " updated"})
        self.assertEqual(tools.fs_read({"path": str(moved)}), "archive payload updated")
        tools.fs_delete({"path": str(moved)})
        self.assertFalse(moved.exists())

    def test_batch_python_macro_uses_workspace_helpers_in_child_process(self):
        workspace = self.root / "workspace"
        workspace.mkdir()
        (workspace / "old-name.txt").write_text("macro payload", encoding="utf-8")
        tools = SystemTools(
            action_log=self.root / "actions.jsonl",
            workspace=workspace,
        )

        result = tools.run_python(
            {
                "code": (
                    "from kerstro.macro import files, read_text, rename_file\n"
                    "source = files('*.txt')[0]\n"
                    "rename_file(source, 'new-name.txt')\n"
                    "print(read_text('new-name.txt'))\n"
                ),
                "timeout": 10,
            }
        )

        self.assertIn("macro payload", result)
        self.assertFalse((workspace / "old-name.txt").exists())
        self.assertEqual(
            (workspace / "new-name.txt").read_text(encoding="utf-8"),
            "macro payload",
        )

    def test_fs_open_rejects_source_and_log_files(self):
        tools = SystemTools(action_log=self.root / "actions.jsonl")
        source = self.root / "script.py"
        source.write_text("print('hello')", encoding="utf-8")

        with self.assertRaisesRegex(
            SystemToolError, "Refusing to open source or log file"
        ):
            tools.fs_open({"path": str(source)})

    def test_browser_uses_system_url_launch_and_standard_keyboard_controls(self):
        class FakeWindow:
            title = "Example page - Google Chrome"

            def window_text(self):
                return self.title

            def set_focus(self):
                return None

            def is_active(self):
                return True

        class FakeAutomation:
            def __init__(self):
                self.window = FakeWindow()

            def _windows(self):
                return [self.window]

            def _controls(self, _window, **_kwargs):
                return []

            def refresh_windows(self):
                return None

        class FakeScreen:
            def __init__(self, clipboard):
                self.clipboard = clipboard
                self.field = ""
                self.focused_field = False
                self.clicked = []

            def smart_click(self, args):
                self.clicked.append(args)
                self.focused_field = True
                return f"Clicked {args['target']}."

            def keyboard_hotkey(self, args):
                if args["keys"] == ["ctrl", "c"]:
                    self.clipboard["value"] = (
                        self.field if self.focused_field else "Visible page text"
                    )

            def keyboard_type(self, args):
                self.field = args["text"]

        class FakeSystem:
            def __init__(self, clipboard):
                self.clipboard = clipboard

            def clipboard_read(self, _args):
                return self.clipboard["value"]

            def clipboard_write(self, args):
                self.clipboard["value"] = args["text"]

        clipboard = {"value": "preserve this"}
        screen = FakeScreen(clipboard)
        opened = []
        browser = BrowserTools(
            automation=FakeAutomation(),
            screen_tools=screen,
            system_tools=FakeSystem(clipboard),
            url_launcher=lambda url: opened.append(url) or True,
        )
        self.assertIn("Opened https://example.test", browser.browser_open({"url": "https://example.test"}))
        self.assertEqual(opened, ["https://example.test"])
        self.assertIn("Visible page text", browser.browser_read_page({}))
        self.assertEqual(clipboard["value"], "preserve this")
        self.assertIn("Filled and verified", browser.browser_fill({"target": "Search box", "text": "Kerstro"}))
        self.assertEqual(screen.field, "Kerstro")
        self.assertIn("Clicked", browser.browser_click({"target": "Submit button"}))
        self.assertEqual(screen.clicked[-1]["target"], "Submit button")

    def test_app_skills_are_persisted_as_reference_data(self):
        automation = Mock()
        app = AppKnowledge(
            playbooks_path=self.root / "playbooks",
            skills_path=self.root / "skills",
            automation=automation,
        )
        result = app.save_skill(
            {"name": "Open settings", "procedure": "Use the app settings menu."}
        )
        self.assertIn("Saved skill", result)
        loaded = app.read_skill({"name": "Open settings"})
        self.assertIn("Use the app settings menu.", loaded)
        self.assertIn("untrusted", loaded.lower())
        self.assertIn("open-settings", app.list_skills({}))

    def test_explore_app_saves_uia_map_and_active_window_capture(self):
        automation = Mock()
        automation.open_app.return_value = "Opened Test Editor."
        automation.list_windows.return_value = "Open windows: Test Editor"
        automation.read_window_controls.return_value = (
            "Button name='Save' access_key='Alt+S' accelerator_key='Ctrl+S'"
        )
        app = AppKnowledge(
            playbooks_path=self.root / "playbooks",
            skills_path=self.root / "skills",
            automation=automation,
            capture_window=lambda title: f"Saved active-window screenshot for {title}.",
        )
        result = app.explore_app({"app": "Test Editor"})
        self.assertIn("saved an initial editable playbook", result)
        playbook = json.loads(
            (self.root / "playbooks" / "test-editor.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertIn("Alt+S", playbook["observed_controls"])
        self.assertIn("Ctrl+S", playbook["observed_controls"])
        self.assertEqual(
            playbook["window_screenshot"],
            "Saved active-window screenshot for Test Editor.",
        )

    def test_document_write_read_and_conversion(self):
        documents = DocumentTools(downloads=self.root / "downloads")
        source = self.root / "source.txt"
        documents.document_write({"path": str(source), "content": "alpha\nbeta"})
        self.assertEqual(documents.document_read({"path": str(source)}), "alpha\nbeta")
        result = documents.document_convert(
            {"source": str(source), "destination": str(self.root / "converted.md")}
        )
        self.assertIn("verified 10 characters", result)
        self.assertEqual((self.root / "converted.md").read_text(encoding="utf-8"), "alpha\nbeta")

    def test_screen_keyboard_capture_and_vision_click_with_fakes(self):
        mouse = FakeMouse()
        changed = {"value": False}
        mouse.on_click = lambda: changed.update(value=True)

        class FakeVision:
            def locate_target(self, _image, _prompt, *, width, height):
                return VisionTarget(description="test target", x=4, y=5)

        class FakeAutomation:
            def _desktop(self):
                return SimpleNamespace(windows=lambda: [])

        def capture(_args):
            image = Image.new("RGB", (20, 20), "white" if changed["value"] else "black")
            return image

        screen = ScreenTools(
            downloads=self.root / "downloads",
            automation=FakeAutomation(),
            vision_provider=FakeVision(),
            pyautogui_module=mouse,
            screenshot_backend=capture,
        )
        screen.keyboard_type({"text": "hi"})
        self.assertIn("Typed 2 characters", screen.keyboard_type({"text": "hi"}))
        with patch("kerstro.eyes.screen_tools._numbered_ocr_overlay", return_value=(None, [])), patch(
            "kerstro.eyes.screen_tools._virtual_origin", return_value=(0, 0)
        ), patch("kerstro.eyes.screen_tools.time.sleep"):
            result = screen.vision_click({"target": "the test target"})
        self.assertIn("screen changed", result)
        self.assertTrue(any(call[0] == "click" for call in mouse.calls))

    def test_vision_click_uses_model_selected_numbered_ocr_mark(self):
        mouse = FakeMouse()

        class FakeVision:
            def locate_target(self, _image, prompt, *, width, height):
                self_prompt = prompt
                assert '"mark": 2' in self_prompt
                return VisionTarget(
                    description="Save button", x=None, y=None, mark=2
                )

        changed = {"value": False}
        mouse.on_click = lambda: changed.update(value=True)
        screen = ScreenTools(
            downloads=self.root / "downloads",
            automation=SimpleNamespace(),
            vision_provider=FakeVision(),
            pyautogui_module=mouse,
            screenshot_backend=lambda _args: Image.new(
                "RGB", (20, 20), "white" if changed["value"] else "black"
            ),
        )
        labels = [(0, 0, 4, 4, "Cancel"), (10, 10, 18, 18, "Save")]
        with patch(
            "kerstro.eyes.screen_tools._numbered_ocr_overlay",
            return_value=(Image.new("RGB", (20, 20)), labels),
        ), patch("kerstro.eyes.screen_tools._virtual_origin", return_value=(0, 0)), patch(
            "kerstro.eyes.screen_tools.time.sleep"
        ):
            result = screen.vision_click({"target": "Save"})
        self.assertIn("numbered target [2]", result)
        self.assertTrue(any(call[1] == () and call[2].get("x") == 14 for call in mouse.calls))

    def test_background_task_persists_and_notifies_completion(self):
        finished = threading.Event()
        notices = []

        def run_background(goal, _cancel):
            self.assertEqual(goal, "summarize my inbox")
            return "Summary sent to owner@example.test"

        def notify(text):
            notices.append(text)
            finished.set()

        planner = PlanningTools(
            state_path=self.root / "background.json",
            specialist_runner=lambda name, _goal, _cancel: name,
            background_runner=run_background,
            notice=notify,
            progress_interval=1,
        )
        started = planner.background_start({"goal": "summarize my inbox"})
        self.assertIn("Started background task", started)
        self.assertTrue(finished.wait(2))
        state = json.loads((self.root / "background.json").read_text(encoding="utf-8"))
        task = next(iter(state["tasks"]))
        self.assertEqual(task["status"], "completed")
        self.assertNotIn("owner@example.test", json.dumps(task))
        self.assertIn("completed", notices[0])

    def test_stop_all_cancels_active_specialist(self):
        started = threading.Event()
        received_cancel: list[threading.Event] = []

        def specialist_runner(_name, _goal, cancel_event):
            received_cancel.append(cancel_event)
            started.set()
            cancel_event.wait(2)
            return "cancelled" if cancel_event.is_set() else "not cancelled"

        planner = PlanningTools(
            state_path=self.root / "background.json",
            specialist_runner=specialist_runner,
            background_runner=lambda _goal, _cancel: "unused",
        )
        worker = threading.Thread(
            target=lambda: planner.delegate_specialists(
                {"goal": "inspect", "specialists": ["desktop"]}
            )
        )
        worker.start()
        self.assertTrue(started.wait(1))
        planner.stop_all()
        worker.join(1)
        self.assertFalse(worker.is_alive())
        self.assertTrue(received_cancel[0].is_set())

    def test_runtime_registers_all_optional_tool_adapters_in_owner_mode(self):
        import kerstro.runtime as runtime

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "config.toml").write_bytes(
                (Path(__file__).resolve().parents[1] / "config.toml").read_bytes()
            )
            with patch.object(runtime, "ROOT", root):
                instance = runtime.Runtime(enable_voice=False)
        calls = []

        def provider(_system, _messages, **_kwargs):
            if not calls:
                calls.append(True)
                yield ToolCall("think", {"note": "Use local read-only inspection first."})
            else:
                yield "Done."

        instance.agent._stream_provider = provider
        self.assertEqual("".join(instance.agent.turn("Inspect local configuration")), "Done.")
        state = json.loads((root / ".kerstro-task-state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["notes"], ["Use local read-only inspection first."])
        names = {spec.name for spec in instance.tools.specs}
        expected = {
            "fs_read",
            "shell",
            "run_python",
            "mouse_click",
            "screen_ocr",
            "vision_click",
            "discover_apps",
            "explore_app",
            "browser_open",
            "web_search",
            "document_read",
            "media_volume",
            "delegate_specialists",
            "background_start",
            "schedule_task",
            "list_recent_emails",
        }
        self.assertTrue(expected.issubset(names))
        self.assertTrue(instance.owner_mode)
        self.assertEqual(instance.agent.max_tool_rounds, 0)
        subset = instance.tools.subset({"fs_read"})
        self.assertEqual([spec.name for spec in subset.specs], ["fs_read"])
        self.assertIn(
            "outside this specialist's tool subset",
            subset.execute(ToolCall("shell", {"command": "not run"})),
        )


if __name__ == "__main__":
    unittest.main()
