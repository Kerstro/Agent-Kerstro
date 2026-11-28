import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import kerstro.runtime as runtime
from kerstro.brain.contracts import ToolCall
from kerstro.hands.tool_registry import ToolRegistry


ROOT = Path(__file__).resolve().parents[1]


class ToolSurfaceTests(unittest.TestCase):
    def test_flat_surface_matches_tool_map(self):
        registered = {spec.name for spec in runtime.Runtime(enable_voice=False).agent.tools.specs}
        mapped = {
            item["name"]
            for item in json.loads((ROOT / "docs" / "tool_map.json").read_text(encoding="utf-8"))["tools"]
        }
        self.assertEqual(registered, mapped)

    def test_dispatch_surface_has_valid_json_schemas(self):
        rt = runtime.Runtime(enable_voice=False)
        dispatch = ToolRegistry(
            workspace=rt.workspace,
            memory_path=rt.memory_path,
            action_log=rt.action_log,
            approval_broker=rt.approvals,
            automation=rt.automation,
            owner_mode=True,
            system_tools=rt.system_tools,
            app_knowledge=rt.app_knowledge,
            screen_tools=rt.screen_tools,
            browser_tools=rt.browser_tools,
            document_tools=rt.document_tools,
            planning_tools=rt.planning_tools,
            tool_surface="dispatch",
        )
        self.assertTrue(dispatch.specs)
        for spec in dispatch.specs:
            self.assertEqual(spec.parameters["type"], "object")
            self.assertIn("action", spec.parameters["properties"])
            self.assertIn("arguments", spec.parameters["properties"])

    def test_dispatch_surface_keeps_legacy_aliases(self):
        rt = runtime.Runtime(enable_voice=False)
        dispatch = ToolRegistry(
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
        )
        self.assertIn("system_info", dispatch._dispatch_aliases)
        self.assertIn("system", {spec.name for spec in dispatch.specs})
        self.assertIn("not an available tool", dispatch.execute(ToolCall("missing_legacy_name", {})))

    def test_registered_tools_have_metadata(self):
        for spec in runtime.Runtime(enable_voice=False).agent.tools.specs:
            self.assertTrue(spec.family)
            self.assertIn(spec.risk, {"safe", "risky"})


if __name__ == "__main__":
    unittest.main()
