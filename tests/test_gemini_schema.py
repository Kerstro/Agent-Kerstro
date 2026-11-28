"""Gemini rejects some JSON-Schema shapes with HTTP 400; these guard against regressions."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kerstro.brain.contracts import ToolSpec
from kerstro.brain.providers import _gemini_declaration, _gemini_schema
from kerstro.hands.tool_registry import _coerce_json_strings


def _problems(schema, path="$"):
    found = []
    if isinstance(schema, dict):
        if schema.get("type") == "array" and "items" not in schema:
            found.append(f"{path}: array without items")
        if schema.get("type") == "object" and not schema.get("properties") and path != "$":
            found.append(f"{path}: nested object without properties")
        if "additionalProperties" in schema:
            found.append(f"{path}: additionalProperties")
        for name, sub in (schema.get("properties") or {}).items():
            found += _problems(sub, f"{path}.{name}")
        if isinstance(schema.get("items"), dict):
            found += _problems(schema["items"], path + "[]")
    return found


class GeminiSchemaTests(unittest.TestCase):
    def test_array_without_items_gets_string_items(self):
        cleaned = _gemini_schema({"type": "object", "properties": {"args": {"type": "array"}}})
        self.assertEqual(cleaned["properties"]["args"]["items"], {"type": "string"})

    def test_free_form_nested_object_becomes_json_string(self):
        cleaned = _gemini_schema(
            {"type": "object", "properties": {"headers": {"type": "object"}}, "additionalProperties": False}
        )
        self.assertEqual(cleaned["properties"]["headers"]["type"], "string")
        self.assertNotIn("additionalProperties", cleaned)

    def test_tool_without_inputs_has_no_parameters_block(self):
        spec = ToolSpec("ping", "Check it is alive.", {"type": "object", "properties": {}}, True)
        self.assertNotIn("parameters", _gemini_declaration(spec))

    def test_every_registered_tool_is_gemini_safe(self):
        import kerstro.runtime as runtime

        agent_tools = runtime.Runtime(enable_voice=False).agent.tools.specs
        for spec in agent_tools:
            declaration = _gemini_declaration(spec)
            self.assertEqual(_problems(declaration.get("parameters", {})), [], spec.name)
            json.dumps(declaration)

    def test_json_string_inputs_are_decoded_for_the_tool(self):
        schema = {
            "type": "object",
            "properties": {"headers": {"type": "object"}, "steps": {"type": "array", "items": {"type": "object", "properties": {"arguments": {"type": "object"}}}}},
        }
        out = _coerce_json_strings(
            {"headers": '{"A": "b"}', "steps": [{"arguments": '{"text": "hi"}'}]}, schema
        )
        self.assertEqual(out["headers"], {"A": "b"})
        self.assertEqual(out["steps"][0]["arguments"], {"text": "hi"})


if __name__ == "__main__":
    unittest.main()
