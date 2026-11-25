"""One-shot graphical login and calendar briefing policy."""

import time
from datetime import datetime, timedelta
from pathlib import Path

from .config import Settings
from .desktop import Session, check as _desktop
from .personality import addressed_summary
from .speech import Announcement, automatic_marker_reason, policy_reason, speak
from .voice import VoiceError

SLOTS = ("morning", "evening")
WINDOW = 60
NEAR = 300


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
    reason = automatic_marker_reason()
    if reason:
        return reason
    session = None

    def eligible() -> str | None:
        nonlocal session
        signal = _desktop(login=trigger == "login")
        now = _boot_ns()
        if not 0 <= now - started < WINDOW * 1_000_000_000:
            return "trigger-expired"
        if _slot(trigger, settings, datetime.now()) != slot_key:
            return "slot-changed"
        if isinstance(signal, str):
            return signal
        if session is not None and signal != session:
            return "session-changed"
        session = signal
        return None

    reason = eligible()
    if reason:
        return reason
    if check:
        return automatic_marker_reason()
    # Use a kernel boot identity only for unscheduled login IDs, never for logs.
    key = slot_key or f"login:{_boot_id()}:{session.login_ns}"
    text = "Welcome back." if trigger == "login" else lambda: addressed_summary(_briefing(), settings.address)
    return speak(text, settings, Announcement("briefing", key, eligible))
