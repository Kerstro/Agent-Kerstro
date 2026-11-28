import queue
import sys
import threading
import time
import types
import unittest
from unittest.mock import Mock, patch

import numpy as np

from kerstro.mouth.speech import SpeechOutput
from kerstro.mouth.voice import VoiceController


class FakeStream:
    def __init__(self, *, callback, **_kwargs):
        self.callback = callback
        self.stopped = False
        self.closed = False

    def start(self):
        self.callback(np.zeros((800, 1), dtype=np.float32), 800, None, None)

    def stop(self):
        self.stopped = True

    def close(self):
        self.closed = True


class FakeListener:
    def __init__(self, **kwargs):
        self.callbacks = kwargs
        self.started = False
        self.stopped = False

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True


class VoiceControllerTests(unittest.TestCase):
    def setUp(self):
        self.events = queue.Queue()
        self.fake_streams = []
        self.listener = FakeListener()
        self.key = types.SimpleNamespace(f8="F8", ctrl_r="RIGHT_CTRL", esc="ESC")
        self.keyboard = types.SimpleNamespace(
            Key=self.key,
            Listener=lambda **_kwargs: self.listener,
        )

        def input_stream(**kwargs):
            stream = FakeStream(**kwargs)
            self.fake_streams.append(stream)
            return stream

        self.sounddevice = types.SimpleNamespace(
            InputStream=input_stream,
            stop=Mock(),
        )
        self.pynput = types.ModuleType("pynput")
        self.pynput.__dict__["keyboard"] = self.keyboard
        self.speech = SpeechOutput()
        self.cancel = Mock()
        self.controller: VoiceController
        self.modules = {
            "pynput": self.pynput,
            "sounddevice": self.sounddevice,
            "numpy": np,
        }
        self.module_patch = patch.dict(sys.modules, self.modules)
        self.module_patch.start()
        self.addCleanup(self.module_patch.stop)
        self.controller = VoiceController(
            events=self.events,
            agent_cancel=self.cancel,
            speech=self.speech,
            voice_config={
                "push_to_talk_key": "RIGHT_CTRL",
                "sample_rate": 16000,
                "channels": 1,
                "stt_model": "tiny.en",
            },
        )

    def test_right_ctrl_press_release_transcribes_and_emits_text_for_shared_agent(self):
        observed_audio = []

        class FakeTranscriber:
            def __init__(self, **_kwargs):
                pass

            def transcribe(self, audio):
                observed_audio.append(audio)
                return "Please remember my favorite color is blue."

        with patch("kerstro.mouth.voice.Transcriber", FakeTranscriber):
            self.controller._on_press(self.key.ctrl_r)
            self.controller._on_release(self.key.ctrl_r)
            deadline = time.monotonic() + 2
            events = []
            while time.monotonic() < deadline:
                try:
                    event = self.events.get(timeout=0.1)
                except queue.Empty:
                    continue
                events.append(event)
                if event[0] == "transcript":
                    break

        self.assertIn(
            ("transcript", "Please remember my favorite color is blue."), events
        )
        self.assertIn(("status", "Listening... release right Ctrl to send."), events)
        self.assertEqual(len(observed_audio), 1)
        self.assertEqual(observed_audio[0].shape, (800,))
        self.assertTrue(self.fake_streams[0].stopped)
        self.assertTrue(self.fake_streams[0].closed)

    def test_first_transcription_shows_model_loading_status(self):
        class FakeTranscriber:
            def __init__(self, **_kwargs):
                pass

            def transcribe(self, _audio):
                return ""

        with patch("kerstro.mouth.voice.Transcriber", FakeTranscriber):
            self.controller._transcribe_and_send(np.ones(800, dtype=np.float32))

        statuses = []
        while not self.events.empty():
            event, payload = self.events.get_nowait()
            if event == "status":
                statuses.append(payload)
        self.assertTrue(
            any("Loading local speech model 'tiny.en'" in status for status in statuses)
        )
        self.assertIn("Transcribing locally...", statuses)

    def test_push_to_talk_does_not_open_microphone_while_speaking(self):
        self.controller.barge_in = False
        self.speech.speaking.set()
        self.controller._on_press(self.key.ctrl_r)
        self.controller._on_release(self.key.ctrl_r)
        self.assertEqual(self.fake_streams, [])
        self.assertFalse(self.controller._recording)

    def test_barge_in_stops_speech_and_opens_microphone(self):
        controller = VoiceController(
            events=self.events,
            agent_cancel=self.cancel,
            speech=self.speech,
            voice_config={"barge_in": True, "stt_model": "tiny.en"},
        )
        self.speech.speaking.set()
        controller._on_press(self.key.ctrl_r)
        self.assertTrue(controller._recording)
        self.assertFalse(self.speech.speaking.is_set())
        controller._on_release(self.key.ctrl_r)
        self.assertFalse(controller._recording)
        controller.stop()

    def test_f8_remains_available_when_configured(self):
        controller = VoiceController(
            events=self.events,
            agent_cancel=self.cancel,
            speech=SpeechOutput(),
            voice_config={"push_to_talk_key": "F8", "stt_model": "tiny.en"},
        )
        controller._on_press(self.key.f8)
        self.assertEqual(len(self.fake_streams), 1)
        self.assertIn(
            ("status", "Listening... release F8 to send."),
            list(self.events.queue),
        )
        controller.stop()

    def test_speech_start_stops_active_capture(self):
        self.controller._on_press(self.key.ctrl_r)
        stream = self.fake_streams[0]
        self.speech.on_speech_start()
        self.assertTrue(self.speech.speaking.is_set() is False)
        self.assertTrue(self.controller._speech_active.is_set())
        self.assertTrue(stream.stopped)
        self.assertTrue(stream.closed)
        self.assertFalse(self.controller._recording)
        self.controller.stop()

    def test_vad_interrupts_speech_and_buffers_the_user_utterance(self):
        self.controller._speech_active.set()
        self.speech.stop = Mock()
        block = np.ones((800, 1), dtype=np.float32)

        self.controller._capture_audio(block, 800, None, None)
        self.controller._capture_audio(block, 800, None, None)

        self.speech.stop.assert_called_once_with()
        self.cancel.assert_called_once_with()
        self.assertTrue(self.controller._barge_recording)
        self.assertEqual(len(self.controller._audio_blocks), 1)


if __name__ == "__main__":
    unittest.main()
