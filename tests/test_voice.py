import io
import subprocess
import unittest
from contextlib import nullcontext, redirect_stderr, redirect_stdout
from pathlib import Path
from types import ModuleType
from unittest.mock import patch

from jarvis.cli import _dispatch
from jarvis.config import Settings
from jarvis.reports import Report
from jarvis.voice import speak


TEXT = "Good morning."
MODEL = Path("/fake/model.onnx")
AUDIO = "/fake/audio/briefing.wav"


class VoiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.run_tool = self.enterContext(patch("jarvis.voice.subprocess.run"))
        self.model_exists = self.enterContext(patch.object(Path, "is_file", return_value=True))
        self.enterContext(patch("jarvis.voice.TemporaryDirectory", return_value=nullcontext("/fake/audio")))

    def test_piper_synthesizes_via_stdin_then_plays_wav(self) -> None:
        speak(TEXT, MODEL)
        piper, player = self.run_tool.call_args_list
        self.assertEqual(piper.args[0], ["piper", "--model", str(MODEL), "--output_file", AUDIO])
        self.assertEqual(piper.kwargs["input"], TEXT)
        self.assertEqual(player.args[0], ["pw-play", AUDIO])
        self.assertEqual(player.kwargs["stdin"], subprocess.DEVNULL)
        for tool in (piper, player):
            self.assertGreater(tool.kwargs["timeout"], 0)
            self.assertTrue(tool.kwargs["check"])
            self.assertFalse(tool.kwargs.get("shell", False))

    def test_missing_model_skips_directly_to_espeak(self) -> None:
        self.model_exists.return_value = False
        speak(TEXT, MODEL)
        self.assertEqual(self.run_tool.call_count, 1)
        self.assert_espeak()

    def test_missing_tool_synthesis_failure_and_playback_timeout_fall_back(self) -> None:
        for effects in (
            [FileNotFoundError("piper"), None],
            [subprocess.CalledProcessError(1, "piper"), None],
            [None, subprocess.TimeoutExpired("pw-play", 60), None],
        ):
            with self.subTest(effects=effects):
                self.run_tool.reset_mock()
                self.run_tool.side_effect = effects
                speak(TEXT, MODEL)
                self.assertEqual(self.run_tool.call_count, len(effects))
                self.assert_espeak()

    def assert_espeak(self) -> None:
        last = self.run_tool.call_args
        self.assertEqual(last.args[0], ["espeak-ng", "-v", "en-gb", "--stdin"])
        self.assertEqual(last.kwargs["input"], TEXT)
        self.assertGreater(last.kwargs["timeout"], 0)


class BriefingSpeechTests(unittest.TestCase):
    def setUp(self) -> None:
        console = ModuleType("rich.console")
        console.Console = lambda: self
        self.enterContext(patch.dict("sys.modules", {"rich.console": console}))
        self.enterContext(
            patch("jarvis.app.run_report", return_value=Report("Daily briefing", (("Local time", (TEXT,)),)))
        )
        self.run_tool = self.enterContext(patch("jarvis.voice.subprocess.run"))
        self.output = self.enterContext(redirect_stdout(io.StringIO()))
        self.errors = self.enterContext(redirect_stderr(io.StringIO()))

    def print(self, value: str, **options: object) -> None:
        print(value)

    def test_disabled_briefing_and_enabled_non_briefings_never_launch_audio(self) -> None:
        for command, enabled in (("briefing", False), ("status", True), ("health", True)):
            with self.subTest(command=command):
                self.assertEqual(_dispatch(command, Settings(voice_enabled=enabled)), 0)
        self.run_tool.assert_not_called()

    def test_text_is_printed_first_and_survives_both_routes_failing(self) -> None:
        def fail(args: list[str], **options: object) -> None:
            self.assertIn(TEXT, self.output.getvalue())
            self.assertIn(TEXT, options["input"])
            raise FileNotFoundError(args[0])

        self.run_tool.side_effect = fail
        with (
            patch.object(Path, "is_file", return_value=True),
            patch("jarvis.voice.TemporaryDirectory", return_value=nullcontext("/fake/audio")),
            patch.object(self.output, "flush", wraps=self.output.flush) as flush,
        ):
            self.assertEqual(_dispatch("briefing", Settings(True, MODEL)), 0)
        flush.assert_called_once()
        self.assertEqual(self.run_tool.call_count, 2)
        self.assertIn("Daily briefing", self.output.getvalue())
        self.assertIn("speech unavailable", self.errors.getvalue())
