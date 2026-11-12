import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image

from screen_tools import ScreenTools


class ScreenToolsTests(unittest.TestCase):
    def test_ocr_engine_is_reused_between_calls(self):
        image = Image.new("RGB", (16, 16), "white")
        engine = Mock(return_value=([(None, "Settings", None)], None))
        screen = ScreenTools(
            downloads=Path(tempfile.gettempdir()),
            automation=Mock(),
            screenshot_backend=Mock(return_value=image),
        )

        with patch("rapidocr_onnxruntime.RapidOCR", return_value=engine) as factory:
            first = screen.screen_ocr({"mode": "window"})
            second = screen.screen_ocr({"mode": "window"})

        factory.assert_called_once_with()
        self.assertEqual(engine.call_count, 2)
        self.assertEqual(first, second)
        self.assertIn("Settings", first)
