"""Offline and live, isolated benchmarks for the Kerstro agent loop."""

from __future__ import annotations

import argparse
import csv
import json
import math
import shutil
import statistics
import sys
import tempfile
import time
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from kerstro.brain.agent import Agent  # noqa: E402
from kerstro.brain.contracts import ToolCall, ToolSpec  # noqa: E402
from kerstro.performance import PerformanceTrace  # noqa: E402
from kerstro.brain.providers import ProviderError, configure_providers, stream_reply  # noqa: E402


@dataclass(frozen=True)
class Scenario:
    name: str
    prompt: str
    tool_rounds: tuple[tuple[ToolCall, ...], ...] = ()
    history_messages: int = 0
    expected_fact: str = ""


def _tool_specs() -> list[ToolSpec]:
    definitions = {
        "discover_apps": ([], "Discover available local application names."),
        "open_app": (["app"], "Simulate opening a named desktop application."),
        "create_file": (["path", "content"], "Write a file inside the isolated benchmark folder."),
        "read_file": (["path"], "Read a file inside the isolated benchmark folder."),
        "list_files": ([], "List files inside the isolated benchmark folder."),
        "read_uia_tree": ([], "Read a simulated UI Automation control tree."),
        "ocr_window": ([], "Read text from a simulated window image."),
        "browser_read": ([], "Read and extract text from a local HTML page."),
        "csv_summary": (["path"], "Summarize a CSV file inside the benchmark folder."),
        "capture_screen": ([], "Capture a generated image in the benchmark folder."),
        "list_processes": ([], "List simulated local process names."),
        "system_info": ([], "Return local Python and operating-system information."),
    }
    specs = []
    for name, (required, description) in definitions.items():
        properties: dict[str, Any] = {}
        for field in required:
            properties[field] = {"type": "string"}
        specs.append(
            ToolSpec(
                name,
                description,
                {
                    "type": "object",
                    "properties": properties,
                    "required": required,
                    "additionalProperties": False,
                },
                True,
            )
        )
    return specs


class BenchTools:
    specs = _tool_specs()

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.facts: dict[str, Any] = {}
        (self.root / "sample.csv").write_text(
            "name,value\nalpha,2\nbeta,3\n", encoding="utf-8"
        )
        (self.root / "page.html").write_text(
            "<html><body><h1>Local page</h1><p>Benchmark text</p></body></html>",
            encoding="utf-8",
        )

    def begin_turn(self) -> None:
        return None

    def execute(self, call: ToolCall) -> str:
        args = call.arguments
        if call.name == "discover_apps":
            self.facts["apps"] = ["Notepad", "Calculator"]
            return "Available apps: Notepad, Calculator"
        if call.name == "open_app":
            self.facts["opened"] = str(args["app"])
            return f"Opened simulated app {args['app']}."
        if call.name == "create_file":
            path = self._path(args["path"])
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(str(args["content"]), encoding="utf-8")
            self.facts["written"] = str(path.relative_to(self.root))
            return f"Created {path.name}."
        if call.name == "read_file":
            path = self._path(args["path"])
            content = path.read_text(encoding="utf-8")
            self.facts["read"] = content
            return content
        if call.name == "list_files":
            files = sorted(
                path.relative_to(self.root).as_posix()
                for path in self.root.rglob("*")
                if path.is_file()
            )
            self.facts["files"] = files
            return "\n".join(files)
        if call.name == "read_uia_tree":
            self.facts["uia"] = "Window: Notepad; Button: Save; Edit: Document"
            return self.facts["uia"]
        if call.name == "ocr_window":
            self.facts["ocr"] = "Settings Save Cancel"
            return self.facts["ocr"]
        if call.name == "browser_read":
            from kerstro.hands.browser_tools import _TextParser

            parser = _TextParser()
            parser.feed((self.root / "page.html").read_text(encoding="utf-8"))
            self.facts["browser"] = " ".join(parser.parts)
            return self.facts["browser"]
        if call.name == "csv_summary":
            path = self._path(args["path"])
            with path.open(encoding="utf-8", newline="") as source:
                rows = list(csv.DictReader(source))
            total = sum(int(row["value"]) for row in rows)
            self.facts["csv"] = {"rows": len(rows), "total": total}
            return f"Rows: {len(rows)}; value total: {total}."
        if call.name == "capture_screen":
            from PIL import Image

            path = self.root / "capture.png"
            Image.new("RGB", (64, 48), "white").save(path)
            self.facts["capture"] = path.is_file()
            return "Captured and verified a generated 64x48 image."
        if call.name == "list_processes":
            self.facts["processes"] = ["benchmark-process"]
            return "benchmark-process"
        if call.name == "system_info":
            import platform

            self.facts["system"] = platform.system()
            return f"Python {sys.version_info.major}.{sys.version_info.minor}; {platform.system()}."
        return f"Tool execution failed: '{call.name}' is unavailable in the isolated benchmark."

    def _path(self, relative: str) -> Path:
        path = (self.root / relative).resolve()
        try:
            path.relative_to(self.root)
        except ValueError as exc:
            raise ValueError("Benchmark paths must stay inside the temporary folder.") from exc
        return path


def _call(name: str, **arguments: Any) -> ToolCall:
    return ToolCall(name, arguments)


SCENARIOS = [
    Scenario("simple-answer", "Answer with a short greeting."),
    Scenario(
        "app-discovery",
        "Discover which simulated desktop applications are available.",
        ((_call("discover_apps"),),),
        expected_fact="apps",
    ),
    Scenario(
        "open-app",
        "Open the simulated Notepad application.",
        ((_call("open_app", app="Notepad"),),),
        expected_fact="opened",
    ),
    Scenario(
        "type-and-save-note",
        "Create note.txt containing 'hello kerstro', then read it back to verify.",
        (
            (_call("create_file", path="note.txt", content="hello kerstro"),),
            (_call("read_file", path="note.txt"),),
        ),
        expected_fact="read",
    ),
    Scenario(
        "create-folder-files",
        "Create two files under reports/ and list the folder to verify them.",
        (
            (
                _call("create_file", path="reports/a.txt", content="A"),
                _call("create_file", path="reports/b.txt", content="B"),
            ),
            (_call("list_files"),),
        ),
        expected_fact="files",
    ),
    Scenario(
        "read-uia-tree",
        "Read the controls in the simulated Notepad UI Automation tree.",
        ((_call("read_uia_tree"),),),
        expected_fact="uia",
    ),
    Scenario(
        "ocr-window",
        "Read the visible text from the simulated window using OCR.",
        ((_call("ocr_window"),),),
        expected_fact="ocr",
    ),
    Scenario(
        "browser-read",
        "Read the local benchmark web page and report its visible text.",
        ((_call("browser_read"),),),
        expected_fact="browser",
    ),
    Scenario(
        "csv-summary",
        "Summarize sample.csv and report its row count and value total.",
        ((_call("csv_summary", path="sample.csv"),),),
        expected_fact="csv",
    ),
    Scenario(
        "multi-tool-turn",
        "Discover apps, list files, and inspect system information.",
        (
            (
                _call("discover_apps"),
                _call("list_files"),
                _call("system_info"),
            ),
        ),
        expected_fact="system",
    ),
    Scenario(
        "long-history-compaction",
        "Give a short response using the current request.",
        history_messages=36,
    ),
    Scenario(
        "screen-capture",
        "Capture a small generated screen image and verify it exists.",
        ((_call("capture_screen"),),),
        expected_fact="capture",
    ),
    Scenario(
        "process-list",
        "List the simulated local processes.",
        ((_call("list_processes"),),),
        expected_fact="processes",
    ),
    Scenario(
        "file-search",
        "List all files in the isolated benchmark folder.",
        ((_call("list_files"),),),
        expected_fact="files",
    ),
    Scenario(
        "verified-file-write",
        "Create result.txt with 'verified', then read it back.",
        (
            (_call("create_file", path="result.txt", content="verified"),),
            (_call("read_file", path="result.txt"),),
        ),
        expected_fact="read",
    ),
    Scenario("runtime-startup", "Measure isolated runtime initialization."),
]


def _verify(scenario: Scenario, tools: BenchTools, answer: str) -> bool:
    if not scenario.expected_fact:
        return bool(answer.strip())
    fact = tools.facts.get(scenario.expected_fact)
    if scenario.name == "type-and-save-note":
        return fact == "hello kerstro"
    if scenario.name == "create-folder-files":
        return "reports/a.txt" in fact and "reports/b.txt" in fact
    if scenario.name == "csv-summary":
        return fact == {"rows": 2, "total": 5}
    if scenario.name == "screen-capture":
        return fact is True
    return fact is not None


def _startup_scenario() -> tuple[float, bool]:
    import kerstro.runtime as runtime

    with tempfile.TemporaryDirectory(prefix="kerstro-bench-startup-") as directory:
        temp_root = Path(directory)
        shutil.copy2(ROOT / "config.toml", temp_root / "config.toml")
        with patch.object(runtime, "ROOT", temp_root):
            started = time.perf_counter()
            instance = runtime.Runtime(enable_voice=False)
            elapsed = time.perf_counter() - started
        return elapsed, bool(instance.agent.tools.specs)


def _offline_provider(scenario: Scenario, latency_seconds: float):
    round_index = 0

    def provider(*_args: Any, **_kwargs: Any):
        nonlocal round_index
        if latency_seconds:
            time.sleep(latency_seconds)
        if round_index < len(scenario.tool_rounds):
            calls = scenario.tool_rounds[round_index]
            round_index += 1
            yield from calls
        else:
            yield "Benchmark scenario completed."

    return provider


def _live_provider(model_name: str):
    with (ROOT / "config.toml").open("rb") as source:
        config = tomllib.load(source)
    import kerstro.runtime as runtime

    runtime.load_env(ROOT / ".env")
    provider_config = config["provider"]
    section = provider_config.get(model_name, {})
    model = str(section.get("model") or (
        provider_config.get("model")
        if provider_config.get("name") == model_name
        else ""
    ) or ("llama3.2:3b" if model_name == "ollama" else "gemini-2.5-flash"))
    configure_providers(
        {
            **provider_config,
            "name": model_name,
            "model": model,
            "ollama": provider_config.get("ollama", {}),
        }
    )
    return model, stream_reply


def _run_agent_scenario(
    scenario: Scenario,
    *,
    mode: str,
    latency_seconds: float,
    provider_name: str,
    model: str,
    live_stream: Any | None,
) -> tuple[float, bool, list[dict[str, Any]]]:
    with tempfile.TemporaryDirectory(prefix="kerstro-bench-") as directory:
        root = Path(directory)
        tools = BenchTools(root)
        trace_path = root / "trace.jsonl"
        trace = PerformanceTrace(trace_path)
        provider = (
            _offline_provider(scenario, latency_seconds)
            if mode == "offline"
            else live_stream
        )
        agent = Agent(
            name="Kerstro benchmark",
            personality="Complete the benchmark request using only the supplied tools.",
            provider="fake" if mode == "offline" else provider_name,
            model="fake" if mode == "offline" else model,
            temperature=0.0,
            stream_provider=provider,
            tools=tools,
            fallback_provider=None,
            provider_retries=0,
            performance_trace=trace,
        )
        if scenario.history_messages:
            agent.history = [
                {"role": "user" if index % 2 == 0 else "assistant", "content": f"Earlier turn {index}."}
                for index in range(scenario.history_messages)
            ]
        started = time.perf_counter()
        answer = "".join(agent.turn(scenario.prompt))
        elapsed = time.perf_counter() - started
        records = (
            [json.loads(line) for line in trace_path.read_text(encoding="utf-8").splitlines()]
            if trace_path.exists()
            else []
        )
        return elapsed, _verify(scenario, tools, answer), records


def _percentile95(samples: list[float]) -> float:
    ordered = sorted(samples)
    return ordered[max(0, math.ceil(0.95 * len(ordered)) - 1)]


def run_benchmark(
    *,
    mode: str = "offline",
    model: str = "gemini",
    runs: int = 1,
    latency_seconds: float = 1.5,
) -> dict[str, Any]:
    if mode not in {"offline", "live"}:
        raise ValueError("mode must be offline or live.")
    if runs < 1:
        raise ValueError("runs must be positive.")
    if latency_seconds < 0:
        raise ValueError("latency_seconds cannot be negative.")
    live_model = model
    live_stream = None
    live_provider = "fake"
    if mode == "live":
        if model not in {"gemini", "ollama"}:
            raise ValueError("Live model must be gemini or ollama.")
        live_model, live_stream = _live_provider(model)
        live_provider = model

    results = []
    startup_samples = []
    for scenario in SCENARIOS:
        samples: list[float] = []
        passes = 0
        calls: list[int] = []
        tokens_in: list[int] = []
        tokens_out: list[int] = []
        for _ in range(runs):
            if scenario.name == "runtime-startup":
                elapsed, passed = _startup_scenario()
                startup_samples.append(elapsed)
                samples.append(elapsed)
                passes += int(passed)
                continue
            elapsed, passed, records = _run_agent_scenario(
                scenario,
                mode=mode,
                latency_seconds=latency_seconds,
                provider_name=live_provider,
                model=live_model,
                live_stream=live_stream,
            )
            samples.append(elapsed)
            passes += int(passed)
            model_records = [
                item for item in records if item.get("action") == "timing:model_call"
            ]
            calls.append(len(model_records))
            tokens_in.extend(
                int(item["tokens_in_estimate"])
                for item in model_records
                if "tokens_in_estimate" in item
            )
            tokens_out.extend(
                int(item["tokens_out_estimate"])
                for item in model_records
                if "tokens_out_estimate" in item
            )
        results.append(
            {
                "scenario": scenario.name,
                "mean_seconds": round(statistics.mean(samples), 4),
                "p95_seconds": round(_percentile95(samples), 4),
                "model_calls_per_task": round(statistics.mean(calls), 2) if calls else 0,
                "tokens_in_estimate_per_call": (
                    round(statistics.mean(tokens_in), 1) if tokens_in else 0
                ),
                "tokens_out_estimate_per_call": (
                    round(statistics.mean(tokens_out), 1) if tokens_out else 0
                ),
                "pass_rate": round(passes / runs, 4),
                "runs": runs,
            }
        )
    return {
        "mode": mode,
        "model": model if mode == "live" else "scripted fake provider",
        "simulated_latency_seconds_per_call": latency_seconds if mode == "offline" else None,
        "startup_mean_seconds": (
            round(statistics.mean(startup_samples), 4) if startup_samples else None
        ),
        "pass_rate": round(
            sum(result["pass_rate"] for result in results) / len(results), 4
        ),
        "scenarios": results,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("offline", "live"), default="offline")
    parser.add_argument("--model", choices=("gemini", "ollama"), default="gemini")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--latency-seconds", type=float, default=1.5)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = run_benchmark(
        mode=args.mode,
        model=args.model,
        runs=args.runs,
        latency_seconds=args.latency_seconds,
    )
    output = json.dumps(result, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(output + "\n", encoding="utf-8")
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
