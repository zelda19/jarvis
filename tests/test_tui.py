import curses
import io
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from jarvis import cli, planner, speech, tui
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

    def addnstr(self, row, col, text, length, style=0):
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

    get_wch = getch

    def move(self, row, col):
        self.cursor = row

    def clrtoeol(self):
        self.frames[-1].pop(self.cursor, None)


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
        screen = Screen([ord("r"), curses.KEY_UP, curses.KEY_UP, curses.KEY_UP, 10, 27, ord("q")])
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

    def test_planning_quick_add_and_log_stay_silent_and_escape_cancels(self):
        with redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["plan", "goal-add", "Learn programming", "minutes"]), 0)
            self.assertEqual(cli.main(["plan", "target-set", "1", "60"]), 0)
        speech.set_disabled(True)
        screen = Screen([
            curses.KEY_UP, curses.KEY_UP, 10,
            ord("a"), *"Cancelled draft", "\n", "\x1b",
            ord("a"), *"Practise Python", "\n", "\n", curses.KEY_DOWN, 10,
            ord(" "), ord(" "),
            9, ord("l"), *"30", "\n", "\n",
            27, ord("q"),
        ], size=(32, 80))
        tui._screen(screen, Settings(voice_enabled=True), None)
        dashboard = planner.execute(SimpleNamespace(action="today"))
        self.assertIn("30 / 60 minutes", dashboard)
        self.assertIn("[open] Practise Python — Learn programming", dashboard)
        self.assertNotIn("Cancelled draft", dashboard)
        rendered = "\n".join(text for frame in screen.frames for text, _ in frame.values())
        for heading in ("[Today]", "[Weekly]", "[Completed]", "[#####-----] 30/60"):
            self.assertIn(heading, rendered)
        self.assertNotIn("Item ID", rendered)
        self.assertNotIn("Commitment ID", rendered)
        self.assertNotIn("#1 ", rendered)

    def test_planning_tabs_create_and_edit_goal_and_target_without_ids(self):
        screen = Screen([
            curses.KEY_UP, curses.KEY_UP, 10, 9,
            ord("a"), *"Job search", "\n", *"calls", "\n", "5", "\n", "\n",
            10, curses.KEY_DOWN, 10, "\n", "\b", "6", "\n",
            9, ord("a"), *"Practise coding", "\n", *"minutes", "\n",
            10, curses.KEY_DOWN, curses.KEY_DOWN, 10, *" daily", "\n",
            (5, 26), 9, 27, ord("q"),
        ], size=(32, 80))
        tui._screen(screen, Settings(), None)
        snapshot = planner.execute(SimpleNamespace(action="today"))
        self.assertIn("Job search [standalone]: 0 / 6 calls", snapshot)
        self.assertIn("Practise coding daily [active]", snapshot)
        rendered = "\n".join(text for frame in screen.frames for text, _ in frame.values())
        self.assertIn("[Goals]", rendered)
        self.assertIn("Planning · Upcoming", rendered)

    def test_commitment_delete_requires_confirmation_and_preserves_weekly_progress(self):
        with redirect_stdout(io.StringIO()):
            for args in (
                ["goal-add", "Find employment", "applications"],
                ["target-set", "1", "10"],
                ["log", "1", "3"],
                ["commit-add", "Draft CV", "--goal", "1"],
            ):
                self.assertEqual(cli.main(["plan", *args]), 0)
        for confirm in ([10], [27], [curses.KEY_DOWN, 10]):
            screen = Screen([curses.KEY_UP, curses.KEY_UP, 10, 10, curses.KEY_UP, 10,
                             *confirm, 27, ord("q")], size=(32, 80))
            tui._screen(screen, Settings(), None)
            result = planner.execute(SimpleNamespace(action="today"))
            self.assertEqual("Draft CV" in result, confirm != [curses.KEY_DOWN, 10])
            self.assertIn("3 / 10 applications", result)
            self.assertTrue(any("Delete “Draft CV”" in text
                                for frame in screen.frames for text, _ in frame.values()))

    def test_voice_shortcut_confirms_before_reporting_and_keeps_keyboard_navigation(self):
        settings = Settings(voice_enabled=True, vosk_python=Path("/fixture/python"))
        screen = Screen([ord("v"), 27, ord("v"), 10, 27, 10, ord("q")])
        report = SimpleNamespace(title="Confirmed report", sections=(), speech_text="Report ready.")
        with patch("jarvis.voice_check.recognize", return_value=('Heard: "time"', "time")) as recognize, \
                patch("jarvis.app.run_report", return_value=report) as collect, \
                patch("jarvis.speech.voice.speak") as voice:
            tui._screen(screen, settings, None)
        self.assertEqual(recognize.call_count, 2)
        self.assertEqual([call.args for call in collect.call_args_list], [("time",), ("status",)])
        self.assertEqual(voice.call_count, 2)
        self.assertTrue(any('Heard: "time"' in text for frame in screen.frames for text, _ in frame.values()))

    def test_muted_voice_shortcut_leaves_typed_reports_available(self):
        speech.set_muted(True)
        settings = Settings(voice_enabled=True, vosk_python=Path("/fixture/python"))
        screen = Screen([ord("v"), 10, ord("q")])
        report = SimpleNamespace(title="Text report", sections=(), speech_text="Report ready.")
        with patch("jarvis.voice_check._pcm") as capture, \
                patch("jarvis.app.run_report", return_value=report) as collect, \
                patch("jarvis.speech.voice.speak") as voice:
            tui._screen(screen, settings, None)
        capture.assert_not_called()
        collect.assert_called_once_with("status")
        voice.assert_not_called()
        self.assertTrue(any(("Voice input disabled: JARVIS is muted.", 0) in frame.values()
                            for frame in screen.frames))
