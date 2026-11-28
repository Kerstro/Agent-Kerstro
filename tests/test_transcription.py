import sys
import types
import unittest
from unittest.mock import Mock, patch

import numpy as np

from kerstro.ears.transcription import Transcriber


class TranscriptionTests(unittest.TestCase):
    def test_audio_is_transcribed_by_local_model_adapter(self):
        model = Mock()
        model.transcribe.return_value = (
            iter([types.SimpleNamespace(text=" hello "), types.SimpleNamespace(text="world")]),
            object(),
        )
        whisper = types.SimpleNamespace(WhisperModel=Mock(return_value=model))
        with patch.dict(sys.modules, {"faster_whisper": whisper}):
            transcriber = Transcriber(model_name="tiny.en")
            result = transcriber.transcribe(np.asarray([0.0, 0.1], dtype=np.float32))
        self.assertEqual(result, "hello world")
        whisper.WhisperModel.assert_called_once_with(
            "tiny.en", device="cpu", compute_type="int8"
        )
        model.transcribe.assert_called_once()


if __name__ == "__main__":
    unittest.main()
