import curses
import io
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from jarvis import cli, speech, tui
from jarvis.config import Settings


class Screen:
    def __init__(self, keys, size=(24, 80)):
        self.keys = iter(keys)
        self.size = size
        self.frames = []
        self.refreshes = 0

    def getmaxyx(self):
        return self.size

    def erase(self):
        self.frames.append({})

    def addnstr(self, row, col, text, length, style):
        assert 0 <= row < self.size[0] and 0 <= col and 0 < length < self.size[1] - col
        self.frames[-1][row] = (text[:length], style)

    def refresh(self):
        self.refreshes += 1

    def getch(self):
        key = next(self.keys)
        if isinstance(key, tuple):
            self.size = key
            return curses.KEY_RESIZE
        return key


class TuiTests(unittest.TestCase):
    def setUp(self):
        path = Path(self.enterContext(TemporaryDirectory(dir=Path(__file__).parent)))
        self.root = path / "jarvis"
        self.enterContext(patch.dict(os.environ, {"HOME": str(path), "XDG_STATE_HOME": str(path)}))
        self.enterContext(patch.object(curses, "curs_set"))
        self.enterContext(patch.object(curses, "has_colors", return_value=False))
        self.audio = self.enterContext(patch("jarvis.voice._run"))

    def tearDown(self):
        self.audio.assert_not_called()

    def test_banner_colors_toggles_and_configured_times(self):
        screen = Screen([curses.KEY_DOWN] * 8 + [
            10, curses.KEY_DOWN, 10, curses.KEY_DOWN, 10, curses.KEY_DOWN, 10, ord("Q"),
        ], size=(32, 80))
        with patch.object(curses, "has_colors", return_value=True), patch.object(curses, "init_pair"), \
                patch.object(curses, "color_pair", side_effect=lambda pair: pair << 8):
            tui._screen(screen, Settings(morning="07:30", evening="18:30"), None)
        first, last = screen.frames[0], screen.frames[-1]
        self.assertEqual([first[row][0] for row in range(6)], tui._BANNER)
        self.assertIn(("System reports", (1 << 8) | curses.A_BOLD), first.values())
        self.assertIn(("Controls", (1 << 8) | curses.A_BOLD), first.values())
        self.assertNotIn("Launch interactive chat", "\n".join(text for text, _ in first.values()))
        self.assertTrue(any(text.rstrip() == "> System status" and style & curses.A_REVERSE
                            for text, style in first.values()))
        self.assertTrue(any(text == "  Master       Disabled" and style == 3 << 8
                            for text, style in screen.frames[-2].values()))
        self.assertIn("Evening briefing (configured): 18:30", [text for text, _ in last.values()])
        self.assertTrue(speech.is_disabled() and speech.is_muted() and speech.is_gaming())

    def test_small_resize_and_on_demand_status(self):
        keys = [10, curses.KEY_DOWN, (2, 25), ord("r"), (24, 80), 27, ord("q")]
        screen = Screen(keys, size=(5, 35))
        status = SimpleNamespace(title="System status", sections=(("Readings", ("CPU usage: 42%",)),))
        with patch("jarvis.app.run_report", return_value=status) as collect:
            tui._screen(screen, Settings(morning="07:30"), None)
        self.assertEqual([call.args for call in collect.call_args_list], [("status",), ("status",)])
        self.assertTrue(any(("CPU usage: 42%", 0) in frame.values() for frame in screen.frames))
        self.assertFalse(self.root.exists())

    def test_refresh_reloads_settings_and_cli_exits_without_chat(self):
        screen = Screen([ord("r"), curses.KEY_UP, curses.KEY_UP, 10, 27, ord("q")])
        settings = Settings(address="Captain")
        with patch("sys.stdin.isatty", return_value=True), patch("sys.stdout.isatty", return_value=True), \
                patch.object(curses, "wrapper", side_effect=lambda fn, *args: fn(screen, *args)), \
                patch.object(cli, "_chat") as chat, \
                patch("jarvis.tui.load_settings", return_value=settings) as reload:
            self.assertEqual(cli.main(["tui"]), 0)
        reload.assert_called_once_with(None)
        chat.assert_not_called()
        self.assertTrue(any("Preferred address: Captain" in [text for text, _ in frame.values()]
                            for frame in screen.frames))

    def test_all_reports_render_before_shared_speech_and_escape_returns(self):
        intents = ("status", "health", "briefing", "battery", "temperature", "memory", "storage", "time")
        keys = [10, 27]
        for _ in intents[1:]:
            keys.extend((curses.KEY_DOWN, 10, 27))
        screen = Screen([*keys, ord("q")])

        def collect(intent):
            return SimpleNamespace(title=intent, sections=(), speech_text=f"{intent} result.")

        def play(text, *args):
            intent = text.split()[0]
            self.assertIn(intent, [line for line, _ in screen.frames[-1].values()])
            self.assertEqual(screen.refreshes, len(screen.frames))

        with patch("jarvis.app.run_report", side_effect=collect) as run_report, \
                patch("jarvis.speech.voice.speak", side_effect=play) as voice:
            tui._screen(screen, Settings(voice_enabled=True), None)
        self.assertEqual([call.args for call in run_report.call_args_list], [(name,) for name in intents])
        self.assertEqual([call.args[0] for call in voice.call_args_list],
                         [f"{name} result, sir." for name in intents])
        self.assertTrue(any(line.startswith("> Local time") for line, _ in screen.frames[-1].values()))

    def test_refresh_is_silent_and_mute_and_disabled_keep_reports_visible(self):
        report = SimpleNamespace(title="Report visible", sections=(), speech_text="Report ready.")
        for blocker in (None, speech.set_muted, speech.set_disabled):
            with self.subTest(blocker=blocker):
                if blocker:
                    blocker(True)
                screen = Screen([10, ord("r"), 27, ord("q")])
                with patch("jarvis.app.run_report", return_value=report) as collect, \
                        patch("jarvis.tui.load_settings", return_value=Settings(voice_enabled=True)), \
                        patch("jarvis.speech.voice.speak") as voice:
                    tui._screen(screen, Settings(voice_enabled=True), None)
                self.assertEqual(collect.call_count, 2)
                self.assertEqual(voice.call_count, 0 if blocker else 1)
                self.assertIn("Report visible", [text for text, _ in screen.frames[-2].values()])
                if blocker:
                    blocker(False)

    def test_exit_menu_and_non_terminal_diagnostic(self):
        self.assertIsNone(tui._screen(Screen([curses.KEY_UP, 10]), Settings(), None))
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as errors, \
                patch.object(curses, "wrapper") as wrapper:
            self.assertEqual(cli.main(["tui"]), 1)
        wrapper.assert_not_called()
        self.assertIn("requires an interactive terminal", errors.getvalue())
