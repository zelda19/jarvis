"""Wait for curses input, resize, or a request pipe without periodic polling."""

import curses
import json
import os
import select
import signal
import sys
import time
from contextlib import contextmanager
from subprocess import DEVNULL, PIPE, Popen

from .ask import AskError, MAX_MEMORY_BYTES, MAX_PROMPT_BYTES, MAX_RESPONSE_BYTES, ask


class ModelRequest:
    """One disposable model worker. The parent consumes its reply in ready chunks."""

    def __init__(self, question, timeout, *, memory=False):
        self.deadline = time.monotonic() + timeout
        limit = MAX_MEMORY_BYTES if memory else MAX_PROMPT_BYTES
        try:
            if len(question) > limit or len(question.encode("utf-8")) > limit:
                raise AskError(f"question exceeds {limit} UTF-8 bytes")
        except UnicodeEncodeError:
            raise AskError("question is not valid UTF-8 text") from None
        self._pending = memoryview(json.dumps([question, self.deadline, memory]).encode("ascii"))
        self._process = Popen(
            [sys.executable, "-B", "-m", __name__],
            stdin=PIPE, stdout=PIPE, stderr=DEVNULL, start_new_session=True,
        )
        self._reply = bytearray()
        try:
            os.set_blocking(self._process.stdin.fileno(), False)
        except BaseException:
            self.close()
            raise

    def fileno(self):
        return self._process.stdout.fileno()

    def submission_fd(self):
        return self._process.stdin.fileno() if self._pending else None

    def submit_ready(self):
        try:
            self._pending = self._pending[os.write(self.submission_fd(), self._pending):]
        except BlockingIOError:
            return
        except BrokenPipeError:
            self._pending = memoryview(b"")
        if not self._pending:
            self._process.stdin.close()

    def receive(self):
        """Read after readiness. Return None for a partial reply, or the final text."""
        chunk = os.read(self.fileno(), 8192)
        if chunk:
            self._reply.extend(chunk)
            if len(self._reply) > MAX_RESPONSE_BYTES * 3 + 64:
                raise AskError("model worker reply was too large")
            return None
        try:
            result = json.loads(self._reply)
        except ValueError:
            raise AskError("model worker exited without a valid reply") from None
        if not isinstance(result, list) or len(result) != 2 or type(result[0]) is not bool or not isinstance(result[1], str):
            raise AskError("model worker returned an invalid reply")
        if not result[0]:
            raise AskError(result[1])
        return result[1]

    def close(self):
        self._process.kill()
        self._process.wait()
        self._process.stdin.close()
        self._process.stdout.close()


def _model_worker():
    question, deadline, memory = json.load(sys.stdin)
    try:
        timeout = deadline - time.monotonic()
        if timeout <= 0:
            raise AskError("local model request timed out")
        result = [True, ask(question, timeout, memory=memory)]
    except AskError as exc:
        result = [False, str(exc)]
    # Keep escaped controls and lone surrogates safe across the worker pipe.
    print(json.dumps(result))


@contextmanager
def terminal_events(window, tty_fd):
    """Yield a wait function returning a key, KEY_RESIZE, or a model reply tuple."""
    reader, writer = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)

    def wake(_signum, _frame):
        try:
            os.write(writer, b"r")
        except BlockingIOError:
            pass  # A resize wakeup is already queued.

    previous = signal.signal(signal.SIGWINCH, wake)

    def wait(job=None):
        while True:
            if job and time.monotonic() >= job.deadline:
                raise AskError("local model request timed out")
            # Curses can already have keys buffered even when the tty isn't readable.
            try:
                return window.get_wch()
            except curses.error:
                pass
            watched = [tty_fd, reader]
            output = job.fileno() if job else None
            submission = job.submission_fd() if job else None
            timeout = max(0, job.deadline - time.monotonic()) if job else None
            if job:
                watched.append(output)
            ready, writable, _ = select.select(watched, [] if submission is None else [submission], [], timeout)
            if reader in ready:
                os.read(reader, 4096)
                columns, rows = os.get_terminal_size(tty_fd)
                if rows and columns and curses.is_term_resized(rows, columns):
                    curses.resizeterm(rows, columns)
                    return curses.KEY_RESIZE
            # Let queued cancellation reach the UI before a concurrent reply.
            if tty_fd in ready:
                continue
            if job and time.monotonic() >= job.deadline:
                raise AskError("local model request timed out")
            if writable:
                job.submit_ready()
            if output in ready and (result := job.receive()) is not None:
                return (result,)

    try:
        window.nodelay(True)
        yield wait
    finally:
        signal.signal(signal.SIGWINCH, previous)
        os.close(writer)
        os.close(reader)
        window.nodelay(False)


if __name__ == "__main__":
    _model_worker()
