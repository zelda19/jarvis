import io
import json
import os
import struct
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
    "Active": "yes", "State": "active", "Scope": "session-c1.scope", "Seat": "seat0",
    "LockedHint": "no",
}
SCOPE = "0::/user.slice/user-1000.slice/session-c1.scope"
FOCUS = {
    "id": 3, "title": "private title", "app_id": "com.example.Game", "pid": 456,
    "layout": {"window_size": [1920, 1080]}, "focus_timestamp": {"secs": 1, "nanos": 0},
}


def properties(data):
    return "\n".join(f"{key}={value}" for key, value in data.items()) + "\n"


def reply(window):
    return json.dumps({"Ok": {"FocusedWindow": window}}).encode() + b"\n"


class DesktopTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory(dir=Path(__file__).resolve().parent)))
        self.enterContext(patch.dict(os.environ, {
            "NIRI_SOCKET": str(self.root / "niri.sock"),
            "XDG_SESSION_ID": "not-used",
            "XDG_STATE_HOME": str(self.root / "state"),
            "XDG_CONFIG_HOME": str(self.root / "config"),
        }, clear=True))
        self.enterContext(patch("jarvis.desktop._PROC", self.root))
        self.enterContext(patch("jarvis.desktop.os.geteuid", return_value=1000))
        self.clock = self.enterContext(patch("jarvis.desktop._boot_ns", return_value=10_000_000_000))
        self.loginctl = self.enterContext(patch("jarvis.desktop.subprocess.run", side_effect=self.logind))
        self.socket = self.enterContext(patch("jarvis.desktop.socket.socket"))
        self.client = self.socket.return_value.__enter__.return_value
        self.client.getsockopt.return_value = struct.pack("3i", 123, 1000, 1000)
        self.client.recv.return_value = reply(FOCUS)
        self.sessions = [properties(SESSION)] * 2
        for pid in ("123", "456"):
            proc = self.root / pid
            proc.mkdir()
            (proc / "cgroup").write_text(SCOPE + "\n")
        (self.root / "123/exe").symlink_to("niri")
        (self.root / "456/comm").write_text("game-bin\n")
        self.settings = Settings(game_app_ids=("com.example.Game",), game_process_names=("game-bin",))

    def logind(self, argv, **kwargs):
        self.assertEqual(argv[:2], ["/usr/bin/loginctl", "--no-pager"])
        self.assertTrue(kwargs["check"])
        self.assertEqual(kwargs["stderr"], subprocess.DEVNULL)
        self.assertGreater(kwargs["timeout"], 0)
        self.assertLessEqual(kwargs["timeout"], 2)
        if argv[2] == "show-user":
            self.assertEqual(argv[3:], ["1000", "-p", "Display", "--value"])
            return SimpleNamespace(stdout="c1\n")
        self.assertEqual(argv[2:4], ["show-session", "c1"])
        return SimpleNamespace(stdout=self.sessions.pop(0))

    def test_exact_app_id_and_comm_are_positive_only(self):
        self.assertEqual(desktop.desktop_reason(self.settings), "gaming")
        self.assertEqual(self.loginctl.call_count, 4)
        self.client.sendall.assert_called_once_with(b'"FocusedWindow"\n')

        for settings, reason in (
            (Settings(game_app_ids=("com.example.game", "com.example.*")), "fullscreen-unavailable"),
            (Settings(game_process_names=("Game-bin", "game")), "fullscreen-unavailable"),
            (Settings(game_process_names=("game-bin",)), "gaming"),
            (Settings(), "fullscreen-unavailable"),
        ):
            with self.subTest(reason=reason, settings=settings):
                self.sessions = [properties(SESSION)] * 2
                with patch("jarvis.desktop.Path.stat", return_value=SimpleNamespace(st_uid=1000)):
                    self.assertEqual(desktop.desktop_reason(settings), reason)

    def test_locked_and_ineligible_sessions_never_connect(self):
        self.sessions = [properties(SESSION | {"LockedHint": "yes"})]
        self.assertEqual(desktop.desktop_reason(self.settings), "locked")
        for change in (
            {"User": "1"}, {"Remote": "yes"}, {"Active": "no"}, {"State": "online"},
            {"Type": "tty"}, {"Class": "manager"}, {"Seat": ""}, {"LockedHint": ""},
            {"Scope": "session-other.scope"},
        ):
            with self.subTest(change=change):
                self.sessions = [properties(SESSION | change)]
                self.assertEqual(desktop.desktop_reason(self.settings), "session-unavailable")
        self.socket.assert_not_called()

    def test_wrong_peer_or_scope_cannot_supply_evidence(self):
        self.client.getsockopt.return_value = struct.pack("3i", 123, 1001, 1001)
        self.assertEqual(desktop.desktop_reason(self.settings), "niri-session-unbound")
        self.client.getsockopt.return_value = struct.pack("3i", 123, 1000, 1000)
        (self.root / "123/cgroup").write_text(SCOPE + "-other\n")
        self.assertEqual(desktop.desktop_reason(self.settings), "niri-session-unbound")
        self.client.sendall.assert_not_called()

    def test_unbound_window_process_is_not_a_name_match(self):
        (self.root / "456/cgroup").write_text("0::/user.slice/user-1000.slice/user@1000.service\n")
        with patch("jarvis.desktop.Path.stat", return_value=SimpleNamespace(st_uid=1000)):
            self.assertEqual(
                desktop.desktop_reason(Settings(game_process_names=("game-bin",))),
                "niri-focus-unavailable",
            )

    def test_no_or_incomplete_focus_does_not_clear_or_match(self):
        for window in (None, FOCUS | {"app_id": None}, FOCUS | {"pid": True}, FOCUS | {"id": None}):
            with self.subTest(window=window):
                self.sessions = [properties(SESSION)]
                self.client.recv.return_value = reply(window)
                self.assertEqual(desktop.desktop_reason(self.settings), "niri-focus-unavailable")

    def test_stale_or_changed_evidence_overrules_game_match(self):
        self.sessions[1] = properties(SESSION | {"LockedHint": "yes"})
        self.assertEqual(desktop.desktop_reason(self.settings), "session-changed")
        self.sessions = [properties(SESSION)] * 2

        def late(*args):
            self.clock.return_value += desktop._BUDGET_NS
            return reply(FOCUS)

        self.client.recv.side_effect = late
        self.assertEqual(desktop.desktop_reason(self.settings), "session-stale")

    def test_framing_is_bounded_and_rejects_malformed_replies(self):
        self.client.recv.side_effect = [reply(FOCUS)[:10], reply(FOCUS)[10:]]
        self.assertEqual(desktop.desktop_reason(self.settings), "gaming")
        self.client.recv.side_effect = None
        for data in (b"bad\n", b'{"Ok":{},"Ok":{}}\n', b'{"Ok":{}}\nextra', b"x" * 4096):
            with self.subTest(data=data[:30]):
                self.sessions = [properties(SESSION)]
                self.client.recv.reset_mock()
                self.client.recv.return_value = data
                self.assertEqual(desktop.desktop_reason(self.settings), "session-unavailable")
                self.assertLessEqual(self.client.recv.call_count, 16)

    def test_desktop_check_ignores_activation_and_does_not_touch_speech_state(self):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err), patch("jarvis.schedule.run") as run:
            self.assertEqual(main(["scheduled", "--desktop-check"]), 0)
            run.assert_not_called()
        self.assertEqual(out.getvalue(), "scheduled: desktop: fullscreen-unavailable\n")
        self.assertEqual(err.getvalue(), "")
        self.assertFalse((self.root / "state").exists())

    def test_enabled_trigger_remains_silent_even_with_bound_window(self):
        path = self.root / "settings.toml"
        path.write_text('[voice]\nenabled = true\n[announcements]\nenabled = true\n[schedule]\nlogin_greeting = true\n')
        out = io.StringIO()
        with redirect_stdout(out), patch("jarvis.schedule.speak") as speak, patch("jarvis.schedule._briefing") as briefing:
            self.assertEqual(main(["--config", str(path), "scheduled", "login"]), 0)
            speak.assert_not_called()
            briefing.assert_not_called()
        self.assertEqual(out.getvalue(), "scheduled: suppressed: fullscreen-unavailable\n")
        self.assertFalse((self.root / "state").exists())

    def test_desktop_check_requires_no_trigger_or_preflight_flag(self):
        for argv in ([], ["login", "--desktop-check"], ["--check", "--desktop-check"]):
            with self.subTest(argv=argv), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as raised:
                main(["scheduled", *argv])
            self.assertEqual(raised.exception.code, 2)
        self.loginctl.assert_not_called()
        self.socket.assert_not_called()

    def test_game_settings_are_validated_and_preserve_exact_case(self):
        path = self.root / "settings.toml"
        path.write_text('[schedule]\ngame_app_ids = ["An.App"]\ngame_process_names = ["Game-bin"]\n')
        loaded = load_settings(path)
        self.assertEqual(loaded.game_app_ids, ("An.App",))
        self.assertEqual(loaded.game_process_names, ("Game-bin",))
        for entry in (
            'game_app_ids = "An.App"', 'game_app_ids = [1]', 'game_app_ids = [" "]',
            'game_process_names = ["sixteenbyteslong"]', 'game_process_names = ["bad\\nname"]',
        ):
            with self.subTest(entry=entry):
                path.write_text(f"[schedule]\n{entry}\n")
                with self.assertRaises(ConfigError):
                    load_settings(path)
