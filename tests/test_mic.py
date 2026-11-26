import io
import json
import os
import select
import signal
import subprocess
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from jarvis import cli, mic, speech
from jarvis.config import Settings


def node(key, name, **props):
    return {"type": "PipeWire:Interface:Node", "id": key,
            "info": {"props": {"node.name": name, **props}}}


def link(source):
    return {"type": "PipeWire:Interface:Link",
            "info": {"output-node-id": source, "input-node-id": 91}}


class MicTests(unittest.TestCase):
    def setUp(self):
        root = self.enterContext(TemporaryDirectory(dir=Path(__file__).parent))
        self.enterContext(patch.dict(os.environ, {"XDG_STATE_HOME": root}))
        self.usb = node(32, mic.USB_SOURCE, **{"media.class": "Audio/Source", "object.serial": 124})
        self.builtin = node(31, "builtin", **{"media.class": "Audio/Source", "object.serial": 123})
        self.enterContext(patch.object(mic, "is_disabled", return_value=False))
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        self.err = self.enterContext(redirect_stderr(io.StringIO()))
        self.children = []
        self.argv = []
        self.script = "import os, time; os.read(0, 1); os.write(1, b'\\x00\\x40' * 48000); time.sleep(10)"
        popen = subprocess.Popen

        def recorder(argv, **kwargs):
            self.argv.append(argv)
            kwargs["stdin"] = subprocess.PIPE
            process = popen([sys.executable, "-I", "-S", "-B", "-c", self.script], **kwargs)
            self.addCleanup(self._cleanup, process)
            self.children.append(process)
            return process

        self.enterContext(patch.object(mic.subprocess, "Popen", side_effect=recorder))
        discard = mic._discard_pending

        def release_after_discard(pipe):
            self.assertIsInstance(pipe, io.FileIO)
            self.assertFalse(os.get_blocking(pipe.fileno()))
            discard(pipe)
            self.assertFalse(os.get_blocking(pipe.fileno()))
            os.write(self.children[0].stdin.fileno(), b"\0")

        self.enterContext(patch.object(mic, "_discard_pending", side_effect=release_after_discard))

    @staticmethod
    def _cleanup(child):
        if child.poll() is None:
            child.kill()
            child.wait(timeout=2)

    def assert_reaped(self):
        self.assertEqual(len(self.children), 1)
        self.assertIsNotNone(self.children[0].returncode)
        self.assertTrue(self.children[0].stdout.closed)

    def route(self, sources, upstream):
        props = json.loads(self.argv[0][self.argv[0].index("--properties") + 1])
        return [*sources, node(91, props["node.name"]), *[link(key) for key in upstream]]

    def test_explicit_serial_no_fallback_and_report_after_cleanup(self):
        def graph(**kwargs):
            return self.route([self.usb, self.builtin], [32]) if self.argv else [self.usb, self.builtin]

        with patch.object(mic, "_graph", side_effect=graph):
            self.assertEqual(cli.main(["mic-check"]), 0)
        self.assert_reaped()
        argv = self.argv[0]
        self.assertIn("--raw", argv)
        self.assertEqual(argv[argv.index("--rate") + 1], "16000")
        self.assertEqual(argv[argv.index("--channels") + 1], "1")
        self.assertEqual(argv[argv.index("--format") + 1], "s16")
        self.assertEqual(argv[argv.index("--target") + 1], "124")
        props = json.loads(argv[argv.index("--properties") + 1])
        self.assertTrue(all(props[key] is True for key in
                            ("node.dont-fallback", "node.dont-reconnect", "node.dont-move")))
        self.assertIn("USB microphone available", self.out.getvalue())
        self.assertIn("3.00 seconds | RMS signal: 50.00%", self.out.getvalue())
        self.assertIn("recorder reaped; no audio file saved", self.out.getvalue())

    def test_disabled_absent_and_ambiguous_never_start_capture(self):
        with patch.object(mic, "_graph") as query, patch.object(mic, "is_disabled", return_value=True):
            self.assertEqual(mic.run(), 1)
        query.assert_not_called()
        for graph in ([self.builtin], [self.builtin, self.usb, self.usb]):
            with patch.object(mic, "_graph", return_value=graph):
                self.assertEqual(mic.run(), 1)
        self.assertEqual(self.argv, [])

    def test_capture_and_playback_share_the_same_nonblocking_lock(self):
        with speech.audio_lock() as fd:
            self.assertIsNotNone(fd)
            with self.assertRaisesRegex(mic.CaptureError, "audio is busy"):
                mic._capture((32, 124))
            self.assertEqual(self.argv, [])

        def recorder(source, fd, prompt):
            self.assertEqual(speech.speak("report", Settings(voice_enabled=True)), "speech-busy")
            return b"pcm"

        with patch.object(mic, "_record", side_effect=recorder):
            self.assertEqual(mic._capture((32, 124)), b"pcm")
        with speech.audio_lock() as fd:
            self.assertIsNotNone(fd)

    def test_mute_blocks_diagnostic_and_recorder_until_unmuted(self):
        speech.set_muted(True)
        with patch.object(mic, "_graph") as graph, patch.object(mic, "_record") as record:
            self.assertEqual(mic.run(), 1)
            with self.assertRaisesRegex(mic.CaptureError, r"Voice input disabled: JARVIS is muted\."):
                mic._capture((32, 124))
            graph.assert_not_called()
            record.assert_not_called()
            self.assertIn("Voice input disabled: JARVIS is muted.", self.err.getvalue())
            speech.set_muted(False)
            mic._capture((32, 124))
            record.assert_called_once()

    def test_builtin_link_rejected_and_reaped(self):
        with patch.object(mic, "_graph", side_effect=lambda **kwargs: self.route([self.usb, self.builtin], [31])
                          if self.argv else [self.usb, self.builtin]) as query:
            self.assertEqual(mic.run(), 1)
        self.assertEqual(query.call_count, 2)
        self.assert_reaped()
        self.assertIn("not exclusively the USB microphone", self.err.getvalue())
        self.assertNotIn("Recorded:", self.out.getvalue())

    def test_reconnected_device_is_not_accepted_mid_capture(self):
        replacement = node(33, mic.USB_SOURCE, **{"media.class": "Audio/Source", "object.serial": 125})
        graphs = iter((lambda: [self.usb], lambda: self.route([self.usb], [32]),
                       lambda: self.route([replacement], [33])))
        with patch.object(mic, "_graph", side_effect=lambda **kwargs: next(graphs)()):
            self.assertEqual(mic.run(), 1)
        self.assert_reaped()
        self.assertIn("disconnected or changed", self.err.getvalue())
        self.assertNotIn("Recorded:", self.out.getvalue())

    def test_timeout_reaps_recorder(self):
        self.script = "import os, time; os.read(0, 1); time.sleep(10)"
        with patch.object(mic, "_graph", side_effect=lambda **kwargs: self.route([self.usb], [32])
                          if self.argv else [self.usb]), patch.object(mic, "_CAPTURE_TIMEOUT", 0.05):
            self.assertEqual(mic.run(), 1)
        self.assert_reaped()
        self.assertIn("timed out", self.err.getvalue())

    def test_pcm_read_handles_stale_readiness_and_short_reads(self):
        read, capture = os.read, mic._read_pcm
        attempts = 0

        def read_pcm(pipe):
            def short_read(fd, size):
                nonlocal attempts
                self.assertEqual(fd, pipe.fileno())
                self.assertFalse(os.get_blocking(fd))
                attempts += 1
                if attempts == 1:
                    raise BlockingIOError
                return read(fd, min(size, 4096))

            with patch.object(mic.os, "read", side_effect=short_read):
                return capture(pipe)

        with patch.object(mic, "_graph", side_effect=lambda **kwargs: self.route([self.usb], [32])
                          if self.argv else [self.usb]), patch.object(mic, "_read_pcm", side_effect=read_pcm):
            self.assertEqual(mic.run(), 0)
        self.assertGreaterEqual(attempts, 25)
        self.assertIn("3.00 seconds | RMS signal: 50.00%", self.out.getvalue())
        self.assert_reaped()

    def test_incomplete_pcm_times_out_and_reports_byte_count(self):
        self.script = self.script.replace("* 48000", "* 16")
        with patch.object(mic, "_graph", side_effect=lambda **kwargs: self.route([self.usb], [32])
                          if self.argv else [self.usb]), patch.object(mic, "_CAPTURE_TIMEOUT", 0.5):
            self.assertEqual(mic.run(), 1)
        self.assertIn("timed out; received 32/96000 PCM bytes", self.err.getvalue())
        self.assertNotIn("Recorded:", self.out.getvalue())
        self.assert_reaped()

    def test_keyboard_cancellation_reaps_recorder(self):
        def interrupt(*args):
            os.kill(os.getpid(), signal.SIGINT)

        with patch.object(mic, "_graph", side_effect=lambda **kwargs: self.route([self.usb], [32])
                          if self.argv else [self.usb]), \
                patch.object(mic, "_read_pcm", side_effect=interrupt):
            self.assertEqual(mic.run(), 130)
        self.assert_reaped()
        self.assertIn("cancelled", self.err.getvalue())

    def test_delayed_link_discards_startup_pcm(self):
        self.script = self.script.replace("os.read(0, 1);",
                                          "os.write(1, b'\\0' * 4096); os.read(0, 1);")

        def before_link():
            # Startup bytes are queued before either the recorder or link is visible.
            self.assertTrue(select.select([self.children[0].stdout], [], [], 1)[0])
            self.assertNotIn("Speak now", self.out.getvalue())
            return [self.usb]

        stages = iter((lambda: [self.usb], before_link, lambda: self.route([self.usb], []),
                       lambda: self.route([self.usb], [32]), lambda: self.route([self.usb], [32])))
        with patch.object(mic, "_graph", side_effect=lambda **kwargs: next(stages)()) as query:
            self.assertEqual(mic.run(), 0)
        self.assertEqual(query.call_count, 5)
        self.assertIn("3.00 seconds | RMS signal: 50.00%", self.out.getvalue())
        self.assert_reaped()

    def test_missing_link_never_opens_recording_window(self):
        with patch.object(mic, "_graph", side_effect=lambda **kwargs: self.route([self.usb], [])
                          if self.argv else [self.usb]) as query, \
                patch.object(mic, "_CONNECT_TIMEOUT", 0.13):
            self.assertEqual(mic.run(), 1)
        self.assertGreater(query.call_count, 2)
        for call in query.call_args_list[1:]:
            self.assertGreater(call.kwargs["timeout"], 0)
            self.assertLessEqual(call.kwargs["timeout"], 0.13)
        self.assertNotIn("Speak now", self.out.getvalue())
        self.assertIn("USB connection timed out", self.err.getvalue())
        self.assert_reaped()
