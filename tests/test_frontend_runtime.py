import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from kerstro.runtime import _frontend_interpreter


class FrontendInterpreterTests(unittest.TestCase):
    def test_prefers_current_interpreter_when_pyside_is_importable(self):
        with patch("kerstro.runtime.importlib.util.find_spec", return_value=object()), patch(
            "kerstro.runtime.sys.executable", "current-python"
        ):
            result = _frontend_interpreter(Path("project"))

        self.assertEqual(result, "current-python")

    def test_falls_back_to_project_venv_when_current_python_lacks_pyside(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            virtualenv_python = root / ".venv" / "Scripts" / "python.exe"
            virtualenv_python.parent.mkdir(parents=True)
            virtualenv_python.touch()
            package = root / ".venv" / "Lib" / "site-packages" / "PySide6"
            package.mkdir(parents=True)

            with patch("kerstro.runtime.importlib.util.find_spec", return_value=None), patch(
                "kerstro.runtime.sys.executable", "system-python"
            ):
                result = _frontend_interpreter(root)

        self.assertEqual(result, str(virtualenv_python))

    def test_keeps_current_interpreter_when_no_venv_qt_is_available(self):
        with tempfile.TemporaryDirectory() as directory, patch(
            "kerstro.runtime.importlib.util.find_spec", return_value=None
        ), patch("kerstro.runtime.sys.executable", "system-python"):
            result = _frontend_interpreter(Path(directory))

        self.assertEqual(result, "system-python")


if __name__ == "__main__":
    unittest.main()
