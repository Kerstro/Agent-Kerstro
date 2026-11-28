import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image

from kerstro.eyes.screen_tools import ScreenTools


class ScreenToolsTests(unittest.TestCase):
    def test_ocr_bounding_boxes_are_cached_for_identical_screenshots(self):
        image = Image.new("RGB", (16, 16), "white")
        image_bytes = tempfile.SpooledTemporaryFile()
        image.save(image_bytes, format="PNG")
        image_bytes.seek(0)
        engine = Mock(
            return_value=(
                [
                    (
                        [[1, 2], [8, 2], [8, 6], [1, 6]],
                        "Settings",
                        0.99,
                    )
                ],
                None,
            )
        )
        screen = ScreenTools(
            downloads=Path(tempfile.gettempdir()),
            automation=Mock(),
        )

        with patch("rapidocr_onnxruntime.RapidOCR", return_value=engine):
            first = screen._ocr_labels(image_bytes.read())
            image_bytes.seek(0)
            second = screen._ocr_labels(image_bytes.read())

        self.assertEqual(first, [(1, 2, 8, 6, "Settings")])
        self.assertEqual(second, first)
        engine.assert_called_once()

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
