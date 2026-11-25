import io
import os
import subprocess
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from jarvis import desktop
from jarvis.cli import main
from jarvis.config import ConfigError, Settings, load_settings

SESSION = {
    "Id": "c1", "User": "1000", "Type": "wayland", "Class": "user", "Remote": "no",
    "Active": "yes", "State": "active", "Seat": "seat0",
    "LockedHint": "no",
}
MONO = 100_000_000_000
REAL = 1_800_000_000_000_000_000


def properties(data):
    return "\n".join(f"{key}={value}" for key, value in data.items()) + "\n"


class DesktopTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory(dir=Path(__file__).resolve().parent)))
        self.enterContext(patch.dict(os.environ, {
            "XDG_SESSION_ID": "not-used",
            "XDG_STATE_HOME": str(self.root / "state"),
            "XDG_CONFIG_HOME": str(self.root / "config"),
        }, clear=True))
        self.enterContext(patch("jarvis.desktop.os.geteuid", return_value=1000))
        self.clock = self.enterContext(patch("jarvis.desktop._boot_ns", return_value=MONO))
        self.enterContext(patch("jarvis.desktop.time.monotonic_ns", return_value=MONO))
        self.enterContext(patch("jarvis.desktop.time.time_ns", return_value=REAL))
        self.loginctl = self.enterContext(patch("jarvis.desktop.subprocess.run", side_effect=self.logind))
        self.session = properties(SESSION)
        self.stamps = {"TimestampMonotonic": f"t {(MONO - 1_000_000_000) // 1000}\n",
                       "Timestamp": f"t {(REAL - 1_000_000_000) // 1000}\n"}

    def logind(self, argv, **kwargs):
        self.assertTrue(kwargs["check"])
        self.assertEqual(kwargs["stderr"], subprocess.DEVNULL)
        self.assertGreater(kwargs["timeout"], 0)
        self.assertLessEqual(kwargs["timeout"], 2)
        if argv[0] == "/usr/bin/busctl":
            self.assertEqual(argv[1:3], ("--system", "--no-pager"))
            if argv[3] == "call":
                self.assertEqual(argv[-3:], ("GetSession", "s", "c1"))
                return SimpleNamespace(stdout='o "/org/freedesktop/login1/session/c1"\n')
            self.assertEqual(argv[3:7], ("get-property", "org.freedesktop.login1",
                                          "/org/freedesktop/login1/session/c1", "org.freedesktop.login1.Session"))
            return SimpleNamespace(stdout=self.stamps[argv[-1]])
        self.assertEqual(argv[:2], ("/usr/bin/loginctl", "--no-pager"))
        if argv[2] == "show-user":
            self.assertEqual(argv[3:], ("1000", "-p", "Display", "--value"))
            return SimpleNamespace(stdout="c1\n")
        self.assertEqual(argv[2:4], ("show-session", "c1"))
        return SimpleNamespace(stdout=self.session)

    def test_eligible_on_wayland_or_x11_without_compositor(self):
        for kind in ("wayland", "x11"):
            self.session = properties(SESSION | {"Type": kind})
            self.assertEqual(desktop.check(), desktop.Session("c1"))
        self.assertEqual(self.loginctl.call_count, 4)

    def test_locked_and_invalid_required_evidence(self):
        self.session = properties(SESSION | {"LockedHint": "yes"})
        self.assertEqual(desktop.check(login=True), "locked")
        for change in (
            {"User": "1"}, {"Remote": "yes"}, {"Active": "no"}, {"State": "online"},
            {"Type": "tty"}, {"Class": "manager"}, {"Seat": ""}, {"LockedHint": ""},
            {"Id": "other"}, {"LockedHint": "maybe"},
        ):
            with self.subTest(change=change):
                self.session = properties(SESSION | change)
                self.assertEqual(desktop.check(), "session-unavailable")
        self.session = properties({k: v for k, v in SESSION.items() if k != "LockedHint"})
        self.assertEqual(desktop.check(), "session-unavailable")

    def test_stale_and_unavailable_queries_fail_closed(self):
        self.clock.side_effect = [MONO, MONO, MONO, MONO + desktop._BUDGET_NS]
        self.assertEqual(desktop.check(), "session-stale")
        self.clock.side_effect = None
        self.loginctl.side_effect = FileNotFoundError
        self.assertEqual(desktop.check(), "session-unavailable")
        self.loginctl.side_effect = subprocess.TimeoutExpired("loginctl", 2)
        self.assertEqual(desktop.check(), "session-stale")

    def test_login_has_independent_freshness_on_both_clocks(self):
        self.assertEqual(desktop.check(login=True), desktop.Session("c1", MONO - 1_000_000_000))
        for key, now in (("TimestampMonotonic", MONO), ("Timestamp", REAL)):
            for bad in ("", "s 1", "t 0", f"t {(now - 60_000_000_000) // 1000}", f"t {now // 1000 + 1}"):
                with self.subTest(key=key, bad=bad), patch.dict(self.stamps, {key: bad}):
                    self.assertEqual(desktop.check(login=True), "login-not-fresh")
                    self.assertEqual(desktop.check(), desktop.Session("c1"))

    def test_desktop_check_ignores_activation_and_does_not_touch_speech_state(self):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err), patch("jarvis.schedule.run") as run:
            self.assertEqual(main(["scheduled", "--desktop-check"]), 0)
            run.assert_not_called()
        self.assertEqual(out.getvalue(), "scheduled: desktop: session-eligible\n")
        self.assertEqual(err.getvalue(), "")
        self.assertFalse((self.root / "state").exists())

    def test_fresh_login_admits_without_compositor(self):
        path = self.root / "settings.toml"
        path.write_text('[voice]\nenabled = true\n[announcements]\nenabled = true\n[schedule]\nlogin_greeting = true\n')
        out = io.StringIO()
        with (redirect_stdout(out), patch("jarvis.schedule._boot_id", return_value="fake-boot"),
              patch("jarvis.speech.voice.speak") as speak):
            self.assertEqual(main(["--config", str(path), "scheduled", "login"]), 0)
            speak.assert_called_once()
        self.assertEqual(out.getvalue(), "")

    def test_desktop_check_requires_no_trigger_or_preflight_flag(self):
        for argv in ([], ["login", "--desktop-check"], ["--check", "--desktop-check"]):
            with self.subTest(argv=argv), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as raised:
                main(["scheduled", *argv])
            self.assertEqual(raised.exception.code, 2)
        self.loginctl.assert_not_called()

    def test_legacy_game_settings_are_validated_but_ignored(self):
        path = self.root / "settings.toml"
        path.write_text('[schedule]\ngame_app_ids = ["An.App"]\ngame_process_names = ["Game-bin"]\n')
        self.assertEqual(load_settings(path), Settings())
        for entry in (
            'game_app_ids = "An.App"', 'game_app_ids = [1]', 'game_app_ids = [" "]',
            'game_process_names = ["sixteenbyteslong"]', 'game_process_names = ["bad\\nname"]',
        ):
            with self.subTest(entry=entry):
                path.write_text(f"[schedule]\n{entry}\n")
                with self.assertRaises(ConfigError):
                    load_settings(path)
