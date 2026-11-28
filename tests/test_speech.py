import json
import unittest
import io
import os
import tempfile
import threading
import types
import urllib.error
from http.client import HTTPMessage
from pathlib import Path
from unittest.mock import patch

from kerstro.performance import PerformanceTrace
from kerstro.mouth.speech import SentenceSpeaker, SpeechOutput


class FakeSpeech(SpeechOutput):
    def __init__(self):
        super().__init__()
        self.sentences: list[str] = []

    def speak_sentence(self, text):
        self.sentences.append(text)


class SentenceSpeakerTests(unittest.TestCase):
    def test_complete_sentences_are_spoken_before_stream_finishes(self):
        speech = FakeSpeech()
        speaker = SentenceSpeaker(speech)
        speaker.feed("First sentence. Sec")
        self.assertEqual(speech.sentences, ["First sentence."])
        speaker.feed("ond sentence!")
        self.assertEqual(
            speech.sentences, ["First sentence.", "Second sentence!"]
        )
        speaker.finish()
        self.assertEqual(
            speech.sentences,
            ["First sentence.", "Second sentence!"],
        )

    def test_elevenlabs_failure_falls_back_to_windows_voice(self):
        output = SpeechOutput(provider="elevenlabs")
        windows = []
        with (
            patch.object(output, "_speak_elevenlabs", return_value=False),
            patch.object(output, "_speak_windows", side_effect=windows.append),
        ):
            output.speak_sentence("Hello.")
        self.assertEqual(windows, ["Hello."])
        self.assertFalse(output.speaking.is_set())

    def test_elevenlabs_credit_exhaustion_uses_windows_voice_fallback(self):
        output = SpeechOutput(provider="elevenlabs")
        notices = []
        output.on_notice = notices.append
        error = urllib.error.HTTPError(
            "https://example.invalid",
            401,
            "Unauthorized",
            HTTPMessage(),
            io.BytesIO(b'{"detail":{"status":"quota_exceeded"}}'),
        )
        with (
            patch.dict(os.environ, {"ELEVENLABS_API_KEY": "test-only"}),
            patch("kerstro.mouth.speech.urllib.request.urlopen", side_effect=error),
            patch.object(output, "_speak_windows", side_effect=lambda text: text) as windows,
        ):
            output.speak_sentence("Hello.")
        self.assertTrue(any("credits were exhausted" in note for note in notices))
        windows.assert_called_once_with("Hello.")
        self.assertFalse(output.speaking.is_set())


class FakeWindowsEngine:
    def __init__(self):
        self.thread_ids = []
        self.is_busy = False
        self.said = []
        self.stopped = threading.Event()
        self.started = threading.Event()
        self.auto_finish = True
        self.started_word_callback = None

    def connect(self, _event, callback):
        self.started_word_callback = callback
        return "started-word"

    def disconnect(self, _connection):
        self.started_word_callback = None

    def _record_thread(self):
        self.thread_ids.append(threading.get_ident())

    def startLoop(self, _use_driver_loop):
        self._record_thread()

    def say(self, text):
        self._record_thread()
        self.said.append(text)
        if self.started_word_callback is not None:
            self.started_word_callback("say", 0, 4)
        self.is_busy = True
        self.started.set()
        self.stopped.clear()

    def iterate(self):
        self._record_thread()
        if self.auto_finish:
            self.is_busy = False

    def isBusy(self):
        self._record_thread()
        return self.is_busy

    def stop(self):
        self._record_thread()
        self.is_busy = False
        self.stopped.set()

    def endLoop(self):
        self._record_thread()


class WindowsSpeechThreadTests(unittest.TestCase):
    def setUp(self):
        self.output = SpeechOutput()
        self.engine = FakeWindowsEngine()
        self.pyttsx3_patch = patch.dict(
            "sys.modules",
            {"pyttsx3": types.SimpleNamespace(init=lambda: self.engine)},
        )
        self.pyttsx3_patch.start()
        self.addCleanup(self.pyttsx3_patch.stop)

    def test_first_word_latency_is_logged_without_speech_text(self):
        with tempfile.TemporaryDirectory() as temp:
            log_path = Path(temp) / "action-log.jsonl"
            self.output._performance_trace = PerformanceTrace(log_path)
            self.output.speak_sentence("Private phrase.")
            self.output.close()

            contents = log_path.read_text(encoding="utf-8")
            records = [json.loads(line) for line in contents.splitlines()]

        first_word = [
            record
            for record in records
            if record.get("operation") == "first_word"
        ]
        self.assertEqual(len(first_word), 1)
        self.assertGreaterEqual(first_word[0]["duration_ms"], 0)
        self.assertNotIn("Private phrase", contents)

    def test_consecutive_calls_from_different_threads_share_owner_thread(self):
        caller_ids = []

        def speak(text):
            caller_ids.append(threading.get_ident())
            self.output._speak_windows(text)

        callers = [
            threading.Thread(target=speak, args=(f"Sentence {index}.",))
            for index in range(2)
        ]
        for caller in callers:
            caller.start()
        for caller in callers:
            caller.join(timeout=2)

        self.assertTrue(all(not caller.is_alive() for caller in callers))
        self.assertEqual(set(self.engine.said), {"Sentence 0.", "Sentence 1."})
        self.assertEqual(len(set(caller_ids)), 2)
        self.assertEqual(len(set(self.engine.thread_ids)), 1)
        self.assertNotEqual(caller_ids[0], self.engine.thread_ids[0])
        self.output.close()

    def test_stop_is_dispatched_to_engine_owner_thread(self):
        self.engine.auto_finish = False
        finished = threading.Event()

        def speak():
            try:
                self.output._speak_windows("Long sentence.")
            finally:
                finished.set()

        caller = threading.Thread(target=speak)
        caller.start()
        self.assertTrue(self.engine.started.wait(timeout=2))
        self.output.stop()
        caller.join(timeout=2)

        self.assertTrue(finished.is_set())
        self.assertFalse(caller.is_alive())
        self.assertEqual(len(set(self.engine.thread_ids)), 1)
        self.assertNotEqual(caller.ident, self.engine.thread_ids[0])
        self.output.close()


if __name__ == "__main__":
    unittest.main()
