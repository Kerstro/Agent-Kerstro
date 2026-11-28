import json
import threading
import time
import unittest
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from kerstro.brain.agent import Agent
from kerstro.legs.heartbeat import Heartbeat, HeartbeatError, _parse_clock, _validate_tasks


class HeartbeatTests(unittest.TestCase):
    def test_task_prompt_runs_through_shared_agent_and_persists_notice(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            agent = Agent(
                name="Kerstro",
                personality="Helpful.",
                provider="fake",
                model="test",
                stream_provider=lambda *_args, **_kwargs: iter(["Done."]),
            )
            heartbeat = Heartbeat(
                config={
                    "enabled": False,
                    "tasks": [
                        {
                            "id": "check",
                            "interval_seconds": 60,
                            "prompt": "Check my task.",
                        }
                    ],
                },
                state_path=root / "heartbeat.json",
                agent=agent,
            )
            heartbeat._run_task(heartbeat.tasks[0], threading.Event())
            state = json.loads((root / "heartbeat.json").read_text(encoding="utf-8"))
            self.assertEqual(
                agent.history[-2]["content"], "Check my task."
            )
            self.assertEqual(agent.history[-1]["content"], "Done.")
            self.assertIn("finished: Done.", state["notices"][0]["text"])
            self.assertIn("next_due", state)
            self.assertTrue(heartbeat.dismiss(state["notices"][0]["id"]))
            heartbeat.pause()
            self.assertTrue(heartbeat.paused)
            heartbeat.resume()
            self.assertFalse(heartbeat.paused)

    def test_quiet_hours_support_overnight_window(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            heartbeat = Heartbeat(
                config={
                    "enabled": False,
                    "quiet_hours_start": "22:00",
                    "quiet_hours_end": "07:00",
                    "tasks": [],
                },
                state_path=root / "heartbeat.json",
                agent=Agent(
                    name="Kerstro",
                    personality="",
                    provider="fake",
                    model="test",
                    stream_provider=lambda *_args, **_kwargs: iter(["reply"]),
                ),
            )
            self.assertTrue(
                heartbeat.in_quiet_hours(datetime(2026, 1, 1, 23, 0).astimezone())
            )
            self.assertFalse(
                heartbeat.in_quiet_hours(datetime(2026, 1, 1, 12, 0).astimezone())
            )

    def test_invalid_schedule_and_clock_are_rejected(self):
        with self.assertRaisesRegex(HeartbeatError, "positive interval_seconds"):
            _validate_tasks([{"id": "bad", "interval_seconds": 0, "prompt": "x"}])
        with self.assertRaisesRegex(HeartbeatError, "expected HH:MM"):
            _parse_clock("later")

    def test_due_task_does_not_overlap_and_kill_switch_cancels_it(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            started = threading.Event()
            release = threading.Event()
            calls = []

            def provider(*_args, **_kwargs):
                calls.append(True)
                started.set()
                release.wait(2)
                yield "done"

            agent = Agent(
                name="Kerstro",
                personality="Helpful.",
                provider="fake",
                model="test",
                stream_provider=provider,
            )
            heartbeat = Heartbeat(
                config={
                    "enabled": True,
                    "poll_interval_seconds": 1,
                    "tasks": [
                        {
                            "id": "slow",
                            "interval_seconds": 60,
                            "prompt": "Run this check.",
                        }
                    ],
                },
                state_path=root / "heartbeat.json",
                agent=agent,
            )
            heartbeat._state["next_due"]["slow"] = 0
            heartbeat._schedule_due_tasks()
            self.assertTrue(started.wait(1))
            heartbeat._schedule_due_tasks()
            self.assertEqual(len(calls), 1)
            heartbeat.pause()
            release.set()
            deadline = time.monotonic() + 2
            while heartbeat._running and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertFalse(heartbeat._running)
            self.assertEqual(heartbeat.pending_notices(), [])


if __name__ == "__main__":
    unittest.main()
