"""On-demand speech admission and shared per-user state."""

import fcntl
import json
import os
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import voice
from .config import HISTORY_SECONDS, KIND_PATTERN, Settings

EVENT_PATTERN = r"[A-Za-z0-9_.:-]{1,128}"
_CAPACITY = 128
_FRESH_NS = 5_000_000_000


@dataclass(frozen=True)
class Announcement:
    kind: str
    event_id: str
    session: str | Callable[[], str | None]


def _state_dir() -> Path:
    xdg = Path(os.environ.get("XDG_STATE_HOME") or ".")
    return (xdg if xdg.is_absolute() else Path.home() / ".local/state") / "jarvis"


def _prepare_state() -> Path:
    root = _state_dir()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = root.lstat()
    if not root.is_dir() or root.is_symlink() or info.st_uid != os.getuid() or info.st_mode & 0o022:
        raise OSError(f"unsafe speech state directory: {root}")
    return root


def set_muted(muted: bool) -> None:
    """Change the speech override without writing config or interrupting playback."""
    marker = _prepare_state() / "muted"
    if muted:
        try:
            marker.touch(mode=0o600, exist_ok=False)
        except FileExistsError:
            pass
    else:
        marker.unlink(missing_ok=True)


def _muted(marker: Path) -> bool:
    try:
        marker.lstat()
    except FileNotFoundError:
        return False
    return True


def _session_clear(raw: str) -> bool:
    if len(raw) > 512:
        return False
    try:
        signal = json.loads(raw, object_pairs_hook=_unique_object)
    except (ValueError, RecursionError):
        return False
    if not isinstance(signal, dict) or signal.keys() != {"observed_ns", "gaming", "fullscreen", "locked"}:
        return False
    stamp = signal["observed_ns"]
    return (
        type(stamp) is int
        and all(signal[key] is False for key in ("gaming", "fullscreen", "locked"))
        and 0 <= time.clock_gettime_ns(time.CLOCK_BOOTTIME) - stamp < _FRESH_NS
    )


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate signal keys")
    return result


def _quiet(settings: Settings) -> bool:
    if settings.quiet_hours is None:
        return False
    start, end = settings.quiet_hours
    local = datetime.now()
    minute = local.hour * 60 + local.minute
    return start <= minute < end if start < end else minute >= start or minute < end


def _reserve(root: Path, settings: Settings, event: Announcement) -> str | None:
    path = root / "history.json"
    now = int(time.time())
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as file:
            raw = file.read(32769)
        if len(raw) > 32768:
            raise ValueError("history too large")
        history = json.loads(raw)
    except FileNotFoundError:
        history = []
    except (ValueError, RecursionError) as exc:
        raise OSError("invalid announcement history") from exc
    if not isinstance(history, list) or len(history) > _CAPACITY or any(
        not isinstance(row, list) or len(row) != 3
        or not isinstance(row[0], str) or not re.fullmatch(KIND_PATTERN, row[0])
        or not isinstance(row[1], str) or not re.fullmatch(EVENT_PATTERN, row[1])
        or type(row[2]) is not int or row[2] < 0
        for row in history
    ):
        raise OSError("invalid announcement history")
    history = [row for row in history if now - row[2] < HISTORY_SECONDS]
    if len(history) >= _CAPACITY:
        return "history-full"
    if any(
        kind == event.kind and (key == event.event_id or now - stamp < settings.cooldowns.get(kind, 60))
        for kind, key, stamp in history
    ):
        return "duplicate-or-cooldown"
    history.append([event.kind, event.event_id, now])
    # A killed writer must not erase the last committed history or change the lock inode.
    staging = root / "history.next"
    fd = os.open(staging, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as file:
        json.dump(history, file, separators=(",", ":"))
    staging.replace(path)
    return None


def policy_reason(settings: Settings) -> str | None:
    """Return the shared automatic opt-in/time suppression reason, if any."""
    if not settings.voice_enabled:
        return "voice-disabled"
    if not settings.announcements_enabled:
        return "announcements-disabled"
    return "quiet-hours" if _quiet(settings) else None


def speak(text: str | Callable[[], str], settings: Settings, event: Announcement | None = None) -> str | None:
    """Try speech once, under the shared lock; return a coarse suppression code."""
    def eligibility() -> str | None:
        if event is None:
            return None if settings.voice_enabled else "voice-disabled"
        reason = policy_reason(settings)
        if reason:
            return reason
        if callable(event.session):
            return event.session()
        return None if _session_clear(event.session) else "session-not-clear"

    reason = eligibility()
    if reason:
        return reason
    try:
        root = _prepare_state()
        marker = root / "muted"

        def ready() -> bool:
            nonlocal reason
            reason = "muted" if _muted(marker) else eligibility()
            return reason is None

        fd = os.open(root / "speech.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return "speech-busy"
            if not ready():
                return reason
            if event is not None:
                reason = _reserve(root, settings, event)
                if reason:
                    return reason
            voice.speak(text() if callable(text) else text, settings.piper_model, fd, ready)
            return reason
        finally:
            os.close(fd)
    except OSError as exc:
        raise voice.VoiceError(f"speech state: {exc}") from exc
