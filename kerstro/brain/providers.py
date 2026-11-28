"""Provider adapters. Keep all model-specific code behind stream_reply()."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from collections.abc import Iterator, Sequence
from typing import Any

from kerstro.brain.contracts import Message, ProviderEvent, ToolCall, ToolSpec


class ProviderError(Exception):
    """A user-facing provider error with a plain-language explanation."""

    def __init__(self, message: str, *, retryable: bool = True) -> None:
        super().__init__(message)
        self.retryable = retryable


# Per-provider settings, filled in once at startup by configure_providers().
# Without this, the model name for the primary provider was also sent to the
# fallback provider (a Gemini model name was sent to Ollama, which can't work).
_MODEL_OVERRIDES: dict[str, str] = {}
_OLLAMA_SETTINGS: dict[str, Any] = {
    "num_ctx": 16384,
    "keep_alive": "30m",
    "timeout_seconds": 300,
}
_DEFAULT_MODELS = {"gemini": "gemini-2.5-flash", "ollama": "llama3.2:3b"}


def configure_providers(provider_config: dict[str, Any]) -> None:
    """Read [provider], [provider.gemini] and [provider.ollama] from config.toml."""
    primary = str(provider_config.get("name", "gemini"))
    models = dict(_DEFAULT_MODELS)
    if provider_config.get("model"):
        models[primary] = str(provider_config["model"])
    for name in ("gemini", "ollama"):
        section = provider_config.get(name)
        if isinstance(section, dict) and section.get("model"):
            models[name] = str(section["model"])
    _MODEL_OVERRIDES.clear()
    _MODEL_OVERRIDES.update(models)
    ollama = provider_config.get("ollama")
    if isinstance(ollama, dict):
        for key in ("num_ctx", "keep_alive", "timeout_seconds"):
            if key in ollama:
                _OLLAMA_SETTINGS[key] = ollama[key]


def _google_api_key() -> str:
    key = os.environ.get("GOOGLE_API_KEY", "").strip()
    if not key:
        raise ProviderError(
            "GOOGLE_API_KEY is missing. Add your Google AI Studio key to .env.",
            retryable=False,
        )
    # Google issues keys in more than one format (older ones start with "AIza",
    # newer ones with "AQ."), so don't check a prefix; only catch obvious
    # paste mistakes. Google itself is the real validator.
    if len(key) < 20 or any(character.isspace() for character in key):
        raise ProviderError(
            "GOOGLE_API_KEY looks malformed (too short, or it contains spaces or "
            "a comment). Put the key alone on one line in .env, with no quotes.",
            retryable=False,
        )
    return key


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
    model = _MODEL_OVERRIDES.get(provider, model)
    if provider == "gemini":
        yield from _stream_gemini(system, messages, model, temperature, tools)
    elif provider == "ollama":
        yield from _stream_ollama(
            system, messages, model, temperature, ollama_base_url, tools
        )
    else:
        raise ProviderError(
            f"Unknown provider '{provider}'. Set provider.name to 'gemini' or 'ollama' in config.toml.",
            retryable=False,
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

    api_key = _google_api_key()

    try:
        client = genai.Client(api_key=api_key)
        contents = _gemini_contents(messages, types)
        config: dict[str, Any] = {
            "system_instruction": system,
            "temperature": temperature,
        }
        if tools:
            config["tools"] = [
                {
                    "function_declarations": [
                        _gemini_declaration(tool) for tool in tools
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
        raise ProviderError(
            _explain_gemini_error(exc, model),
            retryable=_gemini_error_is_retryable(exc),
        ) from exc


def _gemini_schema(schema: Any, *, _nested: bool = False) -> Any:
    """Make a tool schema acceptable to Gemini (it rejects several JSON-Schema
    features with HTTP 400). Arguments are still validated against the original
    schema in tools.py.

    - additionalProperties is removed.
    - An array with no "items" gets string items.
    - A nested object with no declared properties (a free-form map) cannot be
      described, so it becomes a string holding JSON; tools.py decodes it.
    """
    if isinstance(schema, list):
        return [_gemini_schema(item, _nested=_nested) for item in schema]
    if not isinstance(schema, dict):
        return schema
    cleaned: dict[str, Any] = {}
    for key, value in schema.items():
        if key == "additionalProperties":
            continue
        if key == "properties" and isinstance(value, dict):
            cleaned[key] = {
                name: _gemini_schema(sub, _nested=True) for name, sub in value.items()
            }
        elif key == "items":
            cleaned[key] = _gemini_schema(value, _nested=True)
        else:
            cleaned[key] = value
    kind = cleaned.get("type")
    if kind == "array" and "items" not in cleaned:
        cleaned["items"] = {"type": "string"}
    if kind == "object" and _nested and not cleaned.get("properties"):
        note = "Provide this as a JSON object encoded in a string."
        description = str(cleaned.get("description", "")).strip()
        return {"type": "string", "description": f"{description} {note}".strip()}
    return cleaned


def _gemini_declaration(tool: Any) -> dict[str, Any]:
    declaration: dict[str, Any] = {"name": tool.name, "description": tool.description}
    parameters = _gemini_schema(tool.parameters)
    if parameters.get("properties"):  # Gemini rejects empty parameter objects
        declaration["parameters"] = parameters
    return declaration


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
    return "Gemini request failed unexpectedly. Check the model, key, and network configuration."


def _gemini_error_is_retryable(error: Exception) -> bool:
    code = getattr(error, "code", None)
    if code in (400, 401, 403, 404):
        return False
    if isinstance(code, int) and code >= 500:
        return True
    message = str(error).lower()
    if code == 429 or any(
        term in message for term in ("resource_exhausted", "rate limit", "quota")
    ):
        return True
    if any(
        term in message
        for term in ("api key", "unauthenticated", "permission denied", "not found")
    ):
        return False
    return True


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
        "keep_alive": _OLLAMA_SETTINGS["keep_alive"],
        "options": {
            "temperature": temperature,
            # Ollama's default context window is small; the tool list alone is
            # several thousand tokens and would be silently cut off.
            "num_ctx": int(_OLLAMA_SETTINGS["num_ctx"]),
        },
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
        with urllib.request.urlopen(
            request, timeout=float(_OLLAMA_SETTINGS["timeout_seconds"])
        ) as response:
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
                            f"Ollama model '{model}' was not found. Pull it with 'ollama pull {model}'.",
                            retryable=False,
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
                f"Ollama model '{model}' was not found. Pull it with 'ollama pull {model}'.",
                retryable=False,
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
