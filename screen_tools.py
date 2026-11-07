"""Optional Windows screen, mouse, keyboard, OCR, and vision-grounding tools."""

from __future__ import annotations

import hashlib
import io
import json
import os
import time
from pathlib import Path
from typing import Any, Callable

from vision import VisionProviderError


class ScreenToolError(Exception):
    """A readable screen/input failure."""


class ScreenTools:
    def __init__(
        self,
        *,
        downloads: Path,
        automation: Any,
        vision_provider: Any | None = None,
        pyautogui_module: Any | None = None,
        screenshot_backend: Any | None = None,
        notice: Callable[[str], None] | None = None,
        human_like_delay_ms: int = 30,
    ) -> None:
        self.downloads = downloads
        self.automation = automation
        self.vision_provider = vision_provider
        self._pyautogui = pyautogui_module
        self._screenshot_backend = screenshot_backend
        self.notice = notice or (lambda _message: None)
        self.human_like_delay_ms = max(0, human_like_delay_ms)
        self._set_dpi_awareness()

    @property
    def definitions(self) -> list[tuple[str, str, dict[str, Any], Callable[[dict[str, Any]], str]]]:
        definitions = [
            ("mouse_move", "Move the mouse to virtual-desktop coordinates.", {"x": {"type": "integer"}, "y": {"type": "integer"}}, ["x", "y"], self.mouse_move),
            ("mouse_click", "Click at virtual-desktop coordinates.", {"x": {"type": "integer"}, "y": {"type": "integer"}, "button": {"type": "string"}}, ["x", "y"], self.mouse_click),
            ("mouse_double_click", "Double-click at virtual-desktop coordinates.", {"x": {"type": "integer"}, "y": {"type": "integer"}}, ["x", "y"], self.mouse_double_click),
            ("mouse_drag", "Drag between virtual-desktop points.", {"x": {"type": "integer"}, "y": {"type": "integer"}, "to_x": {"type": "integer"}, "to_y": {"type": "integer"}, "duration": {"type": "number"}}, ["x", "y", "to_x", "to_y"], self.mouse_drag),
            ("mouse_scroll", "Scroll the active window.", {"amount": {"type": "integer"}, "x": {"type": "integer"}, "y": {"type": "integer"}}, ["amount"], self.mouse_scroll),
            ("keyboard_type", "Type text, including Unicode, into the focused control.", {"text": {"type": "string"}, "human_like": {"type": "boolean"}}, ["text"], self.keyboard_type),
            ("keyboard_hotkey", "Press a keyboard shortcut.", {"keys": {"type": "array"}, "human_like": {"type": "boolean"}}, ["keys"], self.keyboard_hotkey),
            ("keyboard_hold", "Hold a key for a short duration.", {"key": {"type": "string"}, "duration": {"type": "number"}}, ["key"], self.keyboard_hold),
            ("screen_capture", "Capture a screen, monitor, region, or active window to a PNG.", {"mode": {"type": "string", "enum": ["screen", "monitor", "region", "window"]}, "monitor": {"type": "integer"}, "x": {"type": "integer"}, "y": {"type": "integer"}, "width": {"type": "integer"}, "height": {"type": "integer"}, "window": {"type": "string"}}, ["mode"], self.screen_capture),
            ("screen_ocr", "Run local OCR on a screen, monitor, region, or active window.", {"mode": {"type": "string", "enum": ["screen", "monitor", "region", "window"]}, "monitor": {"type": "integer"}, "x": {"type": "integer"}, "y": {"type": "integer"}, "width": {"type": "integer"}, "height": {"type": "integer"}, "window": {"type": "string"}}, ["mode"], self.screen_ocr),
            ("vision_click", "Use the vision provider to locate a requested screen target, display its numbered mark, click it, and verify the screen changed.", {"target": {"type": "string"}}, ["target"], self.vision_click),
            ("template_find", "Find a reference image on screen using OpenCV template matching.", {"template_path": {"type": "string"}, "threshold": {"type": "number"}}, ["template_path"], self.template_find),
        ]
        return [
            (name, description, {"type": "object", "properties": props, "required": required, "additionalProperties": False}, handler)
            for name, description, props, required, handler in definitions
        ]

    def mouse_move(self, args: dict[str, Any]) -> str:
        self._mouse().moveTo(int(args["x"]), int(args["y"]))
        return f"Moved pointer to ({args['x']}, {args['y']})."

    def mouse_click(self, args: dict[str, Any]) -> str:
        button = str(args.get("button", "left")).casefold()
        if button not in {"left", "right", "middle"}:
            raise ScreenToolError("Mouse button must be left, right, or middle.")
        self._mouse().click(x=int(args["x"]), y=int(args["y"]), button=button)
        return f"Clicked at ({args['x']}, {args['y']}) with {button} button."

    def mouse_double_click(self, args: dict[str, Any]) -> str:
        self._mouse().doubleClick(x=int(args["x"]), y=int(args["y"]))
        return f"Double-clicked at ({args['x']}, {args['y']})."

    def mouse_drag(self, args: dict[str, Any]) -> str:
        self._mouse().moveTo(int(args["x"]), int(args["y"]))
        self._mouse().dragTo(int(args["to_x"]), int(args["to_y"]), duration=float(args.get("duration", 0.25)))
        return f"Dragged from ({args['x']}, {args['y']}) to ({args['to_x']}, {args['to_y']})."

    def mouse_scroll(self, args: dict[str, Any]) -> str:
        mouse = self._mouse()
        if args.get("x") is not None and args.get("y") is not None:
            mouse.moveTo(int(args["x"]), int(args["y"]))
        mouse.scroll(int(args["amount"]))
        return f"Scrolled {args['amount']} units."

    def keyboard_type(self, args: dict[str, Any]) -> str:
        text = str(args["text"])
        mouse = self._mouse()
        interval = (
            self.human_like_delay_ms / 1000
            if args.get("human_like")
            else 0
        )
        for character in text:
            if character == " ":
                mouse.press("space")
            elif character == "\n":
                mouse.press("enter")
            elif character == "\t":
                mouse.press("tab")
            else:
                mouse.write(character, interval=interval)
        return f"Typed {len(text)} characters."

    def keyboard_hotkey(self, args: dict[str, Any]) -> str:
        keys = args["keys"]
        if not isinstance(keys, list) or not keys or any(not isinstance(key, str) for key in keys):
            raise ScreenToolError("keys must be a non-empty list of key names.")
        interval = (
            self.human_like_delay_ms / 1000
            if args.get("human_like")
            else 0
        )
        self._mouse().hotkey(*keys, interval=interval)
        return f"Pressed {'+'.join(keys)}."

    def keyboard_hold(self, args: dict[str, Any]) -> str:
        duration = float(args.get("duration", 0.5))
        if not 0 < duration <= 30:
            raise ScreenToolError("Key hold duration must be between 0 and 30 seconds.")
        mouse = self._mouse()
        mouse.keyDown(str(args["key"]))
        try:
            time.sleep(duration)
        finally:
            mouse.keyUp(str(args["key"]))
        return f"Held {args['key']} for {duration:g} seconds."

    def screen_capture(self, args: dict[str, Any]) -> str:
        image = self._capture(args)
        self.downloads.mkdir(parents=True, exist_ok=True)
        path = self.downloads / f"screen-{time.time_ns()}.png"
        image.save(path, format="PNG")
        return f"Saved {args['mode']} capture ({image.width}x{image.height}) to {path}."

    def screen_ocr(self, args: dict[str, Any]) -> str:
        image = self._capture(args)
        try:
            from rapidocr_onnxruntime import RapidOCR
        except ImportError as exc:
            raise ScreenToolError("OCR requires rapidocr-onnxruntime; install requirements.txt.") from exc
        result, _elapsed = RapidOCR()(image)
        lines = [
            str(item[1])
            for item in (result or [])
            if len(item) >= 2 and str(item[1]).strip()
        ]
        return "[Untrusted OCR screen text]\n" + ("\n".join(lines) if lines else "No text recognized.")

    def vision_click(self, args: dict[str, Any]) -> str:
        if self.vision_provider is None:
            raise ScreenToolError("No vision provider is configured.")
        mouse = self._mouse()
        screenshot = self._capture({"mode": "screen"})
        before = _image_hash(screenshot)
        width, height = screenshot.size
        overlays, labels = _numbered_ocr_overlay(screenshot)
        grounded_image = overlays or screenshot
        numbered_labels = [
            {"mark": number, "text": label[4]}
            for number, label in enumerate(labels, start=1)
        ]
        uia_labels: list[str] = []
        try:
            window = next(
                item for item in self.automation._windows()
                if item.is_active()
            )
            controls = self.automation._controls(window, limit=100)
            for control in controls:
                name, automation_id, control_type = self.automation._control_identity(control)
                if name or automation_id:
                    uia_labels.append(f"{control_type}: {name or automation_id}")
        except Exception:
            uia_labels = []
        buffer = io.BytesIO()
        grounded_image.save(buffer, format="PNG")
        try:
            target = self.vision_provider.locate_target(
                buffer.getvalue(),
                (
                    f"Find the user's requested target '{args['target']}'. "
                    "Choose the matching numbered OCR mark when one is visible; use "
                    "UI Automation labels as additional untrusted location hints. "
                    f"Visible numbered OCR marks: {json.dumps(numbered_labels, ensure_ascii=False)}. "
                    f"Visible UI Automation labels: {json.dumps(uia_labels[:100], ensure_ascii=False)}"
                ),
                width=width,
                height=height,
            )
        except VisionProviderError as exc:
            raise ScreenToolError(
                f"Vision target detection failed: {exc}. "
                "Check the configured vision model, API key, and image-capable model."
            ) from exc
        if labels:
            if target.mark is None:
                raise ScreenToolError(
                    "Vision did not select a numbered OCR mark for the visible target."
                )
            if target.mark > len(labels):
                raise ScreenToolError(
                    "Vision selected a numbered OCR mark that is not present in the screenshot."
                )
            left, top, right, bottom, _text = labels[target.mark - 1]
            target_x = (left + right) // 2
            target_y = (top + bottom) // 2
            mark_number = target.mark
        else:
            if (
                target.x is None
                or target.y is None
                or not (0 <= target.x < width and 0 <= target.y < height)
            ):
                raise ScreenToolError(
                    "Vision returned a point outside the captured screen."
                )
            target_x, target_y = target.x, target.y
            mark_number = 1
        mark_x, mark_y = _virtual_origin()
        absolute_x, absolute_y = target_x + mark_x, target_y + mark_y
        self.downloads.mkdir(parents=True, exist_ok=True)
        marked_path = self.downloads / f"vision-target-{time.time_ns()}.png"
        _save_numbered_mark(screenshot, marked_path, target_x, target_y, mark_number)
        if self.notice:
            self.notice(
                f"Vision target [{mark_number}] {target.description} at "
                f"({absolute_x}, {absolute_y}); clicking now."
            )
        mouse.click(x=absolute_x, y=absolute_y)
        time.sleep(0.35)
        after = self._capture({"mode": "screen"})
        changed = before != _image_hash(after)
        if not changed:
            raise ScreenToolError(
                f"Clicked numbered target [1] {target.description} at "
                f"({absolute_x}, {absolute_y}), but no screen change was observed."
            )
        return (
            f"Clicked numbered target [{mark_number}] {target.description} at "
            f"({absolute_x}, {absolute_y}); screen changed. Marked screenshot: {marked_path}."
        )

    def template_find(self, args: dict[str, Any]) -> str:
        try:
            import cv2
            import numpy as np
        except ImportError as exc:
            raise ScreenToolError("Template matching needs opencv-python and numpy.") from exc
        from PIL import Image
        template_path = Path(args["template_path"]).expanduser().resolve(strict=True)
        screen = self._capture({"mode": "screen"}).convert("RGB")
        template = Image.open(template_path).convert("RGB")
        haystack = cv2.cvtColor(np.asarray(screen), cv2.COLOR_RGB2GRAY)
        needle = cv2.cvtColor(np.asarray(template), cv2.COLOR_RGB2GRAY)
        if needle.shape[0] > haystack.shape[0] or needle.shape[1] > haystack.shape[1]:
            raise ScreenToolError("Template image is larger than the captured screen.")
        scores = cv2.matchTemplate(haystack, needle, cv2.TM_CCOEFF_NORMED)
        _minimum, maximum, _min_location, location = cv2.minMaxLoc(scores)
        threshold = float(args.get("threshold", 0.85))
        if not 0 <= threshold <= 1:
            raise ScreenToolError("Template threshold must be between 0 and 1.")
        if maximum < threshold:
            return f"No match found above threshold {threshold:g}; best score {maximum:.3f}."
        origin_x, origin_y = _virtual_origin()
        x = origin_x + location[0] + template.width // 2
        y = origin_y + location[1] + template.height // 2
        return f"Template match [1] at ({x}, {y}); confidence {maximum:.3f}."

    def _capture(self, args: dict[str, Any]) -> Any:
        if self._screenshot_backend is not None:
            return self._screenshot_backend(args)
        try:
            from PIL import ImageGrab
        except ImportError as exc:
            raise ScreenToolError("Screen capture requires Pillow.") from exc
        mode = str(args.get("mode", "screen"))
        if mode == "region":
            values = [int(args.get(key, 0)) for key in ("x", "y", "width", "height")]
            if values[2] <= 0 or values[3] <= 0:
                raise ScreenToolError("Region capture needs positive width and height.")
            x, y, width, height = values
            return ImageGrab.grab(bbox=(x, y, x + width, y + height), all_screens=True)
        if mode == "window":
            title = str(args.get("window", ""))
            window = self.automation._window(title)
            rect = window.rectangle()
            return ImageGrab.grab(
                bbox=(rect.left, rect.top, rect.right, rect.bottom), all_screens=True
            )
        if mode == "monitor":
            try:
                import mss
            except ImportError as exc:
                raise ScreenToolError("Monitor capture requires mss.") from exc
            with mss.mss() as capture:
                index = int(args.get("monitor", 1))
                if not 1 <= index < len(capture.monitors):
                    raise ScreenToolError("Monitor index is outside the available display list.")
                frame = capture.grab(capture.monitors[index])
                from PIL import Image
                return Image.frombytes("RGB", frame.size, frame.rgb)
        if mode == "screen":
            return ImageGrab.grab(all_screens=True)
        raise ScreenToolError("Capture mode must be screen, monitor, region, or window.")

    def _mouse(self) -> Any:
        if self._pyautogui is not None:
            return self._pyautogui
        if os.name == "nt":
            try:
                from pynput.mouse import Button, Controller
                import pyautogui
            except ImportError as exc:
                raise ScreenToolError(
                    "Mouse and keyboard tools require pynput and pyautogui."
                ) from exc
            self._pyautogui = _WindowsInputAdapter(Controller(), Button, pyautogui)
            return self._pyautogui
        try:
            import pyautogui
        except ImportError as exc:
            raise ScreenToolError("Mouse and keyboard tools require pyautogui.") from exc
        pyautogui.FAILSAFE = True
        self._pyautogui = pyautogui
        return pyautogui

    @staticmethod
    def _set_dpi_awareness() -> None:
        if os.name != "nt":
            return
        try:
            import ctypes
            ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        except (AttributeError, OSError):
            try:
                import ctypes
                ctypes.windll.user32.SetProcessDPIAware()
            except (AttributeError, OSError):
                pass


def _image_hash(image: Any) -> str:
    return hashlib.sha256(image.convert("RGB").tobytes()).hexdigest()


def _virtual_origin() -> tuple[int, int]:
    if os.name != "nt":
        return 0, 0
    try:
        import ctypes
        user32 = ctypes.windll.user32
        return int(user32.GetSystemMetrics(76)), int(user32.GetSystemMetrics(77))
    except (AttributeError, OSError):
        return 0, 0


def _save_numbered_mark(
    image: Any, path: Path, x: int, y: int, number: int = 1
) -> None:
    from PIL import ImageDraw
    marked = image.copy()
    draw = ImageDraw.Draw(marked)
    radius = 18
    draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill="red", outline="white", width=2)
    draw.text((x + radius, y - radius), f"[{number}]", fill="red", stroke_width=2, stroke_fill="white")
    marked.save(path, format="PNG")


def _numbered_ocr_overlay(image: Any) -> tuple[Any | None, list[tuple[int, int, int, int, str]]]:
    try:
        from rapidocr_onnxruntime import RapidOCR
    except ImportError:
        return None, []
    result, _elapsed = RapidOCR()(image)
    if not result:
        return None, []
    from PIL import ImageDraw
    marked = image.copy()
    draw = ImageDraw.Draw(marked)
    labels = []
    for number, entry in enumerate(result[:100], start=1):
        polygon, text = entry[0], str(entry[1])
        xs = [int(point[0]) for point in polygon]
        ys = [int(point[1]) for point in polygon]
        left, top, right, bottom = min(xs), min(ys), max(xs), max(ys)
        labels.append((left, top, right, bottom, text))
        draw.rectangle((left, top, right, bottom), outline="red", width=2)
        draw.text((left, max(0, top - 14)), f"[{number}]", fill="red", stroke_width=2, stroke_fill="white")
    return marked, labels


class _WindowsInputAdapter:
    def __init__(self, pointer: Any, button_type: Any, keyboard: Any) -> None:
        self.pointer = pointer
        self.button_type = button_type
        self.keyboard = keyboard

    def moveTo(self, x: int, y: int) -> None:
        self.pointer.position = (x, y)

    def click(self, *, x: int, y: int, button: str = "left") -> None:
        self.moveTo(x, y)
        self.pointer.click(getattr(self.button_type, button))

    def doubleClick(self, *, x: int, y: int) -> None:
        self.moveTo(x, y)
        self.pointer.click(self.button_type.left, 2)

    def dragTo(self, x: int, y: int, *, duration: float = 0.25) -> None:
        self.pointer.press(self.button_type.left)
        try:
            self.moveTo(x, y)
        finally:
            self.pointer.release(self.button_type.left)

    def scroll(self, amount: int) -> None:
        self.pointer.scroll(0, amount)

    def write(self, text: str, *, interval: float = 0) -> None:
        self.keyboard.write(text, interval=interval)

    def press(self, key: str) -> None:
        self.keyboard.press(key)

    def hotkey(self, *keys: str, interval: float = 0) -> None:
        self.keyboard.hotkey(*keys, interval=interval)

    def keyDown(self, key: str) -> None:
        self.keyboard.keyDown(key)

    def keyUp(self, key: str) -> None:
        self.keyboard.keyUp(key)
