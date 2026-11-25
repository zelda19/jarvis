"""Speak briefing text using local tools, with bounded wait times."""

import logging
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

logger = logging.getLogger(__name__)
_TIMEOUT_SECONDS = 60
_TOOL_ERRORS = (OSError, subprocess.SubprocessError)


class VoiceError(RuntimeError):
    """Neither offline speech route could complete."""


def _run(args: list[str], text: str | None = None) -> None:
    subprocess.run(
        args,
        input=text,
        stdin=subprocess.DEVNULL if text is None else None,
        encoding="utf-8",
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=True,
        timeout=_TIMEOUT_SECONDS,
    )


def _speak_with_piper(text: str, model: Path | None) -> None:
    # Passing a local file rather than a voice name prevents model lookup by name.
    if model is None or not model.is_file():
        raise FileNotFoundError("Piper needs a configured local model file")
    with TemporaryDirectory(prefix="jarvis-voice-") as directory:
        audio = str(Path(directory) / "briefing.wav")
        _run(["piper", "--model", str(model.absolute()), "--output_file", audio], text)
        _run(["pw-play", audio])


def speak(text: str, model: Path | None) -> None:
    """Try local Piper playback, then British English eSpeak NG."""
    try:
        _speak_with_piper(text, model)
        return
    except _TOOL_ERRORS as exc:
        piper_failure = str(exc)
        logger.debug("Piper playback failed: %s", exc)

    try:
        _run(["espeak-ng", "-v", "en-gb", "--stdin"], text)
    except _TOOL_ERRORS as exc:
        raise VoiceError(f"Piper: {piper_failure}; eSpeak NG: {exc}") from exc
