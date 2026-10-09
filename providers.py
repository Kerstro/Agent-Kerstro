"""Provider adapters. Keep all model-specific code behind stream_reply()."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from collections.abc import Iterator, Sequence
from typing import Any

from contracts import Message, ProviderEvent, ToolCall, ToolSpec


class ProviderError(Exception):
    """A user-facing provider error with a plain-language explanation."""


def stream_reply(
    system: str,
    messages: Sequence[Message],
    *,
    provider: str,
    model: str,
    temperature: float = 0.7,
    ollama_base_url: str = "http://localhost:11434",
    tools: Sequence[ToolSpec] = (),
) -> Iterator[ProviderEvent]:
    """Yield streamed text and, when enabled, normalized tool calls."""
    if provider == "gemini":
        yield from _stream_gemini(system, messages, model, temperature, tools)
    elif provider == "ollama":
        yield from _stream_ollama(
            system, messages, model, temperature, ollama_base_url, tools
        )
    else:
        raise ProviderError(
            f"Unknown provider '{provider}'. Set provider.name to 'gemini' or 'ollama' in config.toml."
        )


def _stream_gemini(
    system: str,
    messages: Sequence[Message],
    model: str,
    temperature: float,
    tools: Sequence[ToolSpec],
) -> Iterator[ProviderEvent]:
    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        raise ProviderError(
            "The Gemini SDK is not installed. Run 'python -m pip install -r requirements.txt'."
        ) from exc

    if not os.environ.get("GOOGLE_API_KEY"):
        raise ProviderError(
            "GOOGLE_API_KEY is missing. Add your AI Studio key to the .env file."
        )

    try:
        client = genai.Client()
        contents = _gemini_contents(messages, types)
        config: dict[str, Any] = {
            "system_instruction": system,
            "temperature": temperature,
        }
        if tools:
            config["tools"] = [
                {
                    "function_declarations": [
                        {
                            "name": tool.name,
                            "description": tool.description,
                            "parameters": _gemini_schema(tool.parameters),
                        }
                        for tool in tools
                    ]
                }
            ]
        response = client.models.generate_content_stream(
            model=model,
            contents=contents,
            config=types.GenerateContentConfig(**config),
        )
        tool_calls: dict[tuple[str, str], ToolCall] = {}
        for chunk in response:
            for candidate in getattr(chunk, "candidates", None) or []:
                content = getattr(candidate, "content", None)
                for part_index, part in enumerate(
                    getattr(content, "parts", None) or []
                ):
                    function_call = getattr(part, "function_call", None)
                    if function_call is not None and getattr(
                        function_call, "name", None
                    ):
                        arguments = getattr(function_call, "args", None) or {}
                        if not isinstance(arguments, dict):
                            arguments = dict(arguments)
                        call_id = getattr(function_call, "id", "") or ""
                        key = (
                            function_call.name,
                            call_id or f"part-{part_index}",
                        )
                        previous = tool_calls.get(key)
                        merged_arguments = (
                            {**previous.arguments, **arguments}
                            if previous is not None
                            else arguments
                        )
                        signature = getattr(part, "thought_signature", None)
                        tool_calls[key] = ToolCall(
                            name=function_call.name,
                            arguments=merged_arguments,
                            call_id=call_id,
                            thought_signature=signature
                            or (
                                previous.thought_signature
                                if previous is not None
                                else None
                            ),
                        )
                    elif getattr(part, "text", None):
                        yield part.text
            if not getattr(chunk, "candidates", None):
                text = getattr(chunk, "text", None)
                if text:
                    yield text
        yield from tool_calls.values()
    except ProviderError:
        raise
    except Exception as exc:
        raise ProviderError(_explain_gemini_error(exc, model)) from exc


def _gemini_schema(schema: Any) -> Any:
    """Gemini's API rejects JSON-Schema keywords it doesn't know, such as
    additionalProperties. Strip them; tools.py still validates arguments."""
    if isinstance(schema, dict):
        return {
            key: _gemini_schema(value)
            for key, value in schema.items()
            if key != "additionalProperties"
        }
    if isinstance(schema, list):
        return [_gemini_schema(item) for item in schema]
    return schema


def _gemini_contents(
    messages: Sequence[Message], types: Any
) -> list[Any]:
    contents = []
    index = 0
    while index < len(messages):
        message = messages[index]
        if message["role"] == "tool":
            parts = []
            while index < len(messages) and messages[index]["role"] == "tool":
                tool_message = messages[index]
                parts.append(
                    types.Part.from_function_response(
                        name=tool_message["name"],
                        response={"result": tool_message["content"]},
                    )
                )
                index += 1
            contents.append(types.Content(role="user", parts=parts))
            continue
        parts = []
        if message.get("content"):
            parts.append(types.Part.from_text(text=message["content"]))
        for tool_call in message.get("tool_calls", []):
            function = tool_call["function"]
            parts.append(
                types.Part(
                    function_call=types.FunctionCall(
                        name=function["name"], args=function["arguments"]
                    ),
                    thought_signature=tool_call.get("thought_signature"),
                )
            )
        if parts:
            contents.append(
                types.Content(
                    role="model" if message["role"] == "assistant" else "user",
                    parts=parts,
                )
            )
        index += 1
    return contents


def _explain_gemini_error(error: Exception, model: str) -> str:
    code = getattr(error, "code", None)
    message = str(error).lower()
    if code in (401, 403) or "api key" in message or "unauthenticated" in message:
        return "Gemini could not authenticate your key. Check GOOGLE_API_KEY in .env."
    if code == 429 or "resource_exhausted" in message or "rate limit" in message:
        return "Gemini's free-tier rate limit was reached. Wait a little and try again."
    if code == 404 or "not found" in message:
        return f"Gemini model '{model}' was not found. Check provider.model in config.toml."
    if any(term in message for term in ("connection", "timed out", "network", "dns")):
        return "Could not connect to Gemini. Check your internet connection and try again."
    return f"Gemini request failed: {error}"


def _stream_ollama(
    system: str,
    messages: Sequence[Message],
    model: str,
    temperature: float,
    base_url: str,
    tools: Sequence[ToolSpec],
) -> Iterator[ProviderEvent]:
    payload: dict[str, Any] = {
        "model": model,
        "messages": _ollama_messages(system, messages),
        "stream": True,
        "options": {"temperature": temperature},
    }
    if tools:
        payload["tools"] = [
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.parameters,
                },
            }
            for tool in tools
        ]
    request = urllib.request.Request(
        f"{base_url.rstrip('/')}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        tool_calls: dict[tuple[str, str], ToolCall] = {}
        with urllib.request.urlopen(request, timeout=60) as response:
            for line in response:
                if not line.strip():
                    continue
                try:
                    data = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ProviderError(
                        "Ollama returned an invalid streaming response."
                    ) from exc
                if "error" in data:
                    detail = str(data["error"])
                    if "model" in detail.lower() and "not found" in detail.lower():
                        raise ProviderError(
                            f"Ollama model '{model}' was not found. Pull it with 'ollama pull {model}'."
                        )
                    raise ProviderError(f"Ollama request failed: {detail}")
                message = data.get("message", {})
                content = message.get("content")
                if content:
                    yield content
                for call_index, item in enumerate(message.get("tool_calls", [])):
                    function = item.get("function", {})
                    arguments = function.get("arguments", {})
                    if isinstance(arguments, str):
                        try:
                            arguments = json.loads(arguments)
                        except json.JSONDecodeError as exc:
                            raise ProviderError(
                                "Ollama returned invalid JSON for tool arguments."
                            ) from exc
                    if not isinstance(arguments, dict):
                        raise ProviderError(
                            "Ollama returned tool arguments that were not an object."
                        )
                    name = function.get("name", "")
                    call_id = item.get("id", "") or ""
                    key = (name, call_id or f"index-{call_index}")
                    previous = tool_calls.get(key)
                    merged_arguments = (
                        {**previous.arguments, **arguments}
                        if previous is not None
                        else arguments
                    )
                    tool_calls[key] = ToolCall(
                        name=name,
                        arguments=merged_arguments,
                        call_id=call_id,
                    )
        yield from tool_calls.values()
    except ProviderError:
        raise
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise ProviderError(
                f"Ollama model '{model}' was not found. Pull it with 'ollama pull {model}'."
            ) from exc
        raise ProviderError(f"Ollama returned HTTP {exc.code}.") from exc
    except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
        raise ProviderError(
            "Could not connect to Ollama. Start Ollama and check its local address."
        ) from exc
    except Exception as exc:
        raise ProviderError(f"Ollama response failed: {exc}") from exc


def _ollama_messages(system: str, messages: Sequence[Message]) -> list[dict[str, Any]]:
    translated: list[dict[str, Any]] = [{"role": "system", "content": system}]
    for message in messages:
        if message["role"] == "tool":
            translated.append(
                {
                    "role": "tool",
                    "tool_name": message["name"],
                    "content": message["content"],
                }
            )
        else:
            tool_calls = [
                {
                    "id": tool_call.get("id", ""),
                    "type": "function",
                    "function": {
                        "name": tool_call["function"]["name"],
                        "arguments": tool_call["function"]["arguments"],
                    },
                }
                for tool_call in message.get("tool_calls", [])
            ]
            translated.append(
                {
                    "role": message["role"],
                    "content": message.get("content", ""),
                    **(
                        {"tool_calls": tool_calls}
                        if tool_calls
                        else {}
                    ),
                }
            )
    return translated