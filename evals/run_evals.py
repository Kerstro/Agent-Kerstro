"""Run small offline checks against the configured tool surface.

The evaluator deliberately uses no provider or network. It checks that common
operator requests have a registered capability and records a stable baseline.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import runtime
from tools import ToolRegistry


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
]


def run(surface: str = "flat") -> dict[str, object]:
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
    results = [
        {
            "task": task,
            "tool": tool if surface == "flat" else dispatch_families.get(tool, tool),
            "pass": (tool if surface == "flat" else dispatch_families.get(tool, tool)) in names,
        }
        for task, tool in TASKS
    ]
    return {"surface": surface, "passed": sum(item["pass"] for item in results), "results": results}


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    output = {"flat": run("flat"), "dispatch": run("dispatch")}
    (root / "evals/baseline_offline.json").write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(output, indent=2))
