import json
import tempfile
import unittest
from pathlib import Path

from kerstro.brain.agent import Agent
from bench.run_bench import run_benchmark
from kerstro.brain.contracts import ToolCall
from kerstro.performance import PerformanceTrace, timed_span


class PerformanceTraceTests(unittest.TestCase):
    def test_records_allowlisted_metadata_without_payloads(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trace.jsonl"
            trace = PerformanceTrace(path)

            trace.record(
                "model_call",
                12.5,
                outcome="completed",
                provider="ollama",
                tokens_in_estimate=20,
                tokens_out_estimate=3,
            )

            record = json.loads(path.read_text(encoding="utf-8").splitlines()[0])
            self.assertEqual(record["action"], "timing:model_call")
            self.assertEqual(record["duration_ms"], 12.5)
            self.assertEqual(record["provider"], "ollama")
            self.assertNotIn("arguments", record)
            self.assertNotIn("content", record)

    def test_rejects_unapproved_metadata_fields(self):
        with tempfile.TemporaryDirectory() as directory:
            trace = PerformanceTrace(Path(directory) / "trace.jsonl")
            with self.assertRaisesRegex(ValueError, "Unsupported performance field"):
                trace.record("tool_call", 1, prompt="private prompt")

    def test_timed_span_records_success_and_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            trace = PerformanceTrace(Path(directory) / "trace.jsonl")

            class Component:
                _performance_trace = trace

                @timed_span("browser_action")
                def succeed(self):
                    return "ok"

                @timed_span("browser_action")
                def fail(self):
                    raise RuntimeError("expected")

            component = Component()
            self.assertEqual(component.succeed(), "ok")
            with self.assertRaisesRegex(RuntimeError, "expected"):
                component.fail()

            records = [
                json.loads(line)
                for line in (Path(directory) / "trace.jsonl").read_text(
                    encoding="utf-8"
                ).splitlines()
            ]
            self.assertEqual([item["outcome"] for item in records], ["completed", "failed"])
            self.assertEqual(
                [item["operation"] for item in records], ["succeed", "fail"]
            )

    def test_agent_records_model_tools_and_compaction_without_content(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trace.jsonl"
            trace = PerformanceTrace(path)

            class Tools:
                specs = []

                def begin_turn(self):
                    return None

                def execute(self, _call):
                    return "tool output"

            model_calls = 0

            def provider(*_args, **_kwargs):
                nonlocal model_calls
                model_calls += 1
                if model_calls == 1:
                    yield ToolCall("do_work", {"secret": "private argument"})
                else:
                    yield "Finished."

            agent = Agent(
                name="Test",
                personality="Helpful.",
                provider="fake",
                model="fake",
                stream_provider=provider,
                tools=Tools(),
                performance_trace=trace,
            )
            self.assertEqual("".join(agent.turn("private user text")), "Finished.")

            contents = path.read_text(encoding="utf-8")
            records = [json.loads(line) for line in contents.splitlines()]
            actions = [item["action"] for item in records]
            self.assertEqual(actions.count("timing:model_call"), 2)
            self.assertEqual(actions.count("timing:tool_call"), 1)
            self.assertGreaterEqual(actions.count("timing:context_compaction"), 2)
            model_records = [
                item for item in records if item["action"] == "timing:model_call"
            ]
            self.assertGreater(model_records[0]["tokens_out_estimate"], 0)
            self.assertIsNotNone(model_records[0]["first_token_ms"])
            self.assertNotIn("private user text", contents)
            self.assertNotIn("private argument", contents)
            self.assertNotIn("tool output", contents)

    def test_offline_benchmark_exercises_all_scenarios_without_network(self):
        result = run_benchmark(runs=1, latency_seconds=0)

        self.assertEqual(len(result["scenarios"]), 16)
        self.assertEqual(result["pass_rate"], 1.0)
        self.assertGreater(result["startup_mean_seconds"], 0)


if __name__ == "__main__":
    unittest.main()
