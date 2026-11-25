"""Speak report summaries using local tools, with bounded wait times."""

import logging
import shutil
import signal
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory
from types import FrameType

logger = logging.getLogger(__name__)
_TIMEOUT_SECONDS = 60
_TOOL_ERRORS = (OSError, subprocess.SubprocessError)


class VoiceError(RuntimeError):
    """Neither offline speech route could complete."""


def _run(args: list[str], lock_fd: int, text: str | None = None) -> None:
    child = None
    interrupted = False
    waiting = False

    def cancel(_signum: int, _frame: FrameType | None) -> None:
        nonlocal interrupted
        already_interrupted = interrupted
        interrupted = True
        if waiting and not already_interrupted:
            raise KeyboardInterrupt

    # Defer SIGINT during spawn/reap, so repeated Ctrl+C cannot orphan the child.
    previous = signal.signal(signal.SIGINT, cancel)
    try:
        child = subprocess.Popen(
            args,
            stdin=subprocess.DEVNULL if text is None else subprocess.PIPE,
            encoding="utf-8",
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            pass_fds=(lock_fd,),
        )
        waiting = True
        if interrupted:
            raise KeyboardInterrupt
        child.communicate(text, timeout=_TIMEOUT_SECONDS)
        if child.returncode:
            raise subprocess.CalledProcessError(child.returncode, args)
    finally:
        waiting = False
        try:
            if child is not None:
                # communicate() may not have closed stdin on failure/interruption.
                try:
                    if child.poll() is None:
                        child.kill()
                    if child.stdin is not None:
                        child.stdin.close()
                finally:
                    child.wait()
        finally:
            signal.signal(signal.SIGINT, previous)
            if interrupted:
                raise KeyboardInterrupt


def _speak_with_piper(text: str, model: Path | None, lock_fd: int, ready: Callable[[], bool]) -> None:
    # Passing a local file rather than a voice name prevents model lookup by name.
    if model is None or not model.is_file():
        raise FileNotFoundError("Piper needs a configured local model file")
    # A console-script symlink starts the venv's Python without activating its PATH.
    piper = "piper"
    if sys.prefix != sys.base_prefix:
        piper = shutil.which(str(Path(sys.prefix) / "bin" / "piper")) or piper
    with TemporaryDirectory(prefix="jarvis-voice-") as directory:
        audio = str(Path(directory) / "briefing.wav")
        if not ready():
            return
        _run([piper, "--model", str(model.absolute()), "--output_file", audio], lock_fd, text)
        if ready():
            _run(["pw-play", audio], lock_fd)


def speak(text: str, model: Path | None, lock_fd: int, ready: Callable[[], bool]) -> None:
    """Try Piper then eSpeak NG under the caller's lock, rechecking before audio."""
    try:
        _speak_with_piper(text, model, lock_fd, ready)
        return
    except _TOOL_ERRORS as exc:
        piper_failure = str(exc)
        logger.debug("Piper playback failed: %s", exc)

    if not ready():
        return
    try:
        _run(["espeak-ng", "-v", "en-gb", "--stdin"], lock_fd, text)
    except _TOOL_ERRORS as exc:
        raise VoiceError(f"Piper: {piper_failure}; eSpeak NG: {exc}") from exc
