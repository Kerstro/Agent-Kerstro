"""Run small offline checks against the configured tool surface.

The evaluator deliberately uses no provider or network. It checks that common
operator requests have a registered capability and records a stable baseline.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import kerstro.runtime as runtime
from kerstro.hands.tool_registry import ToolRegistry


TASKS = [
    ("open an app", "open_approved_app"),
    ("list windows", "list_windows"),
    ("read a file", "fs_read"),
    ("write a file", "fs_write"),
    ("search files", "fs_search"),
    ("run a command", "shell"),
    ("take a screenshot", "screen_capture"),
    ("read screen text", "screen_ocr"),
    ("move the mouse", "mouse_move"),
    ("click a control", "mouse_click"),
    ("type text", "keyboard_type"),
    ("press a key", "keyboard_hotkey"),
    ("open a browser", "browser_open"),
    ("read a web page", "browser_read_page"),
    ("fill a web form", "browser_fill"),
    ("download a file", "browser_download"),
    ("list email", "list_recent_emails"),
    ("search email", "search_emails"),
    ("read email", "read_email"),
    ("summarize inbox", "summarize_inbox"),
    ("create a draft", "create_draft"),
    ("update memory", "update_memory_fact"),
    ("add memory", "add_memory_fact"),
    ("schedule a task", "schedule_task"),
    ("start a background task", "background_start"),
    ("copy a file", "fs_copy"),
    ("append to a file", "fs_append"),
    ("delete a file", "fs_delete"),
    ("list processes", "process_list"),
    ("start a process", "process_start"),
    ("stop a process", "process_kill"),
    ("inspect app knowledge", "discover_apps"),
    ("save a skill", "save_skill"),
    ("read a document", "document_read"),
    ("send a chat reply", "reply_in_chat"),
    ("open browser tabs", "browser_tabs"),
    ("take a screen recording", "screen_record"),
    ("play media", "media_play"),
]


def run(surface: str = "flat") -> dict[str, object]:
    started = time.perf_counter()
    rt = runtime.Runtime(enable_voice=False)
    if surface == "flat":
        names = {spec.name for spec in rt.agent.tools.specs}
    else:
        names = {
            spec.name
            for spec in ToolRegistry(
                workspace=rt.workspace,
                memory_path=rt.memory_path,
                action_log=rt.action_log,
                approval_broker=rt.approvals,
                owner_mode=True,
                system_tools=rt.system_tools,
                app_knowledge=rt.app_knowledge,
                screen_tools=rt.screen_tools,
                browser_tools=rt.browser_tools,
                document_tools=rt.document_tools,
                planning_tools=rt.planning_tools,
                tool_surface="dispatch",
            ).specs
        }
    dispatch_families = {
        "open_approved_app": "act", "list_windows": "see",
        "fs_read": "files", "fs_write": "files", "fs_search": "files",
        "shell": "shell", "screen_capture": "see", "screen_ocr": "see",
        "mouse_move": "act", "mouse_click": "act", "keyboard_type": "act",
        "keyboard_hotkey": "act", "browser_open": "web", "browser_read_page": "web",
        "browser_fill": "web", "browser_download": "web",
        "list_recent_emails": "mail", "search_emails": "mail",
        "read_email": "mail", "summarize_inbox": "mail", "create_draft": "mail",
        "add_memory_fact": "memory", "update_memory_fact": "memory",
        "schedule_task": "task", "background_start": "background",
    }
    if surface == "dispatch":
        dispatch_families.update({spec.name: spec.family for spec in rt.agent.tools.specs})
    results = [
        {
            "task": task,
            "tool": tool if surface == "flat" else dispatch_families.get(tool, tool),
            "pass": (tool if surface == "flat" else dispatch_families.get(tool, tool)) in names,
        }
        for task, tool in TASKS
    ]
    passed = sum(item["pass"] for item in results)
    specs = rt.agent.tools.specs
    if surface == "dispatch":
        specs = ToolRegistry(
            workspace=rt.workspace,
            memory_path=rt.memory_path,
            action_log=rt.action_log,
            approval_broker=rt.approvals,
            owner_mode=True,
            system_tools=rt.system_tools,
            app_knowledge=rt.app_knowledge,
            screen_tools=rt.screen_tools,
            browser_tools=rt.browser_tools,
            document_tools=rt.document_tools,
            planning_tools=rt.planning_tools,
            tool_surface="dispatch",
        ).specs
    tool_text = json.dumps([
        {"name": spec.name, "description": spec.description, "parameters": spec.parameters}
        for spec in specs
    ], separators=(",", ":"))
    # A deterministic approximation is useful offline and avoids a tokenizer
    # dependency in CI; live runs can replace it with provider telemetry.
    token_count = max(1, len(tool_text) // 4)
    return {
        "surface": surface,
        "passed": passed,
        "total": len(results),
        "pass_rate": round(passed / len(results), 4),
        "tool_count": len(specs),
        "tool_list_token_count": token_count,
        "elapsed_seconds": round(time.perf_counter() - started, 4),
        "results": results,
    }


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    output = {"flat": run("flat"), "dispatch": run("dispatch")}
    (root / "evals/baseline_offline.json").write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(output, indent=2))
