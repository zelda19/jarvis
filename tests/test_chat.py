import fcntl
import io
import os
import sys
import unittest
from contextlib import nullcontext, redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType
from unittest.mock import patch

from jarvis.cli import main
from jarvis.collectors import CpuTemperature, Snapshot
from jarvis.voice import VoiceError, speak as play_voice

NOW = datetime(2026, 11, 25, 9, 30, tzinfo=timezone.utc)


class ChatTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory(dir=Path(__file__).resolve().parent)))
        self.state = self.root / "state/jarvis"
        self.enterContext(patch.dict(os.environ, {
            "HOME": str(self.root), "XDG_CONFIG_HOME": str(self.root / "config"),
            "XDG_STATE_HOME": str(self.state.parent),
        }))
        self.explicit = self.root / "voice.toml"
        self.explicit.write_text('[voice]\nenabled = true\npiper_model = "fixture.onnx"\n')
        self.explicit.with_name("fixture.onnx").touch()
        console = ModuleType("rich.console")
        console.Console = lambda: self
        self.enterContext(patch.dict(sys.modules, {"rich.console": console}))
        self.clock = self.enterContext(patch("jarvis.app.datetime"))
        self.clock.now.return_value.astimezone.return_value = NOW
        self.local = self.enterContext(patch("jarvis.cli.datetime"))
        self.local.now.return_value = NOW
        self.collect = self.enterContext(patch("jarvis.app.collect_snapshot", return_value=Snapshot(
            NOW, battery_percent=72.36, battery_status="Charging", cpu_temperature=CpuTemperature(54),
            memory_percent=31, storage_free_bytes=12 * 1024**3,
        )))
        self.audio = self.enterContext(patch("jarvis.speech.voice.speak"))
        self.output = self.enterContext(redirect_stdout(io.StringIO()))
        self.errors = self.enterContext(redirect_stderr(io.StringIO()))

    def print(self, value, **options):
        print(value)

    def chat(self, *lines, voice=False, code=0, config=None):
        args = ["--config", str(config or self.explicit)] if voice or config else []
        with patch("builtins.input", side_effect=lines) as prompt:
            self.assertEqual(main([*args, "chat"]), code)
        self.assertEqual(prompt.call_count, len(lines))
        prompt.assert_called_with("jarvis> ")

    def test_every_query_and_alias_routes_and_help_lists_them(self):
        cases = (
            (("status", "show system status"), "System status"),
            (("health", "how healthy is my system"), "System health"),
            (("briefing", "give me a briefing"), "Daily briefing"),
            (("battery", "what's my battery percentage"), "Battery: 72.4%; charging state: Charging"),
            (("temperature", "temp", "what's the cpu temperature"), "CPU temperature: 54 °C"),
            (("memory", "ram", "how much memory am i using"), "Memory usage: 31%"),
            (("storage", "disk", "how much storage is free"), "Free storage on /: 12.00 GiB"),
            (("time", "what time is it"), "Local time: Wednesday, 25 November 2026, 09:30 UTC"),
        )
        # Match only the first report line, not readings repeated inside full reports.
        for names, expected in cases:
            for name in names:
                with self.subTest(name=name):
                    self.collect.reset_mock()
                    self.clock.reset_mock()
                    start = self.output.tell()
                    self.chat(f" \t{name.upper()}  ", "exit")
                    self.assertEqual(self.output.getvalue()[start:].splitlines()[2], expected)
                    self.clock.now.assert_called_once_with()
                    if names[0] == "time":
                        self.collect.assert_not_called()
                    else:
                        self.collect.assert_called_once_with(NOW)
        start = self.output.tell()
        self.chat("help", "?", "QuIt")
        expected = ["Accepted inputs:", *(f"  {name}: {', '.join(aliases)}" for (name, *aliases), _ in cases),
                    "  help: ?", "  exit: quit"]
        self.assertEqual(self.output.getvalue()[start:].splitlines()[2:], expected * 2)
        self.audio.assert_not_called()
        self.assertFalse(self.state.exists())

    def test_blank_help_and_rejected_lines_never_dispatch_or_speak(self):
        with patch("jarvis.cli._dispatch") as dispatch:
            self.chat("", " \t", "help", "status health", "battery; time", "health && briefing",
                      "show  system status", "  unsupported secret  ", "mute", "quit", voice=True)
        dispatch.assert_not_called()
        self.audio.assert_called_once()
        self.assertEqual(self.audio.call_args.args[0], "Good morning, sir. How may I assist you?")
        self.collect.assert_not_called()
        self.assertFalse((self.state / "history.json").exists())
        self.assertEqual(self.output.getvalue().count("Unsupported input. Type help"), 6)
        self.assertNotIn("unsupported secret", self.output.getvalue())

    def test_time_reads_clock_for_each_query_without_sampling_system(self):
        self.clock.now.return_value.astimezone.side_effect = [NOW, NOW.replace(minute=31)]
        self.chat("time", "what time is it", "exit")
        self.assertIn("09:30 UTC", self.output.getvalue())
        self.assertIn("09:31 UTC", self.output.getvalue())
        self.collect.assert_not_called()

    def test_unavailable_values_are_not_zero_and_partial_battery_survives(self):
        self.collect.side_effect = [Snapshot(NOW, battery_percent=0), *[Snapshot(NOW)] * 4]
        self.chat("battery", "battery", "temperature", "memory", "storage", "exit", voice=True)
        for line in (
            "Battery: 0.0%; charging state: Unavailable", "Battery: Unavailable; charging state: Unavailable",
            "CPU temperature: Unavailable", "Memory usage: Unavailable", "Free storage on /: Unavailable",
        ):
            self.assertIn(line, self.output.getvalue())
        self.assertEqual([call.args[0] for call in self.audio.call_args_list], [
            "Good morning, sir. How may I assist you?",
            "Battery is 0.0 percent, sir. Charging state: unavailable.",
            "Battery is unavailable, sir. Charging state: unavailable.",
            "CPU temperature is unavailable, sir.", "Memory usage is unavailable, sir.",
            "Free storage on the system drive is unavailable, sir.",
        ])

    def test_explicit_voice_prints_and_flushes_before_one_summary(self):
        seen = []

        def at_flush():
            seen.append(self.output.getvalue())

        def at_speech(text, model, fd, ready):
            self.assertEqual(seen[-1], self.output.getvalue())
            self.assertTrue(ready())
            self.assertEqual(model, self.explicit.with_name("fixture.onnx"))
            if text.startswith("Good morning"):
                self.assertEqual(seen[-1], "Good morning, sir. How may I assist you?\n")
                return
            self.assertEqual(text, "Battery is 72.4 percent, sir. Charging state: charging.")
            self.assertTrue(seen[-1].endswith("Battery: 72.4%; charging state: Charging\n"))
            raise VoiceError("fake playback failure")

        self.audio.side_effect = at_speech
        with patch.object(self.output, "flush", side_effect=at_flush):
            self.chat("battery", "help", "exit", voice=True)
        self.assertEqual(self.audio.call_count, 2)
        self.assertIn("speech unavailable: fake playback failure", self.errors.getvalue())
        self.assertIn("Accepted inputs:", self.output.getvalue())
        self.assertFalse((self.state / "history.json").exists())

    def test_mute_and_busy_lock_keep_text_without_playback(self):
        self.state.mkdir(parents=True)
        (self.state / "muted").touch()
        self.chat("time", "exit", voice=True)
        with (self.state / "speech.lock").open("rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with patch("jarvis.speech._marked", return_value=False):
                self.chat("memory", "exit", voice=True)
        self.audio.assert_not_called()
        self.assertIn("Local time:", self.output.getvalue())
        self.assertIn("Memory usage: 31%", self.output.getvalue())

    def test_exit_eof_and_prompt_interrupt_end_without_dispatch(self):
        with patch("jarvis.cli._dispatch") as dispatch:
            self.chat("exit")
            self.chat(EOFError)
            self.chat(KeyboardInterrupt, code=130)
        dispatch.assert_not_called()
        self.assertEqual(self.errors.getvalue(), "")

    def test_interrupt_during_playback_skips_fallback_and_can_speak_next_reply(self):
        with (
            patch.object(sys, "prefix", sys.base_prefix),
            patch("jarvis.voice.TemporaryDirectory", return_value=nullcontext(self.root)),
            patch("jarvis.voice._run", side_effect=[None, None, None, KeyboardInterrupt, None, None]) as tool,
            patch("jarvis.voice.speak", new=play_voice),
        ):
            self.chat("battery", "time", "exit", voice=True)
        self.assertEqual([call.args[0][0] for call in tool.call_args_list],
                         ["piper", "pw-play"] * 3)
        self.assertIn("speech cancelled", self.errors.getvalue())
        self.assertIn("Battery: 72.4%", self.output.getvalue())
        self.assertIn("Local time:", self.output.getvalue())

    def test_launch_greeting_uses_local_boundaries_and_no_snapshot(self):
        for hour, minute, label in ((0, 0, "morning"), (11, 59, "morning"),
                                    (12, 0, "afternoon"), (17, 59, "afternoon"),
                                    (18, 0, "evening"), (23, 59, "evening")):
            with self.subTest(hour=hour, minute=minute):
                self.local.now.return_value = NOW.replace(hour=hour, minute=minute)
                offset = self.output.tell()
                self.chat("help", "exit")
                new = self.output.getvalue()[offset:]
                self.assertEqual(new.splitlines()[0], f"Good {label}, sir. How may I assist you?")
                self.assertEqual(new.count("How may I assist you?"), 1)
        self.collect.assert_not_called()
        self.audio.assert_not_called()

    def test_custom_address_only_in_greeting_and_spoken_reply(self):
        config = self.root / "custom.toml"
        config.write_text('[voice]\nenabled = true\n[personality]\naddress = "Captain Reyes"\n')
        self.chat("battery", "exit", config=config)
        self.assertEqual(self.output.getvalue().count("Captain Reyes"), 1)
        self.assertIn("Battery: 72.4%; charging state: Charging", self.output.getvalue())
        self.assertEqual([call.args[0] for call in self.audio.call_args_list], [
            "Good morning, Captain Reyes. How may I assist you?",
            "Battery is 72.4 percent, Captain Reyes. Charging state: charging.",
        ])

    def test_disabled_chat_never_greets_reads_clock_or_prompts(self):
        self.assertEqual(main(["disable"]), 0)
        with patch("builtins.input") as prompt:
            self.assertEqual(main(["--config", str(self.explicit), "chat"]), 0)
        prompt.assert_not_called()
        self.local.now.assert_not_called()
        self.collect.assert_not_called()
        self.audio.assert_not_called()
        self.assertEqual(self.output.getvalue(), "")
        self.assertIn("jarvis enable", self.errors.getvalue())

    def test_disable_at_open_prompt_prevents_query_dispatch(self):
        def query(prompt):
            self.assertEqual(prompt, "jarvis> ")
            self.assertEqual(main(["disable"]), 0)
            return "status"

        with patch("builtins.input", side_effect=query) as prompt:
            self.assertEqual(main(["--config", str(self.explicit), "chat"]), 0)
        prompt.assert_called_once()
        self.collect.assert_not_called()
        self.audio.assert_called_once()  # Only the launch greeting.
        self.assertIn("jarvis enable", self.errors.getvalue())

    def test_failed_or_cancelled_greeting_still_opens_prompt(self):
        self.audio.side_effect = [VoiceError("fixture"), KeyboardInterrupt]
        self.chat("exit", voice=True)
        self.chat("quit", voice=True)
        self.assertEqual(self.output.getvalue().count("How may I assist you?"), 2)
        self.assertIn("speech unavailable: fixture", self.errors.getvalue())
        self.assertIn("speech cancelled", self.errors.getvalue())

    def test_invalid_config_exits_before_prompt(self):
        bad = self.root / "bad.toml"
        bad.write_text("[voice")
        with patch("builtins.input") as prompt:
            self.assertEqual(main(["--config", str(bad), "chat"]), 2)
        prompt.assert_not_called()
        self.assertIn("configuration error", self.errors.getvalue())
