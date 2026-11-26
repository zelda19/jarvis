"""On-demand speech admission and shared per-user state."""

import fcntl
import json
import os
import re
import time
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import voice
from .config import HISTORY_SECONDS, KIND_PATTERN, Settings

EVENT_PATTERN = r"[A-Za-z0-9_.:-]{1,128}"
_CAPACITY = 128


@dataclass(frozen=True)
class Announcement:
    kind: str
    event_id: str
    session: Callable[[], str | None] | None = None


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


@contextmanager
def audio_lock():
    """Share nonblocking exclusion across recording and playback."""
    fd = os.open(_prepare_state() / "speech.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield None
        else:
            yield fd
    finally:
        os.close(fd)


def set_muted(muted: bool) -> None:
    """Change the speech override without writing config or interrupting playback."""
    _set_marker("muted", muted)


def set_gaming(enabled: bool) -> None:
    """Change the automatic-only gaming blocker without writing config."""
    _set_marker("gaming", enabled)


def set_disabled(disabled: bool) -> None:
    """Change only the master blocker; do not wait on or signal speech."""
    if disabled or is_disabled():
        _set_marker("disabled", disabled)


def _set_marker(name: str, enabled: bool) -> None:
    marker = _prepare_state() / name
    if enabled:
        try:
            marker.touch(mode=0o600, exist_ok=False)
        except FileExistsError:
            pass
    else:
        marker.unlink(missing_ok=True)


def _marked(marker: Path) -> bool:
    try:
        marker.lstat()
    except FileNotFoundError:
        return False
    return True


def is_disabled() -> bool:
    return _marked(_state_dir() / "disabled")


def is_muted() -> bool:
    return _marked(_state_dir() / "muted")


def is_gaming() -> bool:
    return _marked(_state_dir() / "gaming")


def automatic_marker_reason() -> str | None:
    """Read automatic blockers without creating state."""
    if is_disabled():
        return "jarvis-disabled"
    if is_muted():
        return "muted"
    return "gaming" if is_gaming() else None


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
    if is_disabled():
        return "jarvis-disabled"
    if not settings.voice_enabled:
        return "voice-disabled"
    if not settings.announcements_enabled:
        return "announcements-disabled"
    return "quiet-hours" if _quiet(settings) else None


def speak(text: str | Callable[[], str], settings: Settings, event: Announcement | None = None) -> str | None:
    """Try speech once, under the shared lock; return a coarse suppression code."""
    session_id = None

    def eligibility() -> str | None:
        nonlocal session_id
        if event is None:
            if not settings.voice_enabled:
                return "voice-disabled"
            return "jarvis-disabled" if is_disabled() else None
        reason = policy_reason(settings) or automatic_marker_reason()
        if reason:
            return reason
        if event.session is not None:
            return event.session()

        from .desktop import check

        session = check()
        if isinstance(session, str):
            return session
        if session_id is not None and session.id != session_id:
            return "session-changed"
        session_id = session.id
        return None

    try:
        reason = eligibility()
        if reason:
            return reason
        root = _state_dir()
        marker = root / "muted"

        def ready() -> bool:
            nonlocal reason
            reason = "muted" if event is None and _marked(marker) else eligibility()
            if reason is None and event is not None and is_disabled():
                reason = "jarvis-disabled"
            return reason is None

        with audio_lock() as fd:
            if fd is None:
                return "speech-busy"
            if not ready():
                return reason
            if event is not None:
                reason = _reserve(root, settings, event)
                if reason:
                    return reason
                if is_disabled():
                    return "jarvis-disabled"
            voice.speak(text() if callable(text) else text, settings.piper_model, fd, ready)
            return reason
    except OSError as exc:
        raise voice.VoiceError(f"speech state: {exc}") from exc
