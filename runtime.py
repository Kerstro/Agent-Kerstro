"""Console runtime shared by the text and push-to-talk entry points."""

from __future__ import annotations

import json
import os
import queue
import sys
import threading
import time
import tomllib
from pathlib import Path
from typing import Any

from agent import Agent, TurnCancelled
from automation import DesktopAutomation
from email_access import (
    DailyRecipientCap,
    EmailAssistant,
    EmailComposer,
    GmailAPIProvider,
    create_draft_provider,
    create_email_provider,
)
from heartbeat import Heartbeat, HeartbeatError
from providers import ProviderError, stream_reply
from rails import ApprovalBroker, ApprovalRequest
from speech import SentenceSpeaker, SpeechError, SpeechOutput
from tools import ToolRegistry
from voice import VoiceController, VoiceError
from vision import create_vision_provider

ROOT = Path(__file__).resolve().parent


def load_env(path: Path) -> None:
    """Load simple KEY=value entries without overriding existing environment."""
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("\"'")
        if key:
            os.environ.setdefault(key, value)


def _configured_path(root: Path, configured: str) -> Path:
    path = (root / configured).resolve()
    try:
        path.relative_to(root.resolve())
    except ValueError as exc:
        raise ValueError(
            f"Configured path '{configured}' must stay inside the Trillion project folder."
        ) from exc
    return path


class Runtime:
    def __init__(self, *, enable_voice: bool) -> None:
        self.events: queue.Queue[tuple[str, Any]] = queue.Queue()
        self.config = self._load_config()
        load_env(ROOT / ".env")
        paths = self.config["paths"]
        self.workspace = _configured_path(ROOT, paths["workspace"])
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.memory_path = _configured_path(ROOT, paths["memory"])
        self.state_path = _configured_path(ROOT, paths["heartbeat_state"])
        self.action_log = _configured_path(ROOT, paths["action_log"])
        self._last_activity = time.monotonic()
        self._approval_prompt_shown: set[str] = set()
        self._pending_approval_requests: dict[str, ApprovalRequest] = {}
        self._run_lock = threading.Lock()
        rails_config = self.config["rails"]
        tool_config = self.config.get("tools", {})
        approval_timeout = int(rails_config["approval_timeout_seconds"])
        if approval_timeout < 1:
            raise ValueError("rails.approval_timeout_seconds must be positive.")
        self.approvals = ApprovalBroker(
            timeout_seconds=approval_timeout,
            notify=lambda kind, request: self.events.put((kind, request)),
            action_log=self.action_log,
        )
        privacy_config = self.config.get("privacy", {})
        self.vision_provider = create_vision_provider(
            privacy_config,
            ollama_base_url=str(self.config["provider"]["ollama"]["base_url"]),
        )
        self.automation = DesktopAutomation(
            approval_broker=self.approvals,
            action_log=self.action_log,
            config=self.config.get("automation", {}),
            vision_provider=self.vision_provider,
        )
        email_assistant = EmailAssistant(
            provider=create_email_provider(privacy_config, root=ROOT),
            summary_provider=str(privacy_config.get("summarize_with", "ollama")),
            summary_model=str(privacy_config.get("summary_model", "llama3.2")),
            ollama_base_url=str(self.config["provider"]["ollama"]["base_url"]),
            max_results=int(privacy_config.get("max_results", 10)),
        )
        email_composer = None
        if privacy_config.get("enable_email_compose", False):
            reader = create_email_provider(
                {
                    **privacy_config,
                    "gmail_provider": "api",
                    "imap_fallback": False,
                },
                root=ROOT,
            )
            if not isinstance(reader, GmailAPIProvider):
                raise ValueError("Email sending verification requires the Gmail API reader.")
            email_composer = EmailComposer(
                provider=create_draft_provider(privacy_config, root=ROOT),
                approval_broker=self.approvals,
                reader=reader,
                daily_cap=DailyRecipientCap(
                    path=_configured_path(ROOT, paths["email_recipient_cap"]),
                    maximum=int(privacy_config.get("daily_recipient_cap", 10)),
                ),
                max_recipients=int(privacy_config.get("max_recipients", 10)),
            )
        self.tools = ToolRegistry(
            workspace=self.workspace,
            memory_path=self.memory_path,
            action_log=self.action_log,
            approval_broker=self.approvals,
            automation=self.automation,
            email_assistant=email_assistant,
            email_composer=email_composer,
            confirmation_required=set(
                rails_config.get("confirmation_required_tools", [])
            ),
            max_new_file_bytes=int(tool_config.get("max_new_file_bytes", 1_000_000)),
            max_csv_rows=int(tool_config.get("max_csv_rows", 100_000)),
            max_csv_columns=int(tool_config.get("max_csv_columns", 100)),
            max_memory_fact_chars=int(
                tool_config.get("max_memory_fact_chars", 500)
            ),
        )
        provider = self.config["provider"]
        generation = self.config["generation"]
        self.agent = Agent(
            name=self.config["agent"]["name"],
            personality=self.config["agent"]["personality"],
            provider=provider["name"],
            model=provider["model"],
            temperature=float(generation["temperature"]),
            ollama_base_url=provider["ollama"]["base_url"],
            stream_provider=stream_reply,
            tools=self.tools,
            memory_path=self.memory_path,
            max_memory_facts=int(
                self.config.get("memory", {}).get("max_facts_in_prompt", 6)
            ),
            max_tool_rounds=int(generation.get("max_tool_rounds", 8)),
            confirmation_required_tools=set(
                rails_config.get("confirmation_required_tools", [])
            ),
            notice=lambda text: self.events.put(("notice", text)),
        )
        heartbeat_config = self.config["heartbeat"]
        self.heartbeat = Heartbeat(
            config=heartbeat_config,
            state_path=self.state_path,
            agent=self.agent,
            on_error=lambda message: self.events.put(("fatal", message)),
        )
        self.speech: SpeechOutput | None = None
        self.voice: Any = None
        self._stop_listener: Any = None
        if enable_voice and self.config.get("voice", {}).get("enabled", True):
            tts_config = self.config.get("tts", {})
            try:
                self.speech = SpeechOutput(
                    provider=tts_config.get("provider", "windows"),
                    elevenlabs_voice_id=os.environ.get("ELEVENLABS_VOICE_ID")
                    or tts_config.get(
                        "elevenlabs_voice_id", "D11AWvkESE7DJwqIVi7L"
                    ),
                    elevenlabs_model=tts_config.get(
                        "elevenlabs_model", "eleven_flash_v2_5"
                    ),
                    on_notice=lambda text: self.events.put(("notice", text)),
                )
                self.voice = VoiceController(
                    events=self.events,
                    agent_cancel=self.agent.cancel,
                    speech=self.speech,
                    voice_config=self.config["voice"],
                )
            except (ImportError, OSError, ValueError, SpeechError, VoiceError) as exc:
                self.events.put(("voice_error", str(exc)))
                self.voice = None

    @staticmethod
    def _load_config() -> dict[str, Any]:
        try:
            with (ROOT / "config.toml").open("rb") as config_file:
                config = tomllib.load(config_file)
        except (OSError, tomllib.TOMLDecodeError) as exc:
            raise ValueError(f"Could not load config.toml: {exc}") from exc
        for section in ("agent", "provider", "generation", "paths", "rails", "heartbeat"):
            if section not in config:
                raise ValueError(f"config.toml is missing the [{section}] section.")
        if config["provider"].get("name") not in {"gemini", "ollama"}:
            raise ValueError("provider.name must be 'gemini' or 'ollama'.")
        if not str(config["provider"].get("model", "")).strip():
            raise ValueError("provider.model must be set in config.toml.")
        generation = config["generation"]
        if int(generation.get("max_tool_rounds", 8)) < 1:
            raise ValueError("generation.max_tool_rounds must be positive.")
        return config

    def run(self) -> None:
        print(
            f"{self.config['agent']['name']} is ready. "
            "Type /help for controls; /exit quits."
        )
        self._start_stop_hotkey()
        if self.voice:
            try:
                self.voice.start()
            except Exception as exc:
                self.events.put(
                    ("voice_error", f"Push-to-talk could not start: {exc}")
                )
                try:
                    self.voice.stop()
                except Exception as cleanup_error:
                    self.events.put(
                        ("voice_error", f"Voice cleanup failed: {cleanup_error}")
                    )
                self.voice = None
        self.heartbeat.start()
        input_thread = threading.Thread(
            target=self._read_input, name="trillion-console-input", daemon=True
        )
        input_thread.start()
        self._deliver_notices()
        running = True
        try:
            while running:
                self._deliver_notices()
                try:
                    event, payload = self.events.get(timeout=0.25)
                except queue.Empty:
                    continue
                if event == "input":
                    self._last_activity = time.monotonic()
                    running = self._handle_input(payload)
                elif event == "transcript":
                    self._last_activity = time.monotonic()
                    print(f"\nYou (voice): {payload}")
                    self._start_turn(payload, source="voice")
                elif event == "turn_started":
                    source = payload
                    print(f"\n{self.agent.name}: ", end="", flush=True)
                    if source == "voice":
                        print("[thinking...]", end=" ", flush=True)
                elif event == "chunk":
                    _source, chunk = payload
                    print(chunk, end="", flush=True)
                elif event == "turn_done":
                    print()
                elif event == "approval_requested":
                    self._pending_approval_requests[payload.request_id] = payload
                    self._show_approval(payload)
                elif event == "notice":
                    print(f"\n[Notice] {payload}")
                elif event == "status":
                    print(f"\n[{payload}]")
                elif event == "voice_error":
                    print(f"\n[Voice unavailable] {payload}")
                elif event == "fatal":
                    print(f"\n[Error] {payload}", file=sys.stderr)
                elif event == "exit":
                    running = False
        except KeyboardInterrupt:
            print("\nStopping Trillion...")
        finally:
            if self._stop_listener is not None:
                try:
                    self._stop_listener.stop()
                except Exception as exc:
                    print(f"Stop hotkey shutdown had an error: {exc}", file=sys.stderr)
            if self.voice:
                try:
                    self.voice.stop()
                except Exception as exc:
                    print(f"Voice shutdown had an error: {exc}", file=sys.stderr)
            try:
                self.heartbeat.stop()
            finally:
                self.agent.cancel()
        print("Goodbye.")

    def _start_stop_hotkey(self) -> None:
        try:
            from pynput import keyboard
        except ImportError:
            self.events.put(
                ("status", "Global Pause hotkey is unavailable; use /stop.")
            )
            return

        def on_press(key: Any) -> None:
            if key == keyboard.Key.pause:
                self.agent.cancel()
                self.automation.stop()
                self.events.put(("status", "Stopped the active turn and desktop task."))

        self._stop_listener = keyboard.Listener(on_press=on_press)
        self._stop_listener.start()

    def _read_input(self) -> None:
        while True:
            try:
                text = input("\nYou> ")
            except (EOFError, KeyboardInterrupt):
                self.events.put(("exit", None))
                return
            self.events.put(("input", text))
            if text.strip().lower() in {"/exit", "/quit"}:
                return

    def _handle_input(self, text: str) -> bool:
        line = text.strip()
        if not line:
            return True
        lowered = line.lower()
        if lowered in {"/exit", "/quit"}:
            return False
        if lowered == "/help":
            print(
                "\nCommands: /help, /pause, /resume, /dismiss ID, "
                "/approve ID, /deny ID, /stop, /exit"
            )
            if self.voice:
                print(
                    f"Voice: hold {self.config['voice'].get('push_to_talk_key', 'RIGHT_CTRL')} "
                    "to speak; release to send; press Esc to interrupt."
                )
            return True
        if lowered == "/stop":
            self.agent.cancel()
            self.automation.stop()
            print("Stopped the active turn and desktop task.")
            return True
        if lowered == "/pause":
            try:
                self.heartbeat.pause()
                print("Proactive heartbeat activity paused.")
            except OSError as exc:
                print(f"Could not pause heartbeat: {exc}")
            return True
        if lowered == "/resume":
            try:
                self.heartbeat.resume()
                print("Proactive heartbeat activity resumed.")
            except OSError as exc:
                print(f"Could not resume heartbeat: {exc}")
            return True
        parts = line.split(maxsplit=1)
        if len(parts) == 2 and parts[0].lower() in {"/approve", "/deny"}:
            approved = parts[0].lower() == "/approve"
            if self.approvals.respond(parts[1], approved):
                print("Approval recorded.")
            else:
                print("That approval request is no longer pending.")
            return True
        if len(parts) == 2 and parts[0].lower() == "/dismiss":
            print(
                "Notice dismissed."
                if self.heartbeat.dismiss(parts[1])
                else "That notice was not found."
            )
            return True
        self._start_turn(line, source="text")
        return True

    def _start_turn(self, text: str, *, source: str) -> None:
        threading.Thread(
            target=self._run_turn,
            args=(text, source),
            name=f"trillion-{source}-turn",
            daemon=True,
        ).start()

    def _run_turn(self, text: str, source: str) -> None:
        with self._run_lock:
            self.automation.reset_stop()
            self.events.put(("turn_started", source))
            speaker = SentenceSpeaker(self.speech) if source == "voice" and self.speech else None
            try:
                for chunk in self.agent.turn(text):
                    self.events.put(("chunk", (source, chunk)))
                    if speaker:
                        try:
                            speaker.feed(chunk)
                        except SpeechError as exc:
                            self.events.put(("voice_error", str(exc)))
                            speaker = None
                if speaker:
                    try:
                        speaker.finish()
                    except SpeechError as exc:
                        self.events.put(("voice_error", str(exc)))
            except TurnCancelled:
                self.events.put(("notice", "Turn interrupted. Unfinished history was discarded."))
            except (ProviderError, SpeechError) as exc:
                self.events.put(("notice", f"Turn failed: {exc}"))
            except Exception as exc:
                self.events.put(("fatal", f"Turn failed: {exc}"))
            finally:
                self.events.put(("turn_done", source == "voice"))

    def _show_approval(self, request: ApprovalRequest) -> None:
        if self.heartbeat.in_quiet_hours():
            return
        if time.monotonic() - self._last_activity > self.heartbeat.presence_timeout:
            return
        if request.request_id in self._approval_prompt_shown:
            return
        self._approval_prompt_shown.add(request.request_id)
        if request.expires_at <= time.monotonic():
            print(
                f"\n[Approval expired] {request.tool_name} was denied by the safe timeout."
            )
            return
        if not any(
            pending.request_id == request.request_id
            for pending in self.approvals.pending()
        ):
            return
        print(
            f"\n[Approval needed] {request.tool_name} requested with arguments "
            f"{json.dumps(request.arguments, ensure_ascii=False)}. "
            f"Use /approve {request.request_id} or /deny {request.request_id}; "
            "timeout defaults to deny."
        )

    def _deliver_notices(self) -> None:
        if self.heartbeat.in_quiet_hours():
            return
        if time.monotonic() - self._last_activity > self.heartbeat.presence_timeout:
            return
        for request in self._pending_approval_requests.values():
            self._show_approval(request)
        for notice in self.heartbeat.pending_notices():
            print(f"\n[Notice {notice['id']}] {notice['text']}")
            print(f"Dismiss with /dismiss {notice['id']}.")
            self.heartbeat.mark_delivered(notice["id"])


def run(*, enable_voice: bool = False) -> None:
    try:
        runtime = Runtime(enable_voice=enable_voice)
    except (ValueError, HeartbeatError, OSError, KeyError, TypeError) as exc:
        print(f"Trillion could not start: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
    runtime.run()
