"""Bounded logind checks for the active local graphical session."""

import os
import re
import subprocess
import time
from dataclasses import dataclass

_BUDGET_NS = 2_000_000_000
_LOGIN_NS = 60_000_000_000
_LOGIN1 = "org.freedesktop.login1"


@dataclass(frozen=True)
class Session:
    id: str
    login_ns: int | None = None


def _boot_ns() -> int:
    return time.clock_gettime_ns(time.CLOCK_BOOTTIME)


def _remaining(deadline: int) -> float:
    remaining = deadline - _boot_ns()
    if not 0 < remaining <= _BUDGET_NS:
        raise TimeoutError
    return remaining / 1_000_000_000


def _query(deadline: int, *argv: str) -> str:
    result = subprocess.run(
        argv, check=True, stdin=subprocess.DEVNULL, env={"LC_ALL": "C"},
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=_remaining(deadline),
        encoding="utf-8",
    )
    return result.stdout


def _session(uid: int, deadline: int) -> dict[str, str]:
    # User services need not inherit a terminal's XDG_SESSION_ID.
    loginctl = ("/usr/bin/loginctl", "--no-pager")
    session = _query(deadline, *loginctl, "show-user", str(uid), "-p", "Display", "--value").strip()
    if not re.fullmatch(r"[A-Za-z0-9]{1,64}", session):
        raise ValueError
    required = {
        "Id": session, "User": str(uid), "Class": "user",
        "Remote": "no", "Active": "yes", "State": "active",
    }
    properties = (*required, "Type", "Seat", "LockedHint")
    lines = _query(deadline, *loginctl, "show-session", session, *("-p" + key for key in properties)).splitlines()
    data = dict(line.split("=", 1) for line in lines)
    if (
        len(lines) != len(properties) or data.keys() != set(properties)
        or any(data[key] != value for key, value in required.items())
        or data["Type"] not in {"wayland", "x11"}
        or not re.fullmatch(r"[A-Za-z0-9_-]+", data["Seat"])
        or data["LockedHint"] not in {"yes", "no"}
    ):
        raise ValueError
    return data


def _login_stamp(session: str, deadline: int) -> int | None:
    busctl = ("/usr/bin/busctl", "--system", "--no-pager")
    path = _query(deadline, *busctl, "call", _LOGIN1, "/org/freedesktop/login1",
                  f"{_LOGIN1}.Manager", "GetSession", "s", session).strip()
    match = re.fullmatch(r'o "(/org/freedesktop/login1/session/[A-Za-z0-9_]+)"', path)
    if match is None:
        return None
    props = (*busctl, "get-property", _LOGIN1, match[1], f"{_LOGIN1}.Session")
    stamps = []
    for name in ("TimestampMonotonic", "Timestamp"):
        value = _query(deadline, *props, name).strip()
        match = re.fullmatch(r"t ([0-9]{1,20})", value)
        if match is None or int(match[1]) == 0:
            return None
        stamps.append(int(match[1]) * 1000)
    monotonic, realtime = stamps
    # Monotonic alone omits suspend; realtime alone is vulnerable to clock changes.
    if 0 <= time.monotonic_ns() - monotonic < _LOGIN_NS and 0 <= time.time_ns() - realtime < _LOGIN_NS:
        return monotonic
    return None


def check(*, login: bool = False) -> Session | str:
    """Return an eligible session or a fixed failure reason; never touch speech state."""
    deadline = _boot_ns() + _BUDGET_NS
    uid = os.geteuid()
    try:
        session = _session(uid, deadline)
        _remaining(deadline)
        if session["LockedHint"] == "yes":
            return "locked"
        stamp = _login_stamp(session["Id"], deadline) if login else None
        _remaining(deadline)
        if login and stamp is None:
            return "login-not-fresh"
        return Session(session["Id"], stamp)
    except (TimeoutError, subprocess.TimeoutExpired):
        return "session-stale"
    except (OSError, ValueError, subprocess.CalledProcessError):
        return "session-unavailable"
