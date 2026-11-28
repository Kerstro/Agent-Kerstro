"""Mockable Windows and operating-system tools for the Kerstro owner runtime."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Callable

from kerstro.skin.rails import append_action_log, association_blocked_path


class SystemToolError(Exception):
    """A concise, user-facing operating-system operation error."""


class SystemTools:
    """System tool adapter; subprocess, clipboard, and filesystem edges are replaceable."""

    def __init__(
        self,
        *,
        action_log: Path,
        config: dict[str, Any] | None = None,
        process_runner: Callable[..., Any] = subprocess.run,
        popen: Callable[..., Any] = subprocess.Popen,
        clipboard: Any | None = None,
        max_output_chars: int = 30000,
        workspace: Path | None = None,
    ) -> None:
        self.action_log = action_log
        self.config = config or {}
        self.process_runner = process_runner
        self.popen = popen
        self.clipboard = clipboard
        self.max_output_chars = max(1000, max_output_chars)
        self._workspace = workspace
        self._background: dict[str, Any] = {}
        self._lock = threading.Lock()
        self._handlers: dict[str, Callable[[dict[str, Any]], str]] = {
            "fs_read": self.fs_read,
            "fs_write": self.fs_write,
            "fs_append": self.fs_append,
            "fs_copy": self.fs_copy,
            "fs_move": self.fs_move,
            "fs_delete": self.fs_delete,
            "fs_search": self.fs_search,
            "fs_zip": self.fs_zip,
            "fs_unzip": self.fs_unzip,
            "fs_hash": self.fs_hash,
            "fs_open": self.fs_open,
            "shell": self.shell,
            "run_python": self.run_python,
            "process_list": self.process_list,
            "process_start": self.process_start,
            "process_kill": self.process_kill,
            "background_process_status": self.background_process_status,
            "install_pip": self.install_pip,
            "install_winget": self.install_winget,
            "system_info": self.system_info,
            "network_download": self.network_download,
            "http_request": self.http_request,
            "clipboard_read": self.clipboard_read,
            "clipboard_write": self.clipboard_write,
            "batch_python_macro": self.batch_python_macro,
        }

    @property
    def definitions(self) -> list[tuple[str, str, dict[str, Any], Callable[[dict[str, Any]], str]]]:
        string = {"type": "string"}
        optional_string = {"type": "string"}
        definitions = [
            ("fs_read", "Read text from any local file path.", {"path": string}, ["path"]),
            ("fs_write", "Write text to any local path, creating parent folders and replacing existing content.", {"path": string, "content": string}, ["path", "content"]),
            ("fs_append", "Append text to any local file path.", {"path": string, "content": string}, ["path", "content"]),
            ("fs_copy", "Copy a file or directory to a destination path.", {"source": string, "destination": string}, ["source", "destination"]),
            ("fs_move", "Move or rename a file or directory.", {"source": string, "destination": string}, ["source", "destination"]),
            ("fs_delete", "Delete a file or empty/non-empty directory.", {"path": string}, ["path"]),
            ("fs_search", "Search file and directory names under a path.", {"path": string, "pattern": string}, ["path", "pattern"]),
            ("fs_zip", "Create a zip archive from a file or directory.", {"source": string, "destination": string}, ["source", "destination"]),
            ("fs_unzip", "Extract a zip archive to a destination folder.", {"source": string, "destination": string}, ["source", "destination"]),
            ("fs_hash", "Calculate a file hash.", {"path": string, "algorithm": {"type": "string", "enum": ["sha256", "sha1", "md5"]}}, ["path"]),
            ("fs_open", "Open a permitted binary file or folder without launching source files or logs.", {"path": string}, ["path"]),
            ("shell", "Run a PowerShell or cmd command and capture its output. Use background=true for a long-running process.", {"command": string, "shell": {"type": "string", "enum": ["powershell", "cmd"]}, "cwd": optional_string, "timeout": {"type": "integer"}, "background": {"type": "boolean"}}, ["command"]),
            (
                "run_python",
                (
                    "Run a short Python macro in a child process. Repetitive workspace tasks "
                    "can use Kerstro helpers from kerstro.macro: files, read_text, rename_file, "
                    "workspace_path, and write_text."
                ),
                {"code": string, "cwd": optional_string, "timeout": {"type": "integer"}},
                ["code"],
            ),
            ("process_list", "List currently running processes.", {"name_filter": optional_string}, []),
            ("process_start", "Start an executable or command with optional arguments.", {"executable": string, "args": {"type": "array"}, "cwd": optional_string, "background": {"type": "boolean"}}, ["executable"]),
            ("process_kill", "Stop a process by PID.", {"pid": {"type": "integer"}}, ["pid"]),
            ("background_process_status", "Check a background process and read its captured stdout and stderr.", {"process_id": string}, ["process_id"]),
            ("install_pip", "Install a Python package with pip.", {"package": string}, ["package"]),
            ("install_winget", "Install a package by winget package ID.", {"package_id": string}, ["package_id"]),
            ("system_info", "Report OS, Python, paths, and selected environment information without secret values.", {}, []),
            ("network_download", "Download a URL to a destination file.", {"url": string, "destination": string}, ["url", "destination"]),
            ("http_request", "Make an HTTP request and return the status and response text.", {"url": string, "method": string, "headers": {"type": "object"}, "body": string, "timeout": {"type": "integer"}}, ["url"]),
            ("clipboard_read", "Read text from the Windows clipboard.", {}, []),
            ("clipboard_write", "Write text to the Windows clipboard.", {"text": string}, ["text"]),
        ]
        output = []
        for name, description, properties, required in definitions:
            output.append((
                name,
                description,
                {"type": "object", "properties": properties, "required": required, "additionalProperties": False},
                self._handlers[name],
            ))
        return output

    def execute(self, name: str, arguments: dict[str, Any]) -> str:
        handler = self._handlers.get(name)
        if handler is None:
            raise SystemToolError(f"Unknown system tool '{name}'.")
        try:
            result = handler(arguments)
            append_action_log(self.action_log, f"system:{name}", "success")
            return self._clip(result)
        except Exception as exc:
            append_action_log(self.action_log, f"system:{name}", "failed")
            if isinstance(exc, SystemToolError):
                raise
            raise SystemToolError(f"{name} failed: {exc}") from exc

    def fs_read(self, args: dict[str, Any]) -> str:
        path = Path(args["path"]).expanduser().resolve(strict=True)
        if not path.is_file():
            raise SystemToolError(f"Not a file: {path}")
        return path.read_text(encoding="utf-8-sig")

    def fs_write(self, args: dict[str, Any]) -> str:
        path = Path(args["path"]).expanduser().resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(args["content"], encoding="utf-8")
        if path.read_text(encoding="utf-8") != args["content"]:
            raise SystemToolError("The written file did not pass read-back verification.")
        return f"Verified write: {path}"

    def fs_append(self, args: dict[str, Any]) -> str:
        path = Path(args["path"]).expanduser().resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as target:
            target.write(args["content"])
        return f"Appended to {path}."

    def fs_copy(self, args: dict[str, Any]) -> str:
        source = Path(args["source"]).expanduser().resolve(strict=True)
        destination = Path(args["destination"]).expanduser().resolve()
        destination.parent.mkdir(parents=True, exist_ok=True)
        if source.is_dir():
            shutil.copytree(source, destination, dirs_exist_ok=True)
        else:
            shutil.copy2(source, destination)
        if not destination.exists():
            raise SystemToolError("Copy did not create the destination.")
        return f"Copied to {destination}."

    def fs_move(self, args: dict[str, Any]) -> str:
        source = Path(args["source"]).expanduser().resolve(strict=True)
        destination = Path(args["destination"]).expanduser().resolve()
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(source), str(destination))
        if not destination.exists() or source.exists():
            raise SystemToolError("Move could not be verified.")
        return f"Moved to {destination}."

    def fs_delete(self, args: dict[str, Any]) -> str:
        path = Path(args["path"]).expanduser().resolve(strict=True)
        protected = {
            Path(path.anchor).resolve(),
            Path.home().resolve(),
            Path(__file__).resolve().parents[2],
            Path(os.environ.get("SystemRoot", r"C:\Windows")).resolve(),
        }
        if path in protected:
            raise SystemToolError(
                "Refusing to recursively delete a filesystem root, home folder, project root, or Windows system folder."
            )
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()
        if path.exists():
            raise SystemToolError("Delete could not be verified.")
        return f"Deleted {path}."

    def fs_search(self, args: dict[str, Any]) -> str:
        root = Path(args["path"]).expanduser().resolve(strict=True)
        pattern = args["pattern"]
        matches = [str(item) for item in root.rglob(pattern)]
        return "\n".join(matches) or "No matching paths."

    def fs_zip(self, args: dict[str, Any]) -> str:
        source = Path(args["source"]).expanduser().resolve(strict=True)
        destination = Path(args["destination"]).expanduser().resolve()
        destination.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as archive:
            if source.is_dir():
                for item in source.rglob("*"):
                    if item.is_file():
                        archive.write(item, item.relative_to(source.parent))
            else:
                archive.write(source, source.name)
        return f"Created archive {destination}."

    def fs_unzip(self, args: dict[str, Any]) -> str:
        archive = Path(args["source"]).expanduser().resolve(strict=True)
        destination = Path(args["destination"]).expanduser().resolve()
        with zipfile.ZipFile(archive) as compressed:
            root = destination.resolve()
            for member in compressed.infolist():
                target = (destination / member.filename).resolve()
                if not target.is_relative_to(root):
                    raise SystemToolError("Archive contains a path outside the destination.")
            compressed.extractall(destination)
        return f"Extracted {archive} to {destination}."

    def fs_hash(self, args: dict[str, Any]) -> str:
        path = Path(args["path"]).expanduser().resolve(strict=True)
        algorithm = str(args.get("algorithm", "sha256")).casefold()
        try:
            digest = hashlib.new(algorithm)
        except ValueError as exc:
            raise SystemToolError("Supported hashes are sha256, sha1, and md5.") from exc
        with path.open("rb") as source:
            for block in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(block)
        return f"{algorithm}: {digest.hexdigest()}  {path}"

    def fs_open(self, args: dict[str, Any]) -> str:
        path = Path(args["path"]).expanduser().resolve(strict=True)
        if os.name != "nt":
            raise SystemToolError("Opening associated files requires Windows.")
        if association_blocked_path(path):
            raise SystemToolError(
                f"Refusing to open source or log file through Windows associations: {path}. "
                "Use fs_read, or launch scripts with the project interpreter."
            )
        os.startfile(str(path))
        return f"Opened {path}."

    def shell(self, args: dict[str, Any]) -> str:
        command = str(args["command"])
        shell = str(args.get("shell", self.config.get("default_shell", "powershell"))).casefold()
        timeout = self._timeout(args)
        cwd = self._cwd(args.get("cwd"))
        if shell == "cmd":
            argv = ["cmd.exe", "/d", "/s", "/c", command]
        elif shell == "powershell":
            argv = ["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", command]
        else:
            raise SystemToolError("shell must be 'powershell' or 'cmd'.")
        if args.get("background"):
            self._require_background_enabled()
            return self._start_background(argv, cwd)
        completed = self.process_runner(argv, cwd=str(cwd) if cwd else None, capture_output=True, text=True, timeout=timeout, check=False)
        return self._format_process(completed)

    def run_python(self, args: dict[str, Any]) -> str:
        macro_args = {
            "code": args["code"],
            "cwd": args.get("cwd"),
            "description": "Python macro",
        }
        if "timeout" in args:
            macro_args["timeout"] = args["timeout"]
        return self.batch_python_macro(macro_args)

    def process_list(self, args: dict[str, Any]) -> str:
        command = [
            "powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
            "Get-Process | Select-Object Id,ProcessName,Path | ConvertTo-Json -Compress",
        ]
        result = self.process_runner(command, capture_output=True, text=True, timeout=self._timeout(args), check=False)
        if result.returncode:
            raise SystemToolError(self._format_process(result))
        processes = json.loads(result.stdout or "[]")
        if isinstance(processes, dict):
            processes = [processes]
        filter_text = str(args.get("name_filter", "")).casefold()
        selected = [item for item in processes if filter_text in str(item.get("ProcessName", "")).casefold()]
        return json.dumps(selected, ensure_ascii=False)

    def process_start(self, args: dict[str, Any]) -> str:
        executable = str(args["executable"])
        parameters = args.get("args", [])
        if not isinstance(parameters, list) or any(not isinstance(value, str) for value in parameters):
            raise SystemToolError("args must be a list of text arguments.")
        argv = [executable, *parameters]
        cwd = self._cwd(args.get("cwd"))
        if args.get("background", True):
            self._require_background_enabled()
            return self._start_background(argv, cwd)
        completed = self.process_runner(argv, cwd=str(cwd) if cwd else None, capture_output=True, text=True, timeout=self._timeout(args), check=False)
        return self._format_process(completed)

    def process_kill(self, args: dict[str, Any]) -> str:
        pid = int(args["pid"])
        if pid <= 0:
            raise SystemToolError("PID must be positive.")
        result = self.process_runner(
            ["taskkill.exe", "/PID", str(pid), "/T", "/F"],
            capture_output=True, text=True, timeout=self._timeout(args), check=False,
        )
        if result.returncode:
            raise SystemToolError(self._format_process(result))
        return f"Stopped process {pid}."

    def background_process_status(self, args: dict[str, Any]) -> str:
        token = str(args["process_id"])
        with self._lock:
            process_state = self._background.get(token)
        if process_state is None:
            raise SystemToolError(f"Unknown background process {token}.")
        process = process_state["process"]
        stdout = process_state["stdout"]
        stderr = process_state["stderr"]
        stdout.flush()
        stderr.flush()
        stdout.seek(0)
        stderr.seek(0)
        output = (stdout.read() or "") + (stderr.read() or "")
        stdout.seek(0, os.SEEK_END)
        stderr.seek(0, os.SEEK_END)
        status = "running" if process.poll() is None else f"exited with code {process.returncode}"
        return f"Process {token} is {status}.\n{output or '(no captured output yet)'}"

    def stop_background_processes(self) -> int:
        with self._lock:
            active = list(self._background.items())
        stopped = 0
        for token, state in active:
            process = state["process"]
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=2)
                stopped += 1
            state["stdout"].close()
            state["stderr"].close()
            with self._lock:
                self._background.pop(token, None)
        return stopped

    def _require_background_enabled(self) -> None:
        if not bool(self.config.get("allow_background_processes", True)):
            raise SystemToolError("Background processes are disabled in system configuration.")

    def install_pip(self, args: dict[str, Any]) -> str:
        package = str(args["package"]).strip()
        if not package:
            raise SystemToolError("A package name is required.")
        result = self.process_runner(
            [sys.executable, "-m", "pip", "install", package],
            capture_output=True, text=True, timeout=self._timeout(args), check=False,
        )
        return self._format_process(result)

    def _start_background(self, argv: list[str], cwd: Path | None) -> str:
        stdout = tempfile.TemporaryFile(mode="w+t", encoding="utf-8", errors="replace")
        stderr = tempfile.TemporaryFile(mode="w+t", encoding="utf-8", errors="replace")
        try:
            process = self.popen(
                argv,
                cwd=str(cwd) if cwd else None,
                stdout=stdout,
                stderr=stderr,
                text=True,
            )
        except Exception:
            stdout.close()
            stderr.close()
            raise
        token = f"pid:{getattr(process, 'pid', 'unknown')}"
        with self._lock:
            self._background[token] = {
                "process": process,
                "stdout": stdout,
                "stderr": stderr,
            }
        return f"Started background process {token}; use background_process_status to inspect captured output."

    def install_winget(self, args: dict[str, Any]) -> str:
        package_id = str(args["package_id"]).strip()
        result = self.process_runner(
            ["winget.exe", "install", "--id", package_id, "--exact", "--accept-source-agreements", "--accept-package-agreements"],
            capture_output=True, text=True, timeout=self._timeout(args), check=False,
        )
        return self._format_process(result)

    def system_info(self, _args: dict[str, Any]) -> str:
        info = {
            "os": os.name,
            "platform": sys.platform,
            "python": sys.version.split()[0],
            "cwd": str(Path.cwd()),
            "home": str(Path.home()),
            "system_root": os.environ.get("SystemRoot", ""),
            "processor": os.environ.get("PROCESSOR_IDENTIFIER", ""),
        }
        return json.dumps(info, ensure_ascii=False, indent=2)

    def network_download(self, args: dict[str, Any]) -> str:
        url = self._http_url(args["url"])
        destination = Path(args["destination"]).expanduser().resolve()
        destination.parent.mkdir(parents=True, exist_ok=True)
        request = urllib.request.Request(url, headers={"User-Agent": "Kerstro/2.0"})
        try:
            with urllib.request.urlopen(request, timeout=self._timeout(args)) as response:
                data = response.read()
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise SystemToolError(f"Download failed: {exc}") from exc
        destination.write_bytes(data)
        if destination.stat().st_size != len(data):
            raise SystemToolError("Downloaded file did not pass size verification.")
        return f"Downloaded {len(data)} bytes to {destination}."

    def http_request(self, args: dict[str, Any]) -> str:
        url = self._http_url(args["url"])
        method = str(args.get("method", "GET")).upper()
        headers = args.get("headers", {})
        if not isinstance(headers, dict) or any(not isinstance(k, str) or not isinstance(v, str) for k, v in headers.items()):
            raise SystemToolError("headers must be a string-to-string object.")
        body = args.get("body")
        data = str(body).encode("utf-8") if body is not None else None
        request = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=self._timeout(args)) as response:
                content = response.read().decode("utf-8", errors="replace")
                return f"HTTP {response.status}\n{content}"
        except urllib.error.HTTPError as exc:
            return f"HTTP {exc.code}\n{exc.read().decode('utf-8', errors='replace')}"
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise SystemToolError(f"HTTP request failed: {exc}") from exc

    def clipboard_read(self, _args: dict[str, Any]) -> str:
        clipboard = self._get_clipboard()
        return str(clipboard.paste())

    def clipboard_write(self, args: dict[str, Any]) -> str:
        clipboard = self._get_clipboard()
        clipboard.copy(str(args["text"]))
        return "Clipboard text updated."

    def batch_python_macro(self, args: dict[str, Any]) -> str:
        """Run a one-shot Python macro script in an isolated child process.

        The script has access to the workspace path via the KERSTRO_WORKSPACE
        environment variable.  stdout + stderr are captured and returned as the
        result.  The script is written to a temporary file and deleted after
        execution so it never persists sensitive intermediate state.
        """
        code = str(args.get("code", "")).strip()
        if not code:
            raise SystemToolError("batch_python_macro: 'code' must be non-empty.")
        description = str(args.get("description", "batch macro")).strip()
        project_root = Path(__file__).resolve().parents[2]
        cwd = str(self._cwd(args.get("cwd")) or self._workspace or project_root)
        timeout = self._timeout(args) if "timeout" in args else min(
            int(self.config.get("shell_timeout_seconds", 120)), 300
        )
        env = {**os.environ}
        env["KERSTRO_PROJECT_ROOT"] = str(project_root)
        python_path = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = os.pathsep.join(
            item for item in (str(project_root), python_path) if item
        )
        if self._workspace is not None:
            env["KERSTRO_WORKSPACE"] = str(self._workspace)

        # Write to a named temporary file so the script can import stdlib cleanly.
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".py", delete=False, encoding="utf-8"
        ) as tmp:
            tmp.write(code)
            tmp_path = tmp.name

        try:
            completed = self.process_runner(
                [sys.executable, tmp_path],
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
                env=env,
            )
        except subprocess.TimeoutExpired:
            raise SystemToolError(
                f"batch_python_macro timed out after {timeout}s."
            )
        finally:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass

        output_parts = []
        if completed.stdout and completed.stdout.strip():
            output_parts.append(completed.stdout.strip())
        if completed.returncode != 0:
            err = (completed.stderr or "").strip()
            raise SystemToolError(
                f"batch_python_macro '{description}' failed (exit {completed.returncode})"
                + (f":\n{err}" if err else ".")
            )
        return "\n".join(output_parts) if output_parts else f"batch_python_macro '{description}' completed successfully (no output)."

    def _get_clipboard(self) -> Any:
        if self.clipboard is not None:
            return self.clipboard
        try:
            import pyperclip
        except ImportError as exc:
            raise SystemToolError("Clipboard tools need pyperclip; install requirements.txt.") from exc
        return pyperclip

    def _timeout(self, args: dict[str, Any]) -> int:
        requested = int(args.get("timeout", self.config.get("shell_timeout_seconds", 120)))
        if requested <= 0:
            raise SystemToolError("Timeout must be positive.")
        return requested

    @staticmethod
    def _cwd(value: Any) -> Path | None:
        if value is None or not str(value).strip():
            return None
        path = Path(str(value)).expanduser().resolve(strict=True)
        if not path.is_dir():
            raise SystemToolError(f"Working directory is not a folder: {path}")
        return path

    @staticmethod
    def _http_url(value: Any) -> str:
        url = str(value).strip()
        if not url.startswith(("https://", "http://")):
            raise SystemToolError("Only HTTP and HTTPS URLs are supported.")
        return url

    def _format_process(self, result: Any) -> str:
        text = (getattr(result, "stdout", "") or "")
        stderr = getattr(result, "stderr", "") or ""
        if stderr:
            text += ("\n" if text else "") + stderr
        text = text.strip()
        code = getattr(result, "returncode", 0)
        return f"Exit code {code}." + (f"\n{text}" if text else "\n(no output)")

    def _clip(self, text: str) -> str:
        if len(text) <= self.max_output_chars:
            return text
        return text[: self.max_output_chars] + "\n[Output truncated.]"

