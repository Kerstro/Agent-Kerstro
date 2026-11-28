"""Office/document, media, and notification adapters with optional free packages."""

from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path
from typing import Any, Callable


class DocumentToolError(Exception):
    """A readable document/media operation failure."""


class DocumentTools:
    def __init__(self, *, downloads: Path, process_runner: Callable[..., Any] = subprocess.run) -> None:
        self.downloads = downloads
        self.process_runner = process_runner
        self._recording: Any | None = None
        self._recording_stop: Any | None = None
        self._recording_thread: Any | None = None

    @property
    def definitions(self) -> list[tuple[str, str, dict[str, Any], Callable[[dict[str, Any]], str]]]:
        items = [
            ("document_read", "Read text from PDF, Word, Excel, PowerPoint, or plain-text documents.", {"path": {"type": "string"}}, ["path"], self.document_read),
            ("document_write", "Create or update a Word, Excel, PowerPoint, or text document.", {"path": {"type": "string"}, "content": {"type": "string"}}, ["path", "content"], self.document_write),
            ("document_convert", "Convert supported PDF and Office documents to text.", {"source": {"type": "string"}, "destination": {"type": "string"}}, ["source", "destination"], self.document_convert),
            ("office_com", "Open an Office file through Windows COM automation when Office is installed.", {"application": {"type": "string", "enum": ["word", "excel", "powerpoint", "outlook"]}, "path": {"type": "string"}, "operation": {"type": "string", "enum": ["open", "read", "save"]}}, ["application", "operation"], self.office_com),
            ("media_volume", "Get or set the Windows master volume.", {"value": {"type": "number"}}, [], self.media_volume),
            ("media_brightness", "Get or set display brightness where supported.", {"value": {"type": "integer"}}, [], self.media_brightness),
            ("notify_user", "Show a local Windows notification.", {"title": {"type": "string"}, "message": {"type": "string"}}, ["message"], self.notify_user),
            ("screen_record", "Start or stop optional screen recording to a local video file.", {"operation": {"type": "string", "enum": ["start", "stop"]}, "path": {"type": "string"}, "fps": {"type": "integer"}}, ["operation"], self.screen_record),
        ]
        return [
            (name, description, {"type": "object", "properties": props, "required": required, "additionalProperties": False}, handler)
            for name, description, props, required, handler in items
        ]

    def document_read(self, args: dict[str, Any]) -> str:
        path = Path(args["path"]).expanduser().resolve(strict=True)
        suffix = path.suffix.casefold()
        if suffix == ".pdf":
            from pypdf import PdfReader
            return "\n".join(page.extract_text() or "" for page in PdfReader(str(path)).pages)
        if suffix == ".docx":
            from docx import Document
            document = Document(str(path))
            return "\n".join(paragraph.text for paragraph in document.paragraphs)
        if suffix == ".xlsx":
            from openpyxl import load_workbook
            workbook = load_workbook(path, read_only=True, data_only=True)
            return json.dumps(
                {sheet.title: list(sheet.values) for sheet in workbook.worksheets},
                ensure_ascii=False,
                default=str,
            )
        if suffix == ".pptx":
            from pptx import Presentation
            presentation = Presentation(str(path))
            return "\n".join(
                " | ".join(
                    getattr(shape, "text", "")
                    for shape in slide.shapes
                    if shape.has_text_frame
                )
                for slide in presentation.slides
            )
        if suffix in {".txt", ".md", ".csv", ".json", ".xml", ".html", ".log"}:
            return path.read_text(encoding="utf-8-sig")
        raise DocumentToolError(f"Unsupported document format: {suffix or '(no extension)'}")

    def document_write(self, args: dict[str, Any]) -> str:
        path = Path(args["path"]).expanduser().resolve()
        content = str(args["content"])
        path.parent.mkdir(parents=True, exist_ok=True)
        suffix = path.suffix.casefold()
        if suffix in {".txt", ".md", ".csv", ".json", ".xml", ".html", ".log"}:
            path.write_text(content, encoding="utf-8")
        elif suffix == ".docx":
            from docx import Document
            document = Document()
            for paragraph in content.splitlines():
                document.add_paragraph(paragraph)
            document.save(str(path))
        elif suffix == ".xlsx":
            from openpyxl import Workbook
            import csv
            workbook = Workbook()
            sheet = workbook.active
            if sheet is None:
                raise DocumentToolError("Could not create an active spreadsheet sheet.")
            for row in csv.reader(content.splitlines()):
                sheet.append(row)
            workbook.save(str(path))
        elif suffix == ".pptx":
            from pptx import Presentation
            presentation = Presentation()
            for line in content.splitlines():
                slide = presentation.slides.add_slide(presentation.slide_layouts[1])
                title = slide.shapes.title
                if title is None or not title.has_text_frame:
                    raise DocumentToolError(
                        "The PowerPoint title-and-content layout has no title placeholder."
                    )
                title_text_frame = getattr(title, "text_frame", None)
                if title_text_frame is None:
                    raise DocumentToolError(
                        "The PowerPoint title placeholder cannot contain text."
                    )
                title_text_frame.text = line[:255]
                try:
                    body = slide.placeholders[1]
                except KeyError as exc:
                    raise DocumentToolError(
                        "The PowerPoint title-and-content layout has no body placeholder."
                    ) from exc
                if not body.has_text_frame:
                    raise DocumentToolError(
                        "The PowerPoint body placeholder cannot contain text."
                    )
                body_text_frame = getattr(body, "text_frame", None)
                if body_text_frame is None:
                    raise DocumentToolError(
                        "The PowerPoint body placeholder cannot contain text."
                    )
                body_text_frame.text = line
            presentation.save(str(path))
        else:
            raise DocumentToolError(f"Unsupported write format: {suffix or '(no extension)'}")
        if not path.is_file() or path.stat().st_size == 0 and content:
            raise DocumentToolError("Document write did not pass file verification.")
        return f"Wrote and verified {path} ({path.stat().st_size} bytes)."

    def document_convert(self, args: dict[str, Any]) -> str:
        source = Path(args["source"]).expanduser().resolve(strict=True)
        destination = Path(args["destination"]).expanduser().resolve()
        text = self.document_read({"path": str(source)})
        if destination.suffix.casefold() not in {".txt", ".md"}:
            raise DocumentToolError("Conversion output must be .txt or .md.")
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(text, encoding="utf-8")
        return f"Converted {source.name} to {destination}; verified {len(text)} characters."

    def office_com(self, args: dict[str, Any]) -> str:
        if os.name != "nt":
            raise DocumentToolError("Office COM automation is Windows-only.")
        try:
            import win32com.client
        except ImportError as exc:
            raise DocumentToolError("Office COM automation needs pywin32.") from exc
        application = str(args["application"]).casefold()
        operation = str(args["operation"]).casefold()
        prog_ids = {"word": "Word.Application", "excel": "Excel.Application", "powerpoint": "PowerPoint.Application", "outlook": "Outlook.Application"}
        app = win32com.client.Dispatch(prog_ids[application])
        app.Visible = True
        path = str(Path(args.get("path", "")).expanduser().resolve()) if args.get("path") else ""
        if operation == "open":
            if not path:
                raise DocumentToolError("Opening an Office document needs a path.")
            if application == "word":
                app.Documents.Open(path)
            elif application == "excel":
                app.Workbooks.Open(path)
            elif application == "powerpoint":
                app.Presentations.Open(path)
            return f"Opened {path} in {application}."
        if operation == "read":
            if application == "word":
                document = app.Documents.Open(path, ReadOnly=True)
                text = document.Content.Text
                document.Close(False)
                return text
            if application == "excel":
                workbook = app.Workbooks.Open(path, ReadOnly=True)
                sheet = workbook.ActiveSheet
                used = sheet.UsedRange.Value
                workbook.Close(False)
                return json.dumps(used, ensure_ascii=False, default=str)
            if application == "powerpoint":
                presentation = app.Presentations.Open(path, WithWindow=False)
                text = "\n".join(shape.TextFrame.TextRange.Text for slide in presentation.Slides for shape in slide.Shapes if shape.HasTextFrame)
                presentation.Close()
                return text
            raise DocumentToolError("Outlook COM reading is not implemented; use Gmail tools or UI Automation.")
        if operation == "save":
            app.ActiveDocument.Save()
            return "Saved the active Office document."
        raise DocumentToolError("Unknown Office COM operation.")

    def media_volume(self, args: dict[str, Any]) -> str:
        try:
            from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
            from comtypes import CLSCTX_ALL
            from ctypes import POINTER, cast
        except ImportError as exc:
            raise DocumentToolError("Windows volume control needs pycaw and comtypes.") from exc
        device: Any = AudioUtilities.GetSpeakers()
        endpoint = cast(
            device.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None),
            POINTER(IAudioEndpointVolume),
        )
        volume_endpoint: Any = endpoint
        if "value" not in args:
            return f"Master volume: {round(volume_endpoint.GetMasterVolumeLevelScalar() * 100)}%."
        value = float(args["value"])
        if not 0 <= value <= 100:
            raise DocumentToolError("Volume must be from 0 to 100.")
        volume_endpoint.SetMasterVolumeLevelScalar(value / 100, None)
        return f"Set master volume to {value:g}%."

    def media_brightness(self, args: dict[str, Any]) -> str:
        try:
            import screen_brightness_control as brightness
        except ImportError as exc:
            raise DocumentToolError("Brightness control needs screen-brightness-control.") from exc
        if "value" not in args:
            return f"Display brightness: {brightness.get_brightness()}."
        value = int(args["value"])
        if not 0 <= value <= 100:
            raise DocumentToolError("Brightness must be from 0 to 100.")
        brightness.set_brightness(value)
        return f"Set display brightness to {value}%."

    @staticmethod
    def notify_user(args: dict[str, Any]) -> str:
        try:
            from winotify import Notification
        except ImportError as exc:
            raise DocumentToolError("Windows notifications need winotify.") from exc
        toast = Notification(app_id="Kerstro Automatos 2.0", title=str(args.get("title", "Kerstro")), msg=str(args["message"]))
        toast.show()
        return "Displayed a Windows notification."

    def screen_record(self, args: dict[str, Any]) -> str:
        operation = str(args["operation"])
        if operation == "stop":
            recording = self._recording
            stop_event = self._recording_stop
            recording_thread = self._recording_thread
            if recording is None:
                return "No screen recording is active."
            if stop_event is None or recording_thread is None:
                raise DocumentToolError(
                    "The screen recorder is active but its shutdown state is incomplete."
                )
            stop_event.set()
            recording_thread.join(timeout=5)
            if recording_thread.is_alive():
                raise DocumentToolError("Screen recorder did not stop within five seconds.")
            recording.release()
            path = self._recording_path
            self._recording = None
            self._recording_stop = None
            self._recording_thread = None
            return f"Stopped recording; saved {path}."
        if self._recording is not None:
            raise DocumentToolError("A screen recording is already active.")
        try:
            import cv2
            import mss
            import numpy as np
        except ImportError as exc:
            raise DocumentToolError("Screen recording needs opencv-python, mss, and numpy.") from exc
        self.downloads.mkdir(parents=True, exist_ok=True)
        path = Path(args.get("path") or self.downloads / f"recording-{time.time_ns()}.mp4").expanduser().resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        with mss.mss() as capture:
            monitor = capture.monitors[1]
            width, height = monitor["width"], monitor["height"]
        fps = int(args.get("fps", 10))
        if not 1 <= fps <= 60:
            raise DocumentToolError("Recording frame rate must be from 1 to 60.")
        cv2_module: Any = cv2
        writer = cv2_module.VideoWriter(
            str(path), cv2_module.VideoWriter_fourcc(*"mp4v"), fps, (width, height)
        )
        if not writer.isOpened():
            raise DocumentToolError("Could not initialize screen recording output.")
        self._recording = writer
        self._recording_path = path
        import threading
        stop_event = threading.Event()
        self._recording_stop = stop_event
        self._recording_thread = threading.Thread(
            target=self._record_screen_frames,
            args=(writer, stop_event, fps),
            name="kerstro-screen-recording",
            daemon=True,
        )
        self._recording_thread.start()
        return f"Started screen recording to {path}; call screen_record(operation='stop') to finish."

    @staticmethod
    def _record_screen_frames(writer: Any, stop_event: Any, fps: int) -> None:
        import cv2
        import mss
        import numpy as np
        with mss.mss() as capture:
            monitor = capture.monitors[1]
            interval = 1 / max(1, fps)
            while not stop_event.is_set():
                frame = np.asarray(capture.grab(monitor))
                writer.write(cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR))
                stop_event.wait(interval)
