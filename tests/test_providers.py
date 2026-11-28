import io
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import os
import urllib.error

from google.genai import types

from kerstro.brain.contracts import ToolCall, ToolSpec
from kerstro.brain.providers import (
    ProviderError,
    _google_api_key,
    _gemini_contents,
    _ollama_messages,
    _stream_gemini,
    _stream_ollama,
    stream_reply,
)


class ProviderTests(unittest.TestCase):
    def test_gemini_tool_call_and_result_messages_use_sdk_parts(self):
        messages = [
            {"role": "user", "content": "Open the workspace."},
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": "call-1",
                        "function": {
                            "name": "open_approved_app",
                            "arguments": {"app": "workspace"},
                        },
                        "thought_signature": b"\x10\x20",
                    }
                ],
            },
            {
                "role": "tool",
                "name": "open_approved_app",
                "tool_call_id": "call-1",
                "content": "Opened the workspace.",
            },
            {
                "role": "tool",
                "name": "create_new_file",
                "tool_call_id": "call-2",
                "content": "Created new file.",
            },
        ]
        contents = _gemini_contents(messages, types)
        self.assertEqual(contents[0].role, "user")
        self.assertEqual(contents[1].parts[0].function_call.name, "open_approved_app")
        self.assertEqual(contents[1].parts[0].thought_signature, b"\x10\x20")
        self.assertEqual(
            contents[2].parts[0].function_response.name, "open_approved_app"
        )
        self.assertEqual(
            contents[2].parts[1].function_response.name, "create_new_file"
        )

    def test_ollama_tool_conversation_is_provider_compatible(self):
        tool_call = {
            "id": "call-1",
            "type": "function",
            "function": {
                "name": "create_new_file",
                "arguments": {"path": "note.txt", "content": "hello"},
            },
        }
        messages = _ollama_messages(
            "Be helpful.",
            [
                {"role": "user", "content": "Create a note."},
                {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [tool_call],
                },
                {
                    "role": "tool",
                    "name": "create_new_file",
                    "tool_call_id": "call-1",
                    "content": "Created the note.",
                },
            ],
        )
        self.assertEqual(messages[0]["role"], "system")
        self.assertEqual(messages[2]["tool_calls"], [tool_call])
        self.assertEqual(messages[3]["role"], "tool")
        self.assertEqual(messages[3]["tool_name"], "create_new_file")

    def test_ollama_stream_normalizes_tool_calls(self):
        response = io.BytesIO(
            (
                json.dumps(
                    {
                        "message": {
                            "tool_calls": [
                                {
                                    "id": "call-1",
                                    "function": {
                                        "name": "open_approved_app",
                                        "arguments": {"app": "workspace"},
                                    },
                                }
                            ]
                        }
                    }
                )
                + "\n"
            ).encode()
        )
        with patch("kerstro.brain.providers.urllib.request.urlopen", return_value=response):
            events = list(
                _stream_ollama(
                    "system",
                    [{"role": "user", "content": "Open the workspace."}],
                    "llama3.2",
                    0.7,
                    "http://localhost:11434",
                    [],
                )
            )
        self.assertEqual(
            events, [ToolCall("open_approved_app", {"app": "workspace"}, "call-1")]
        )

    def test_ollama_partial_tool_call_chunks_are_merged(self):
        chunks = [
            {
                "message": {
                    "tool_calls": [
                        {
                            "id": "call-1",
                            "function": {
                                "name": "create_new_file",
                                "arguments": {"path": "note.txt"},
                            },
                        }
                    ]
                }
            },
            {
                "message": {
                    "tool_calls": [
                        {
                            "id": "call-1",
                            "function": {
                                "name": "create_new_file",
                                "arguments": {"content": "hello"},
                            },
                        }
                    ]
                }
            },
        ]
        response = io.BytesIO(
            "".join(json.dumps(chunk) + "\n" for chunk in chunks).encode()
        )
        with patch("kerstro.brain.providers.urllib.request.urlopen", return_value=response):
            events = list(
                _stream_ollama(
                    "system",
                    [],
                    "llama3.2",
                    0.7,
                    "http://localhost:11434",
                    [],
                )
            )
        self.assertEqual(
            events,
            [
                ToolCall(
                    "create_new_file",
                    {"path": "note.txt", "content": "hello"},
                    "call-1",
                )
            ],
        )

    def test_gemini_stream_yields_text_and_preserves_function_call_signature(self):
        function_part = types.Part(
            function_call=types.FunctionCall(
                name="open_approved_app", args={"app": "workspace"}
            ),
            thought_signature=b"\x12\x34",
        )
        chunk = SimpleNamespace(
            candidates=[
                SimpleNamespace(
                    content=SimpleNamespace(
                        parts=[types.Part(text="Opening it."), function_part]
                    )
                )
            ]
        )
        client = SimpleNamespace(
            models=SimpleNamespace(
                generate_content_stream=lambda **_kwargs: iter([chunk])
            )
        )
        with (
            patch.dict(os.environ, {"GOOGLE_API_KEY": "AIza" + "x" * 30}),
            patch("google.genai.Client", return_value=client),
        ):
            events = list(_stream_gemini("system", [], "test-model", 0.5, []))
        self.assertEqual(events[0], "Opening it.")
        self.assertEqual(
            events[1],
            ToolCall(
                "open_approved_app",
                {"app": "workspace"},
                thought_signature=b"\x12\x34",
            ),
        )

    def test_unknown_provider_is_a_plain_language_provider_error(self):
        with self.assertRaisesRegex(ProviderError, "Unknown provider"):
            list(
                stream_reply(
                    "system",
                    [],
                    provider="not-configured",
                    model="test",
                )
            )

    def test_ollama_connection_failure_is_a_plain_language_error(self):
        with patch(
            "kerstro.brain.providers.urllib.request.urlopen",
            side_effect=urllib.error.URLError("connection refused"),
        ):
            with self.assertRaisesRegex(ProviderError, "Could not connect to Ollama"):
                list(
                    _stream_ollama(
                        "system",
                        [{"role": "user", "content": "hi"}],
                        "llama3.2",
                        0.7,
                        "http://localhost:11434",
                        [],
                    )
                )

    def test_gemini_missing_key_is_reported_without_network_access(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(ProviderError, "GOOGLE_API_KEY is missing"):
                list(_stream_gemini("system", [], "test-model", 0.7, []))

    def test_gemini_malformed_key_is_reported_without_network_access(self):
        with patch.dict(os.environ, {"GOOGLE_API_KEY": "AIza-has a space-and-comment"}):
            with self.assertRaisesRegex(ProviderError, "looks malformed") as error:
                _google_api_key()
        self.assertFalse(error.exception.retryable)

    def test_newer_google_key_format_is_accepted(self):
        with patch.dict(os.environ, {"GOOGLE_API_KEY": "AQ.A" + "x" * 49}):
            self.assertTrue(_google_api_key().startswith("AQ."))

    def test_each_provider_gets_its_own_model_name(self):
        import kerstro.brain.providers as providers

        providers.configure_providers(
            {"name": "gemini", "model": "gemini-test", "ollama": {"model": "llama-test", "num_ctx": 8192}}
        )
        seen = {}

        def fake_ollama(system, messages, model, temperature, base_url, tools):
            seen["ollama"] = model
            yield "ok"

        def fake_gemini(system, messages, model, temperature, tools):
            seen["gemini"] = model
            yield "ok"

        with patch.object(providers, "_stream_ollama", fake_ollama), patch.object(
            providers, "_stream_gemini", fake_gemini
        ):
            list(providers.stream_reply("s", [], provider="gemini", model="gemini-test"))
            list(providers.stream_reply("s", [], provider="ollama", model="gemini-test"))
        providers._MODEL_OVERRIDES.clear()
        self.assertEqual(seen, {"gemini": "gemini-test", "ollama": "llama-test"})

    def test_provider_tool_schemas_are_registered_with_types(self):
        tool = ToolSpec(
            "echo",
            "Echo a string.",
            {
                "type": "object",
                "properties": {"value": {"type": "string"}},
                "required": ["value"],
            },
            True,
        )
        config = types.GenerateContentConfig(
            tools=[
                {
                    "function_declarations": [
                        {
                            "name": tool.name,
                            "description": tool.description,
                            "parameters": tool.parameters,
                        }
                    ]
                }
            ]
        )
        tools = config.tools or []
        function_declarations = tools[0].function_declarations or []
        self.assertEqual(
            function_declarations[0].name, "echo"
        )


if __name__ == "__main__":
    unittest.main()
