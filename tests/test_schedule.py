import fcntl
import io
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from jarvis.cli import main
from jarvis.config import ConfigError, Settings, load_settings
from jarvis.desktop import Session
from jarvis.schedule import run

NOW = datetime(2026, 11, 25, 8, 0, 10)
BOOT = 100_000_000_000
CONFIG = (
    '[voice]\nenabled = true\n[announcements]\nenabled = true\n'
    '[announcements.cooldowns]\nbriefing = 0\n'
    '[schedule]\nlogin_greeting = true\nmorning = "08:00"\nevening = "18:30"\n'
)


class ScheduleTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory(dir=Path(__file__).resolve().parent)))
        self.enterContext(patch.dict(os.environ, {"HOME": str(self.root), "XDG_STATE_HOME": str(self.root)}))
        self.state = self.root / "jarvis"
        self.config = self.root / "test.toml"
        self.config.write_text(CONFIG)
        self.settings = load_settings(self.config)
        self.local = self.enterContext(patch("jarvis.schedule.datetime"))
        self.enterContext(patch("jarvis.speech.datetime", new=self.local))
        self.local.now.return_value = NOW
        self.clock = self.enterContext(patch("jarvis.schedule._boot_ns", return_value=BOOT))
        self.enterContext(patch("jarvis.schedule._boot_id", return_value="fake-boot"))
        self.report = self.enterContext(patch("jarvis.schedule._briefing", return_value="Fake briefing."))
        self.audio = self.enterContext(patch("jarvis.speech.voice.speak"))
        self.signal = Session("fixture", BOOT - 1)
        self.probe = self.enterContext(patch("jarvis.schedule._desktop", side_effect=lambda *, login: (
            self.signal if login or isinstance(self.signal, str) else replace(self.signal, login_ns=None)
        )))

    def test_config_validation_and_independent_opt_in(self):
        self.assertEqual(run("login", replace(self.settings, login_greeting=False)), "login-disabled")
        self.assertEqual(run("morning", replace(self.settings, morning=None)), "slot-disabled")
        self.assertEqual(run("morning", Settings(morning="08:00")), "voice-disabled")
        self.assertEqual(run("morning", replace(self.settings, announcements_enabled=False)), "announcements-disabled")
        self.probe.assert_not_called()
        for entry in (
            'login_greeting = "true"', 'morning = 08:00:00', 'morning = "8:00"', 'evening = "24:00"',
            'morning = "08:00"\nevening = "08:00"', 'unexpected = true',
        ):
            with self.subTest(entry=entry):
                self.config.write_text(f"[schedule]\n{entry}\n")
                with self.assertRaises(ConfigError):
                    load_settings(self.config)

    def test_nearby_login_then_timer_share_one_reservation(self):
        self.local.now.return_value = NOW.replace(hour=7, minute=55, second=0)
        self.assertIsNone(run("login", self.settings))
        self.local.now.return_value = NOW
        self.assertEqual(run("morning", self.settings), "duplicate-or-cooldown")
        self.assertEqual(self.audio.call_count, 1)
        self.assertEqual(self.audio.call_args.args[0], "Welcome back.")
        self.report.assert_not_called()

    def test_timer_then_login_and_separate_evening_slot(self):
        self.assertIsNone(run("morning", self.settings))
        self.assertEqual(run("login", self.settings), "duplicate-or-cooldown")
        self.local.now.return_value = NOW.replace(hour=18, minute=30)
        self.assertIsNone(run("evening", self.settings))
        self.assertEqual(self.audio.call_count, 2)
        self.assertEqual(self.report.call_count, 2)
        self.assertEqual(self.audio.call_args.args[0], "Fake briefing, sir.")

    def test_login_near_midnight_and_standalone(self):
        self.local.now.return_value = NOW.replace(hour=23, minute=59)
        settings = replace(self.settings, morning="00:02")
        self.assertIsNone(run("login", settings))
        self.local.now.return_value = datetime(2026, 11, 26, 0, 2, 1)
        self.assertEqual(run("morning", settings), "duplicate-or-cooldown")
        self.assertIsNone(run("login", replace(settings, morning=None, evening=None)))
        self.assertEqual(run("login", replace(settings, morning=None, evening=None)), "duplicate-or-cooldown")
        self.assertEqual(self.audio.call_count, 2)

    def test_early_and_stale_catch_up_never_probe_or_collect(self):
        for sample in (NOW.replace(hour=7, minute=59), NOW.replace(minute=1, second=0), NOW.replace(hour=12)):
            self.local.now.return_value = sample
            self.assertEqual(run("morning", self.settings), "outside-slot-window")
        self.probe.assert_not_called()
        self.report.assert_not_called()
        self.audio.assert_not_called()
        self.assertFalse(self.state.exists())

    def test_suspend_or_slot_change_before_playback_denies_recheck(self):
        def synthesize(_text, _model, _fd, ready):
            self.assertTrue(ready())
            self.clock.return_value += 120_000_000_000
            self.assertFalse(ready())

        self.audio.side_effect = synthesize
        self.assertEqual(run("morning", self.settings), "trigger-expired")
        self.clock.return_value = BOOT

        def cross_boundary(_text, _model, _fd, ready):
            self.local.now.return_value = NOW.replace(minute=1)
            self.assertFalse(ready())

        self.audio.side_effect = cross_boundary
        self.assertEqual(run("evening", replace(self.settings, morning=None, evening="08:00")), "slot-changed")

    def test_fail_closed_for_unsupported_busy_missing_and_stale(self):
        for signal, reason in (
            ("session-unavailable", "session-unavailable"),
            ("session-stale", "session-stale"),
            ("locked", "locked"),
            ("login-not-fresh", "login-not-fresh"),
        ):
            with self.subTest(reason=reason):
                self.signal = signal
                self.assertEqual(run("login", self.settings), reason)
        self.report.assert_not_called()
        self.audio.assert_not_called()
        self.assertFalse(self.state.exists())

    def test_check_is_read_only_and_mute_and_quiet_still_apply(self):
        quiet = replace(self.settings, quiet_hours=(480, 481))
        self.local.now.return_value = NOW.replace(hour=7, minute=59, second=59)
        self.assertIsNone(run("login", quiet, check=True))
        self.local.now.return_value = NOW.replace(second=0)
        self.assertEqual(run("morning", quiet, check=True), "quiet-hours")
        self.assertEqual(run("morning", quiet), "quiet-hours")
        self.probe.assert_called_once()  # Only the eligible preflight reached the desktop seam.
        self.local.now.return_value = NOW.replace(minute=1, second=0)
        self.assertIsNone(run("login", quiet, check=True))
        self.assertFalse(self.state.exists())

        self.local.now.return_value = NOW
        self.state.mkdir()
        (self.state / "muted").touch()
        self.assertEqual(run("morning", self.settings, check=True), "muted")
        self.assertEqual(run("morning", self.settings), "muted")
        self.assertFalse((self.state / "history.json").exists())
        self.assertEqual(run("morning", quiet), "quiet-hours")
        self.report.assert_not_called()
        self.audio.assert_not_called()

    def test_desktop_rechecked_under_lock_and_before_playback(self):
        def synthesize(_text, _model, _fd, ready):
            self.assertTrue(ready())
            self.signal = Session("other")
            self.assertFalse(ready())

        self.audio.side_effect = synthesize
        self.assertEqual(run("morning", self.settings), "session-changed")
        self.signal = Session("fixture")
        self.assertEqual(run("morning", self.settings), "duplicate-or-cooldown")

    def test_cooldown_applies_across_slots(self):
        settings = replace(self.settings, cooldowns={"briefing": 60})
        self.assertIsNone(run("morning", settings))
        self.local.now.return_value = NOW.replace(hour=18, minute=30)
        self.assertEqual(run("evening", settings), "duplicate-or-cooldown")
        self.assertEqual(self.audio.call_count, 1)

    def test_busy_shared_lock_does_not_collect_or_reserve(self):
        self.state.mkdir()
        with (self.state / "speech.lock").open("wb") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.assertEqual(run("morning", self.settings), "speech-busy")
            self.assertEqual(run("login", self.settings), "speech-busy")
            self.assertFalse((self.state / "history.json").exists())
            self.report.assert_not_called()
        self.assertIsNone(run("morning", self.settings))

    def test_cli_unavailable_session_has_coarse_output_and_no_side_effects(self):
        output = io.StringIO()
        self.signal = "session-unavailable"
        with redirect_stdout(output):
            self.assertEqual(main(["--config", str(self.config), "scheduled", "login", "--check"]), 0)
            self.assertEqual(main(["--config", str(self.config), "scheduled", "morning"]), 0)
        self.assertEqual(output.getvalue(), "scheduled: suppressed: session-unavailable\n" * 2)
        self.assertFalse(self.state.exists())
        self.audio.assert_not_called()

    def test_gaming_blocks_login_and_timer_before_probe_and_off_keeps_other_gates(self):
        self.assertEqual(main(["gaming", "on"]), 0)
        self.assertEqual(run("login", self.settings, check=True), "gaming")
        self.assertEqual(run("morning", self.settings), "gaming")
        self.probe.assert_not_called()
        self.audio.assert_not_called()
        self.report.assert_not_called()
        self.assertFalse((self.state / "history.json").exists())
        self.assertEqual(main(["gaming", "off"]), 0)
        self.signal = "locked"
        self.assertEqual(run("morning", self.settings, check=True), "locked")
        self.signal = Session("fixture", BOOT - 1)
        self.assertIsNone(run("morning", self.settings, check=True))
        self.assertFalse((self.state / "speech.lock").exists())

    def test_gaming_rechecked_after_synthesis(self):
        def synthesize(_text, _model, _fd, ready):
            self.assertTrue(ready())
            self.assertEqual(main(["gaming", "on"]), 0)
            self.assertFalse(ready())

        self.audio.side_effect = synthesize
        self.assertEqual(run("morning", self.settings), "gaming")

    def test_cli_redacts_scheduled_config_error(self):
        self.config.write_text("[private-content")
        errors = io.StringIO()
        with redirect_stderr(errors):
            self.assertEqual(main(["--config", str(self.config), "scheduled", "login", "--check"]), 2)
        self.assertEqual(errors.getvalue(), "scheduled: suppressed: invalid-config\n")

    def test_master_disable_skips_slot_and_enable_does_not_catch_up(self):
        self.enterContext(patch("jarvis.speech.time.time", return_value=100_000))
        self.assertEqual(main(["disable"]), 0)
        self.assertEqual(run("morning", self.settings, check=True), "jarvis-disabled")
        self.assertEqual(run("morning", self.settings), "jarvis-disabled")
        self.probe.assert_not_called()
        self.report.assert_not_called()
        self.audio.assert_not_called()
        self.assertFalse((self.state / "history.json").exists())
        self.local.now.return_value = NOW.replace(minute=1, second=0)
        self.assertEqual(main(["enable"]), 0)
        self.assertEqual(run("morning", self.settings), "outside-slot-window")
        self.report.assert_not_called()
        self.audio.assert_not_called()
        self.local.now.return_value = NOW.replace(hour=18, minute=30, second=0)
        self.assertIsNone(run("evening", replace(self.settings, address="Captain Reyes")))
        self.assertEqual(self.audio.call_args.args[0], "Fake briefing, Captain Reyes.")


class IntegrationFilesTests(unittest.TestCase):
    def test_static_install_contract(self):
        root = Path(__file__).resolve().parents[1] / "integrations"
        timer = (root / "jarvis-briefing@.timer").read_text()
        self.assertIn("Persistent=false", timer)
        self.assertIn("WakeSystem=false", timer)
        self.assertNotIn("OnCalendar=", timer)  # Opt-in through instance drop-ins.
        for unit, trigger in (("jarvis-briefing@", "%i"), ("jarvis-login", "login")):
            service = (root / f"{unit}.service").read_text()
            self.assertIn("Type=oneshot", service)
            self.assertIn(f'ExecStart="%h/.local/bin/jarvis" scheduled {trigger}', service)
            self.assertNotIn("[Install]", service)
        login = (root / "jarvis-login.desktop").read_text()
        self.assertIn("Exec=/usr/bin/systemctl --user start --no-block jarvis-login.service", login)
