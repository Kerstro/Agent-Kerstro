import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from kerstro.skin.activity_indicator import ActivityIndicator
from kerstro.brain.agent import Agent, TurnCancelled
from kerstro.hands.automation import DesktopAutomation
from kerstro.brain.contracts import ToolCall
from kerstro.skin.kerstro_overlay import OverlayWatchdog
from kerstro.skin.rails import ApprovalBroker


class FakeStdin:
    def __init__(self):
        self.buffer = io.StringIO()
        self.closed = False

    def write(self, value):
        return self.buffer.write(value)

    def flush(self):
        return None

    def close(self):
        self.closed = True

    def lines(self):
        return self.buffer.getvalue().splitlines()


class FakeProcess:
    def __init__(self, *_args, **_kwargs):
        self.stdin = FakeStdin()
        self.return_code = None

    def poll(self):
        return self.return_code


class FakeTools:
    specs = []

    def __init__(self, execute=None):
        self.execute_call = execute or (lambda _call: "done")

    def begin_turn(self):
        return None

    def execute(self, call):
        return self.execute_call(call)


class FakeWindow:
    def __init__(self, title):
        self.title = title

    def window_text(self):
        return self.title


class FakeDesktop:
    def windows(self):
        return [FakeWindow("Notepad"), FakeWindow("KerstroOverlay")]


class ActivityIndicatorTests(unittest.TestCase):
    def setUp(self):
        self.processes = []

        def create_process(*args, **kwargs):
            process = FakeProcess(*args, **kwargs)
            self.processes.append(process)
            return process

        self.indicator = ActivityIndicator(
            {"enabled": True, "watchdog_seconds": 2.5},
            process_factory=create_process,
            dependency_available=lambda: True,
            ping_interval=0.05,
        )
        self.addCleanup(self.indicator.close)

    def test_overlapping_activity_is_reference_counted(self):
        self.indicator.begin()
        self.indicator.begin()
        self.assertEqual(self.indicator.active_count, 2)
        self.assertEqual(self.processes[0].stdin.lines(), ["ON"])
        self.indicator.end()
        self.assertEqual(self.processes[0].stdin.lines(), ["ON"])
        self.indicator.end()
        self.assertEqual(self.processes[0].stdin.lines(), ["ON", "OFF"])

    def test_pings_continue_while_active_and_stop_after_last_end(self):
        self.indicator.begin()
        import time

        time.sleep(0.12)
        self.assertIn("PING", self.processes[0].stdin.lines())
        self.indicator.end()
        lines_after_off = self.processes[0].stdin.lines()
        time.sleep(0.08)
        self.assertEqual(self.processes[0].stdin.lines(), lines_after_off)

    def test_disabled_indicator_is_noop(self):
        process_factory = Mock()
        indicator = ActivityIndicator(
            {"enabled": False},
            process_factory=process_factory,
            dependency_available=lambda: True,
        )
        indicator.begin()
        indicator.end()
        process_factory.assert_not_called()

    def test_missing_pyside_is_a_logged_noop(self):
        process_factory = Mock()
        logger = Mock()
        indicator = ActivityIndicator(
            {"enabled": True},
            process_factory=process_factory,
            dependency_available=lambda: False,
            logger=logger,
        )
        indicator.begin()
        indicator.end()
        indicator.begin()
        indicator.end()
        process_factory.assert_not_called()
        logger.warning.assert_called_once()

    def test_stop_all_hides_and_resets_all_outstanding_references(self):
        self.indicator.begin()
        self.indicator.begin()
        self.indicator.stop_all()
        self.assertEqual(self.indicator.active_count, 0)
        self.assertEqual(self.processes[0].stdin.lines(), ["ON", "OFF"])
        self.indicator.end()
        self.assertEqual(self.processes[0].stdin.lines(), ["ON", "OFF"])

    def test_watchdog_hides_overlay_without_recent_pings(self):
        current_time = [1.0]
        watchdog = OverlayWatchdog(
            timeout_seconds=2.5, clock=lambda: current_time[0]
        )
        watchdog.handle("ON")
        current_time[0] = 3.0
        watchdog.handle("PING")
        current_time[0] = 5.49
        self.assertFalse(watchdog.check_timeout())
        current_time[0] = 5.5
        self.assertTrue(watchdog.check_timeout())
        self.assertFalse(watchdog.visible)

    def test_agent_keeps_indicator_on_between_tool_calls(self):
        states = []

        class Indicator:
            def begin(self):
                states.append("ON")

            def end(self):
                states.append("OFF")

        responses = []

        def provider(_system, _messages, **_kwargs):
            responses.append(True)
            if len(responses) == 1:
                yield ToolCall("desktop_action", {})
                yield ToolCall("another_desktop_action", {})
            else:
                yield "Finished."

        agent = Agent(
            name="Kerstro",
            personality="Helpful.",
            provider="fake",
            model="fake",
            stream_provider=provider,
            tools=FakeTools(),
            activity_indicator=Indicator(),
        )
        self.assertEqual("".join(agent.turn("Use the desktop")), "Finished.")
        self.assertEqual(states, ["ON", "OFF"])

    def test_quiet_tool_does_not_start_indicator(self):
        states = []

        class Indicator:
            def begin(self):
                states.append("ON")

            def end(self):
                states.append("OFF")

        provider_calls = [0]

        def provider(*_args, **_kwargs):
            provider_calls[0] += 1
            return iter([ToolCall("think", {})] if provider_calls[0] == 1 else ["Done."])
        agent = Agent(
            name="Kerstro",
            personality="Helpful.",
            provider="fake",
            model="fake",
            stream_provider=provider,
            tools=FakeTools(),
            activity_indicator=Indicator(),
            quiet_tools={"think"},
        )
        self.assertEqual("".join(agent.turn("Think quietly")), "Done.")
        self.assertEqual(states, [])

    def test_indicator_releases_after_tool_exception_and_cancel(self):
        states = []

        class Indicator:
            def begin(self):
                states.append("ON")

            def end(self):
                states.append("OFF")

        provider = lambda *_args, **_kwargs: iter(
            [ToolCall("desktop_action", {}), "Unreachable."]
        )
        failed = Agent(
            name="Kerstro",
            personality="Helpful.",
            provider="fake",
            model="fake",
            stream_provider=provider,
            tools=FakeTools(lambda _call: (_ for _ in ()).throw(RuntimeError("failed"))),
            activity_indicator=Indicator(),
        )
        with self.assertRaisesRegex(Exception, "failed"):
            "".join(failed.turn("Fail"))
        self.assertEqual(states, ["ON", "OFF"])

        states.clear()
        agent = None

        def cancel_on_tool(_call):
            assert agent is not None
            agent.cancel()
            return "Stopped."

        agent = Agent(
            name="Kerstro",
            personality="Helpful.",
            provider="fake",
            model="fake",
            stream_provider=provider,
            tools=FakeTools(cancel_on_tool),
            activity_indicator=Indicator(),
        )
        with self.assertRaises(TurnCancelled):
            "".join(agent.turn("Cancel"))
        self.assertEqual(states, ["ON", "OFF"])

    def test_list_windows_excludes_overlay_window(self):
        with tempfile.TemporaryDirectory() as folder:
            automation = DesktopAutomation(
                approval_broker=ApprovalBroker(
                    timeout_seconds=1,
                    notify=lambda *_args: None,
                    action_log=Path(folder) / "actions.jsonl",
                ),
                action_log=Path(folder) / "actions.jsonl",
                backend=FakeDesktop(),
            )
            self.assertEqual(automation.list_windows({}), "Open windows: Notepad")


if __name__ == "__main__":
    unittest.main()


