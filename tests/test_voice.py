import io
import os
import shutil
import subprocess
import sys
import unittest
from contextlib import nullcontext, redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType
from unittest.mock import patch

from jarvis.cli import _dispatch, main
from jarvis.collectors import Snapshot
from jarvis.config import Settings
from jarvis.personality import addressed_summary
from jarvis.reports import build_report
from jarvis.speech import speak as admit_speech
from jarvis.voice import _run, speak


TEXT = "Good morning."
MODEL = Path("/fake/model.onnx")
AUDIO = "/fake/audio/briefing.wav"


class VoiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.run_tool = self.enterContext(patch("jarvis.voice._run"))
        self.model_exists = self.enterContext(patch.object(Path, "is_file", return_value=True))
        self.enterContext(patch("jarvis.voice.TemporaryDirectory", return_value=nullcontext("/fake/audio")))
        self.enterContext(patch.object(sys, "prefix", sys.base_prefix))

    def speak(self) -> None:
        speak(TEXT, MODEL, 99, lambda: True)

    def test_piper_synthesizes_via_stdin_then_plays_wav(self) -> None:
        self.speak()
        piper, player = self.run_tool.call_args_list
        self.assertEqual(piper.args[0], ["piper", "--model", str(MODEL), "--output_file", AUDIO])
        self.assertEqual(piper.args[1:], (99, TEXT))
        self.assertEqual(player.args[0], ["pw-play", AUDIO])
        self.assertEqual(player.args[1:], (99,))

    def test_unactivated_venv_prefers_its_piper_without_losing_system_tools(self) -> None:
        base = Path(self.enterContext(TemporaryDirectory(dir=Path(__file__).resolve().parent)))
        venv, system, fallback = (base / name for name in ("venv/bin", "system", "fallback"))
        for directory, programs in (
            (venv, ("piper",)),
            (system, ("piper", "pw-play", "espeak-ng")),
            (fallback, ("espeak-ng",)),
        ):
            directory.mkdir(parents=True)
            for program in programs:
                executable = directory / program
                executable.touch(exist_ok=False)
                executable.chmod(0o700)

        for prefix, path, expect in (
            (venv.parent, os.pathsep.join(map(str, (venv, system))), [venv / "piper", system / "pw-play"]),
            (venv.parent, str(system), [venv / "piper", system / "pw-play"]),
            (base / "no-piper-venv", str(system), [system / "piper", system / "pw-play"]),
            (base / "no-piper-venv", str(fallback), [None, fallback / "espeak-ng"]),
        ):
            with (
                self.subTest(prefix=prefix, path=path),
                patch.object(sys, "prefix", str(prefix)),
                patch.dict(os.environ, {"PATH": path}, clear=True),
            ):
                resolved = []

                def resolve(args: list[str], *options: object) -> None:
                    executable = shutil.which(args[0])
                    resolved.append(Path(executable) if executable else None)
                    if executable is None:
                        raise FileNotFoundError(args[0])

                self.run_tool.side_effect = resolve
                self.speak()
                self.assertEqual(resolved, expect)
                self.assertEqual(os.environ["PATH"], path)

    def test_missing_model_skips_directly_to_espeak(self) -> None:
        self.model_exists.return_value = False
        self.speak()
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
                self.speak()
                self.assertEqual(self.run_tool.call_count, len(effects))
                self.assert_espeak()

    def assert_espeak(self) -> None:
        last = self.run_tool.call_args
        self.assertEqual(last.args[0], ["espeak-ng", "-v", "en-gb", "--stdin"])
        self.assertEqual(last.args[1:], (99, TEXT))

    def test_rechecks_before_playback_and_fallback(self) -> None:
        for failure in (None, FileNotFoundError("piper")):
            with self.subTest(failure=failure):
                self.run_tool.reset_mock()
                self.run_tool.side_effect = failure
                ready = iter([True, False])
                speak(TEXT, MODEL, 99, lambda: next(ready))
                self.run_tool.assert_called_once()

    def test_owned_tool_timeout_kills_and_reaps_child(self) -> None:
        with patch("jarvis.voice.subprocess.Popen") as spawn:
            child = spawn.return_value
            child.poll.return_value = None
            child.communicate.side_effect = subprocess.TimeoutExpired("piper", 60)
            with self.assertRaises(subprocess.TimeoutExpired):
                _run(["piper"], 99, TEXT)
        spawn.assert_called_once_with(
            ["piper"], stdin=subprocess.PIPE, encoding="utf-8", stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, start_new_session=True, pass_fds=(99,),
        )
        child.communicate.assert_called_once_with(TEXT, timeout=60)
        child.kill.assert_called_once()
        child.stdin.close.assert_called_once()
        child.wait.assert_called_once()


class ReportSpeechTests(unittest.TestCase):
    def setUp(self) -> None:
        console = ModuleType("rich.console")
        console.Console = lambda: self
        self.enterContext(patch.dict("sys.modules", {"rich.console": console}))
        self.snapshot = Snapshot(datetime(2026, 11, 25, 9, 30, tzinfo=timezone.utc), battery_percent=72.36)
        self.collect = self.enterContext(patch("jarvis.app.collect_snapshot", return_value=self.snapshot))
        root = self.enterContext(TemporaryDirectory(dir=Path(__file__).resolve().parent))
        self.enterContext(patch.dict(os.environ, {"XDG_STATE_HOME": root}))
        self.run_tool = self.enterContext(patch("jarvis.voice._run"))
        self.enterContext(patch.object(sys, "prefix", sys.base_prefix))
        self.speak = self.enterContext(patch("jarvis.cli.speak", wraps=admit_speech))
        self.output = self.enterContext(redirect_stdout(io.StringIO()))
        self.errors = self.enterContext(redirect_stderr(io.StringIO()))

    def print(self, value: str, **options: object) -> None:
        print(value)

    def test_disabled_commands_print_without_speaking(self) -> None:
        for command in ("status", "health", "briefing"):
            with self.subTest(command=command):
                self.assertEqual(_dispatch(command, Settings()), 0)
                self.assertIn(build_report(command, self.snapshot).title, self.output.getvalue())
        self.speak.assert_not_called()
        self.run_tool.assert_not_called()
        self.assertEqual(self.errors.getvalue(), "")

    def test_enabled_commands_flush_complete_text_before_speaking_once(self) -> None:
        self.check_enabled_commands(fail=False)

    def test_enabled_commands_keep_complete_text_when_both_routes_fail(self) -> None:
        self.check_enabled_commands(fail=True)

    def test_muted_report_keeps_full_text_without_audio(self) -> None:
        self.assertEqual(main(["mute"]), 0)
        self.assertEqual(_dispatch("status", Settings(True, MODEL)), 0)
        self.assertIn("System status", self.output.getvalue())
        self.run_tool.assert_not_called()

    def test_master_disabled_keeps_manual_report_text_only(self):
        self.assertEqual(main(["disable"]), 0)
        self.assertEqual(_dispatch("status", Settings(True, MODEL)), 0)
        self.assertIn("System status", self.output.getvalue())
        self.run_tool.assert_not_called()
        self.assertEqual(self.errors.getvalue(), "")

    def test_master_disable_between_synthesis_and_next_stage(self):
        with (
            patch.object(Path, "is_file", return_value=True),
            patch("jarvis.voice.TemporaryDirectory", return_value=nullcontext("/fake/audio")),
        ):
            for fail in (False, True):
                with self.subTest(synthesis_failed=fail):
                    def synthesis(args, fd, text):
                        self.assertEqual(args[0], "piper")
                        self.assertEqual(main(["disable"]), 0)  # Another invocation, while the lock is held.
                        if fail:
                            raise FileNotFoundError("fixture failure")

                    self.run_tool.reset_mock()
                    self.run_tool.side_effect = synthesis
                    self.assertEqual(_dispatch("status", Settings(True, MODEL)), 0)
                    self.run_tool.assert_called_once()
                    self.assertEqual(main(["enable"]), 0)
                    self.run_tool.assert_called_once()
        self.assertEqual(self.errors.getvalue(), "")

    def check_enabled_commands(self, *, fail: bool) -> None:
        with (
            patch.object(Path, "is_file", return_value=True),
            patch("jarvis.voice.TemporaryDirectory", return_value=nullcontext("/fake/audio")),
            patch.object(self.output, "flush", wraps=self.output.flush) as flush,
        ):
            for command in ("status", "health", "briefing"):
                with self.subTest(command=command):
                    for mock in (self.collect, self.run_tool, self.speak, flush):
                        mock.reset_mock()
                    for stream in (self.output, self.errors):
                        stream.seek(0)
                        stream.truncate()
                    report = build_report(command, self.snapshot)
                    expected = report.title + "\n" + "".join(
                        f"\n{heading}\n" + "\n".join(lines) + "\n" for heading, lines in report.sections
                    )

                    def check_flush() -> None:
                        self.assertEqual(self.output.getvalue(), expected)

                    def check_speak(text: str, settings: Settings) -> None:
                        flush.assert_called_once()
                        self.assertEqual(self.output.getvalue(), expected)
                        admit_speech(text, settings)

                    def check_playback(args: list[str], fd: int, text: str | None = None) -> None:
                        if args[0] != "pw-play":
                            self.assertEqual(text, addressed_summary(report.speech_text, "sir"))
                            self.assertEqual(text.count(", sir."), 1)
                        if fail:
                            raise FileNotFoundError(args[0])

                    flush.side_effect = check_flush
                    self.speak.side_effect = check_speak
                    self.run_tool.side_effect = check_playback
                    self.assertEqual(_dispatch(command, Settings(True, MODEL)), 0)
                    self.collect.assert_called_once()
                    self.speak.assert_called_once_with(addressed_summary(report.speech_text, "sir"), Settings(True, MODEL))
                    self.assertEqual(self.output.getvalue(), expected)
                    tools = [call.args[0][0] for call in self.run_tool.call_args_list]
                    self.assertEqual(tools, ["piper", "espeak-ng" if fail else "pw-play"])
                    if fail:
                        self.assertIn("speech unavailable", self.errors.getvalue())
                    else:
                        self.assertEqual(self.errors.getvalue(), "")
