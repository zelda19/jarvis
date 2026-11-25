import fcntl
import io
import json
import os
import signal
import subprocess
import sys
import time
import unittest
from contextlib import redirect_stderr
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from jarvis.cli import main
from jarvis.config import Settings
from jarvis.speech import Announcement, speak

TESTS = Path(__file__).resolve().parent
BOOT_NS = 10_000_000_000


def session(stamp: int, **flags: object) -> str:
    return json.dumps({"observed_ns": stamp, "gaming": False, "fullscreen": False, "locked": False} | flags)


class PolicyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(TemporaryDirectory(dir=TESTS)))
        self.state = self.root / "state/jarvis"
        self.enterContext(patch.dict(os.environ, {
            "HOME": str(self.root / "home"), "XDG_STATE_HOME": str(self.state.parent),
            "XDG_CONFIG_HOME": str(self.root / "config"),
        }))
        self.audio = self.enterContext(patch("jarvis.speech.voice.speak"))
        self.clock = self.enterContext(patch("jarvis.speech.time.time", return_value=100_000))
        self.enterContext(patch("jarvis.speech.time.clock_gettime_ns", return_value=BOOT_NS))
        self.settings = Settings(voice_enabled=True, announcements_enabled=True, cooldowns={"briefing": 30})

    def auto(self, key: str = "a", kind: str = "briefing", signal: str | None = None) -> None:
        speak("Test", self.settings, Announcement(kind, key, session(BOOT_NS) if signal is None else signal))

    def test_requires_both_opt_ins_and_no_state_when_disabled(self) -> None:
        for settings in (Settings(), Settings(True), Settings(announcements_enabled=True)):
            speak("Test", settings, Announcement("briefing", "a", session(BOOT_NS)))
        self.audio.assert_not_called()
        self.assertFalse(self.state.exists())

    def test_session_suppresses_busy_unknown_incomplete_stale_and_future(self) -> None:
        bad = ["", "{", "[]", " " * 513, session(BOOT_NS + 1), session(BOOT_NS - 5_000_000_000)]
        bad += [session(BOOT_NS, **{flag: value})
                for flag in ("locked", "gaming", "fullscreen") for value in (True, None, 0, "false")]
        bad += [session(BOOT_NS).replace(', "locked": false', ""),
                session(BOOT_NS).replace('"locked": false', '"locked": true, "locked": false')]
        for signal in bad:
            with self.subTest(signal=signal):
                self.auto(signal=signal)
                self.audio.assert_not_called()
                self.assertFalse(self.state.exists())
        self.auto(signal=session(BOOT_NS - 4_999_999_999))
        self.audio.assert_called_once()

    def test_quiet_hours_are_local_with_inclusive_start_and_exclusive_end(self) -> None:
        for start, end, cases in (
            (22 * 60, 7 * 60, ((21, 59, False), (22, 0, True), (0, 0, True), (6, 59, True), (7, 0, False))),
            (8 * 60 + 30, 9 * 60, ((8, 29, False), (8, 30, True), (8, 59, True), (9, 0, False))),
        ):
            self.settings = Settings(True, None, True, (start, end))
            for hour, minute, quiet in cases:
                with self.subTest(start=start, hour=hour, minute=minute):
                    with patch("jarvis.speech.datetime") as local:
                        local.now.return_value = datetime(2026, 11, 25, hour, minute)
                        self.audio.reset_mock()
                        self.auto(key=f"{start}-{hour}-{minute}", kind=f"kind-{hour}-{minute}")
                        self.assertEqual(self.audio.call_count, int(not quiet))
                        speak("Manual", self.settings)
                        self.assertEqual(self.audio.call_count, int(not quiet) + 1)

    def test_dedup_cooldown_boundary_isolation_and_expiry(self) -> None:
        self.auto()
        self.clock.return_value += 29
        self.auto("b")
        self.auto(kind="health")
        self.assertEqual(self.audio.call_count, 2)
        self.clock.return_value += 1
        self.auto()
        self.auto("b")
        self.assertEqual(self.audio.call_count, 3)
        self.clock.return_value = 100_000 + 86400
        self.auto()
        self.assertEqual(self.audio.call_count, 4)

    def test_history_stays_bounded_without_evicting_unexpired_entries(self) -> None:
        self.settings = Settings(True, None, True, cooldowns={"briefing": 0})
        for key in range(130):
            self.auto(str(key))
        self.auto("0")
        self.assertEqual(self.audio.call_count, 128)
        self.assertEqual(len(json.loads((self.state / "history.json").read_text())), 128)
        self.clock.return_value += 86400
        self.auto("new")
        self.assertEqual(len(json.loads((self.state / "history.json").read_text())), 1)

    def test_corrupt_history_silences_automatic_but_not_manual(self) -> None:
        self.state.mkdir(parents=True)
        path = self.state / "history.json"
        path.write_text("invalid")
        errors = io.StringIO()
        config = self.root / "auto.toml"
        config.write_text("[voice]\nenabled = true\n[announcements]\nenabled = true\n")
        with redirect_stderr(errors):
            self.assertEqual(main(["--config", str(config), "announce", "briefing", "a", "Test",
                                   "--session-json", session(BOOT_NS)]), 0)
        self.assertIn("invalid announcement history", errors.getvalue())
        self.assertEqual(path.read_text(), "invalid")
        self.audio.assert_not_called()
        speak("Manual", self.settings)
        self.audio.assert_called_once()

    def test_mute_unmute_are_idempotent_persistent_and_do_not_touch_config(self) -> None:
        config = self.root / "bad.toml"
        config.write_text("[broken")
        for _ in range(2):
            self.assertEqual(main(["--config", str(config), "mute"]), 0)
        self.assertTrue((self.state / "muted").is_file())
        speak("Manual", self.settings)
        self.auto()
        self.audio.assert_not_called()
        self.assertFalse((self.state / "history.json").exists())
        for _ in range(2):
            self.assertEqual(main(["--config", str(config), "unmute"]), 0)
        self.assertEqual(config.read_text(), "[broken")
        self.auto()
        self.assertEqual(self.audio.call_count, 1)

    def test_state_home_fallback(self) -> None:
        for base in ("", "relative"):
            with patch.dict(os.environ, {"XDG_STATE_HOME": base}):
                self.assertEqual(main(["mute"]), 0)
                self.assertTrue((self.root / "home/.local/state/jarvis/muted").is_file())
                self.assertEqual(main(["unmute"]), 0)


# No actual synthesis, playback, desktop backend, or report collection.
FAKE_TOOL = '''
import os
import sys
import time
from pathlib import Path

name = Path(sys.argv[0]).name
with Path(os.environ["TRACE"]).open("a") as trace:
    trace.write(name + "\\n")
if name == os.environ.get("HOLD"):
    Path(os.environ["READY"]).write_text(str(os.getpid()))
    deadline = time.monotonic() + 10
    while not Path(os.environ["RELEASE"]).exists() and time.monotonic() < deadline:
        time.sleep(0.01)
'''

MANUAL = '''
from jarvis.cli import main, _speech
from jarvis import cli
def report(command, settings):
    print("Full manual report", flush=True)
    return _speech("Manual summary", settings)
cli._dispatch = report
raise SystemExit(main())
'''


class ProcessTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(TemporaryDirectory(dir=TESTS)))
        self.trace = self.root / "trace"
        self.config = self.root / "test.toml"
        self.config.write_text(
            '[voice]\nenabled = true\npiper_model = "fake.onnx"\n'
            '[announcements]\nenabled = true\n[announcements.cooldowns]\nbriefing = 0\n',
        )
        self.model = self.root / "fake.onnx"
        self.model.touch()
        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        for name in ("piper", "pw-play", "espeak-ng"):
            tool = bin_dir / name
            tool.write_text(f"#!{sys.executable} -BS\n{FAKE_TOOL}")
            tool.chmod(0o700)
        self.env = {
            "HOME": str(self.root / "home"), "XDG_CONFIG_HOME": str(self.root / "config"),
            "XDG_STATE_HOME": str(self.root / "state"), "TMPDIR": str(self.root),
            "PATH": str(bin_dir), "PYTHONPATH": str(TESTS.parent / "src"), "TRACE": str(self.trace),
        }

    def launch(self, key: str, *, manual: bool = False, hold: str = "") -> subprocess.Popen:
        args = ["status"] if manual else [
            "announce", "briefing", key, "Test",
            "--session-json", session(time.clock_gettime_ns(time.CLOCK_BOOTTIME)),
        ]
        runner = ["-c", MANUAL] if manual else ["-m", "jarvis.cli"]
        env = self.env | {"HOLD": hold, "READY": str(self.root / key), "RELEASE": str(self.root / f"{key}.go")}
        child = subprocess.Popen(
            [sys.executable, "-B", "-S", *runner, "--config", str(self.config), *args],
            cwd=self.root, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )

        def cleanup() -> None:
            (self.root / f"{key}.go").touch()
            if child.poll() is None:
                child.kill()
            child.communicate(timeout=5)

        self.addCleanup(cleanup)
        return child

    def wait_ready(self, key: str) -> None:
        deadline = time.monotonic() + 5
        marker = self.root / key
        while not marker.exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertTrue(marker.exists(), f"fake tool for {key} did not start")

    def complete(self, child: subprocess.Popen, code: int = 0) -> tuple[str, str]:
        output, errors = child.communicate(timeout=5)
        self.assertEqual(child.returncode, code, output + errors)
        return output, errors

    def test_manual_and_auto_share_lock_during_playback_and_busy_event_is_not_reserved(self) -> None:
        auto = self.launch("first", hold="pw-play")
        self.wait_ready("first")
        manual, _ = self.complete(self.launch("manual", manual=True))
        self.assertEqual(manual, "Full manual report\n")
        self.complete(self.launch("second"))
        self.assertEqual(self.trace.read_text().splitlines(), ["piper", "pw-play"])
        (self.root / "first.go").touch()
        self.complete(auto)
        self.complete(self.launch("first"))
        self.complete(self.launch("second"))
        self.assertEqual(self.trace.read_text().splitlines(), ["piper", "pw-play"] * 2)

    def test_ctrl_c_during_each_tool_stops_without_fallback_and_releases_lock(self) -> None:
        for tool, expected in (("piper", ["piper"]), ("pw-play", ["piper", "pw-play"]),
                               ("espeak-ng", ["espeak-ng"])):
            with self.subTest(tool=tool):
                self.trace.unlink(missing_ok=True)
                if tool == "espeak-ng":
                    self.model.unlink()
                child = self.launch(tool, manual=True, hold=tool)
                self.wait_ready(tool)
                child.send_signal(signal.SIGINT)
                output, errors = self.complete(child, 130)
                self.assertEqual(output, "Full manual report\n")
                self.assertIn("speech cancelled", errors)
                self.assertFalse(list(self.root.glob("jarvis-voice-*")))
                self.assertEqual(self.trace.read_text().splitlines(), expected)
                self.complete(self.launch(f"after-{tool}", manual=True))
                self.assertEqual(self.trace.read_text().splitlines(),
                                 expected + (["espeak-ng"] if tool == "espeak-ng" else ["piper", "pw-play"]))

    def test_killed_parent_cannot_release_lock_while_fallback_is_playing(self) -> None:
        self.model.unlink()
        child = self.launch("crash", hold="espeak-ng")
        self.wait_ready("crash")
        child.kill()  # Only the foreground fixture process, not its audio child.
        self.complete(child, -9)
        self.complete(self.launch("contender"))
        self.assertEqual(self.trace.read_text().splitlines(), ["espeak-ng"])
        (self.root / "crash.go").touch()
        # The fake tool exits when released; wait for the kernel to reclaim its fd.
        with (self.root / "state/jarvis/speech.lock").open("rb") as lock:
            deadline = time.monotonic() + 5
            while True:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise
                    time.sleep(0.01)
        self.complete(self.launch("crash"))
        self.assertEqual(self.trace.read_text().splitlines(), ["espeak-ng"])
        self.complete(self.launch("contender"))
        self.assertEqual(self.trace.read_text().splitlines(), ["espeak-ng"] * 2)
