import fcntl
import os
import pty
import select
import signal
import struct
import subprocess
import sys
import termios
import time
import unittest
from unittest.mock import patch

from jarvis.ask import AskError
from jarvis.flight_events import ModelRequest, terminal_events


_SCREEN = r'''
import curses, subprocess, sys
from unittest.mock import patch
from jarvis.flight_events import ModelRequest, terminal_events
from jarvis.ask import AskError

def spawn(argv, **kwargs):
    return subprocess.Popen([*argv[:2], "-c", """
import sys, time
if sys.argv[1] == "stall":
    time.sleep(30)
import runpy
from jarvis import ask
ask.ask = lambda *args, **kwargs: "synthetic reply"
runpy.run_module("jarvis.flight_events", run_name="__main__")
""", mode], pipesize=4096, **kwargs)

def screen(window):
    def show(text):
        window.erase()
        window.addstr(0, 0, text)
        window.refresh()

    with terminal_events(window, sys.stdin.fileno()) as wait:
        with patch("jarvis.flight_events.Popen", side_effect=spawn):
            global mode
            mode = "stall"
            job = ModelRequest("a" * 8192, 10, memory=True)
            try:
                show("WAITING")
                while True:
                    try:
                        event = wait(job)
                    except AskError:
                        job.close()
                        job = None
                        show("TIMED OUT")
                        continue
                    if event == curses.KEY_RESIZE:
                        rows, columns = window.getmaxyx()
                        show(f"RESIZED {rows}x{columns}")
                    elif event == "x":
                        show("KEY ACCEPTED")
                    elif event == "c" and job:
                        job.close()
                        job = None
                        show("CANCELLED")
                    elif event == "s" and not job:
                        mode = "reply"
                        job = ModelRequest("request", 4)
                    elif event == "t" and not job:
                        mode = "stall"
                        job = ModelRequest("a" * 8192, .2, memory=True)
                    elif isinstance(event, tuple):
                        show(event[0])
                        job.close()
                        job = None
                    elif event == "q":
                        return
            finally:
                if job:
                    job.close()

curses.wrapper(screen)
'''


class FlightEventsTests(unittest.TestCase):
    def test_expired_request_is_not_kept_alive_by_buffered_keys(self):
        from types import SimpleNamespace
        from unittest.mock import Mock

        window = Mock()
        window.get_wch.return_value = "x"
        with terminal_events(window, 0) as wait:
            with self.assertRaisesRegex(AskError, "timed out"):
                wait(SimpleNamespace(deadline=time.monotonic() - 1))

    def test_worker_returns_large_reply_in_chunks(self):
        def synthetic_worker(argv, **kwargs):
            return subprocess.Popen([*argv[:2], "-c", """
import runpy
from jarvis import ask
ask.ask = lambda question, timeout, memory=False: question + "é" * 10000
runpy.run_module("jarvis.flight_events", run_name="__main__")
"""], **kwargs)

        with patch("jarvis.flight_events.Popen", side_effect=synthetic_worker):
            job = ModelRequest("request ", 1)
        try:
            while (submission := job.submission_fd()) is not None:
                self.assertTrue(select.select([], [submission], [], 4)[1])
                job.submit_ready()
            while True:
                self.assertTrue(select.select([job], [], [], 4)[0])
                result = job.receive()
                if result is not None:
                    break
            self.assertEqual(result, "request " + "é" * 10000)
        finally:
            job.close()

    def test_stalled_request_does_not_block_keys_resize_or_cancel(self):
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 80, 0, 0))
        before = termios.tcgetattr(slave)
        with subprocess.Popen(
            [sys.executable, "-B", "-c", _SCREEN],
            stdin=slave, stdout=slave, stderr=slave,
            env={**os.environ, "TERM": "xterm"},
        ) as screen:
            def expect(text):
                output = bytearray()
                deadline = time.monotonic() + 4
                while text not in output:
                    ready, _, _ = select.select([master], [], [], max(0, deadline - time.monotonic()))
                    self.assertTrue(ready, output.decode(errors="replace"))
                    output.extend(os.read(master, 4096))

            try:
                expect(b"WAITING")
                os.write(master, b"x")
                expect(b"KEY ACCEPTED")
                fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 19, 61, 0, 0))
                screen.send_signal(signal.SIGWINCH)
                expect(b"RESIZED 19x61")
                os.write(master, b"c")
                expect(b"CANCELLED")
                os.write(master, b"t")
                expect(b"TIMED OUT")
                os.write(master, b"s")
                expect(b"synthetic reply")
                os.write(master, b"q")
                self.assertEqual(screen.wait(timeout=4), 0)
                self.assertEqual(termios.tcgetattr(slave), before)
            finally:
                if screen.poll() is None:
                    screen.kill()
