"""One-shot graphical login and calendar briefing policy."""

import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from .config import Settings
from .speech import Announcement, _muted, _state_dir, policy_reason, speak
from .voice import VoiceError

SLOTS = ("morning", "evening")
WINDOW = 60
NEAR = 300
FRESH_NS = 5_000_000_000
LOGIN_NS = 60_000_000_000


@dataclass(frozen=True)
class Desktop:
    """A complete observation of the active local graphical session."""

    observed_ns: int
    gaming: bool
    fullscreen: bool
    locked: bool
    login_ns: int | None = None


def _desktop(settings: Settings) -> Desktop | str:
    from .desktop import desktop_reason

    return desktop_reason(settings)


def _boot_ns() -> int:
    return time.clock_gettime_ns(time.CLOCK_BOOTTIME)


def _boot_id() -> str:
    return Path("/proc/sys/kernel/random/boot_id").read_text().strip()


def _slot(trigger: str, settings: Settings, now: datetime) -> str | None:
    candidates = []
    for name in SLOTS if trigger == "login" else (trigger,):
        setting = getattr(settings, name)
        if setting is None:
            continue
        hour, minute = map(int, setting.split(":"))
        today = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        for day in (-1, 0, 1) if trigger == "login" else (0,):
            when = today + timedelta(days=day)
            age = (now - when).total_seconds()
            if (abs(age) <= NEAR if trigger == "login" else 0 <= age < WINDOW):
                candidates.append((abs(age), f"slot:{when:%Y%m%d}:{name}"))
    return min(candidates)[1] if candidates else None


def _briefing() -> str:
    try:
        from .app import run_report
    except ModuleNotFoundError as exc:
        if exc.name != "psutil":
            raise
        raise VoiceError("briefing dependency unavailable") from exc
    return run_report("briefing").speech_text


def run(trigger: str, settings: Settings, *, check: bool = False) -> str | None:
    """Return a fixed suppression code or None; check mode never writes or speaks."""
    if trigger == "login":
        if not settings.login_greeting:
            return "login-disabled"
    elif getattr(settings, trigger) is None:
        return "slot-disabled"
    reason = policy_reason(settings)
    if reason:
        return reason
    started = _boot_ns()
    slot_key = _slot(trigger, settings, datetime.now())
    if trigger != "login" and slot_key is None:
        return "outside-slot-window"
    login_ns = None

    def eligible() -> str | None:
        nonlocal login_ns
        signal = _desktop(settings)
        now = _boot_ns()
        if not 0 <= now - started < WINDOW * 1_000_000_000:
            return "trigger-expired"
        if _slot(trigger, settings, datetime.now()) != slot_key:
            return "slot-changed"
        if not isinstance(signal, Desktop):
            return signal if isinstance(signal, str) and signal else "session-unavailable"
        if type(signal.observed_ns) is not int or not 0 <= now - signal.observed_ns < FRESH_NS:
            return "session-stale"
        flags = (("locked", signal.locked), ("fullscreen", signal.fullscreen), ("gaming", signal.gaming))
        if any(type(value) is not bool for _, value in flags):
            return "session-incomplete"
        for name, busy in flags:
            if busy:
                return name
        if trigger == "login":
            if type(signal.login_ns) is not int or not 0 <= now - signal.login_ns < LOGIN_NS:
                return "login-not-fresh"
            if login_ns is not None and login_ns != signal.login_ns:
                return "session-changed"
            login_ns = signal.login_ns
        return None

    reason = eligible()
    if reason:
        return reason
    if check:
        return "muted" if _muted(_state_dir() / "muted") else None
    # Use a kernel boot identity only for unscheduled login IDs, never for logs.
    key = slot_key or f"login:{_boot_id()}:{login_ns}"
    text = "Welcome back." if trigger == "login" else _briefing
    return speak(text, settings, Announcement("briefing", key, eligible))
