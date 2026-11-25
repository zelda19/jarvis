"""One-shot logind/Niri diagnostics and positive blockers, never an all-clear."""

import json
import os
import re
import socket
import struct
import subprocess
import time
from pathlib import Path

from .config import Settings

_PROC = Path("/proc")
_BUDGET_NS = 2_000_000_000
_MAX_REPLY = 65536


def _boot_ns() -> int:
    return time.clock_gettime_ns(time.CLOCK_BOOTTIME)


def _remaining(deadline: int) -> float:
    remaining = deadline - _boot_ns()
    if not 0 < remaining <= _BUDGET_NS:
        raise TimeoutError
    return remaining / 1_000_000_000


def _loginctl(deadline: int, *args: str) -> str:
    result = subprocess.run(
        ["/usr/bin/loginctl", "--no-pager", *args], check=True, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=_remaining(deadline),
        encoding="utf-8",
    )
    return result.stdout


def _session(uid: int, deadline: int) -> dict[str, str]:
    # User services need not inherit a terminal's XDG_SESSION_ID.
    session = _loginctl(deadline, "show-user", str(uid), "-p", "Display", "--value").strip()
    if not re.fullmatch(r"[A-Za-z0-9]{1,64}", session):
        raise ValueError
    required = {
        "Id": session, "User": str(uid), "Type": "wayland", "Class": "user",
        "Remote": "no", "Active": "yes", "State": "active", "Scope": f"session-{session}.scope",
    }
    properties = {**required, "Seat": "", "LockedHint": ""}
    lines = _loginctl(deadline, "show-session", session, *("-p" + key for key in properties)).splitlines()
    data = dict(line.split("=", 1) for line in lines)
    if (
        len(lines) != len(properties) or data.keys() != properties.keys()
        or any(data[key] != value for key, value in required.items())
        or not re.fullmatch(r"[A-Za-z0-9_-]+", data["Seat"])
        or data["LockedHint"] not in {"yes", "no"}
    ):
        raise ValueError
    return data


def _in_scope(pid: int, uid: int, scope: str) -> bool:
    prefix = f"0::/user.slice/user-{uid}.slice/{scope}"
    cgroup = (_PROC / str(pid) / "cgroup").read_text(encoding="utf-8").removesuffix("\n")
    return "\n" not in cgroup and (cgroup == prefix or cgroup.startswith(prefix + "/"))


def _unique_object(pairs: list) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


def _focused(client: socket.socket, deadline: int) -> dict | None:
    client.settimeout(_remaining(deadline))
    client.sendall(b'"FocusedWindow"\n')
    reply = bytearray()
    while len(reply) < _MAX_REPLY:
        client.settimeout(_remaining(deadline))
        chunk = client.recv(min(4096, _MAX_REPLY - len(reply)))
        if not chunk:
            break
        reply.extend(chunk)
        if b"\n" in chunk:
            if reply.count(b"\n") != 1 or not reply.endswith(b"\n"):
                raise ValueError
            message = json.loads(reply.decode("utf-8"), object_pairs_hook=_unique_object)
            if isinstance(message, dict) and set(message) == {"Ok"}:
                result = message["Ok"]
                if isinstance(result, dict) and set(result) == {"FocusedWindow"}:
                    window = result["FocusedWindow"]
                    if window is None or isinstance(window, dict):
                        return window
            break
    raise ValueError


def desktop_reason(settings: Settings) -> str:
    """Return a fixed blocker code; this check never reads or writes speech state."""
    path = os.environ.get("NIRI_SOCKET", "")
    if not os.path.isabs(path):
        return "niri-socket-unavailable"
    deadline = _boot_ns() + _BUDGET_NS
    uid = os.geteuid()
    try:
        session = _session(uid, deadline)
        if session["LockedHint"] == "yes":
            _remaining(deadline)
            return "locked"

        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(_remaining(deadline))
            client.connect(path)
            pid, peer_uid, _ = struct.unpack("3i", client.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
            scope = session["Scope"]
            if (
                peer_uid != uid or pid <= 0 or not _in_scope(pid, uid, scope)
                or (_PROC / str(pid) / "exe").readlink().name != "niri"
            ):
                return "niri-session-unbound"
            window = _focused(client, deadline)
            if window is None:
                return "niri-focus-unavailable"
            window_id, app_id, window_pid = window.get("id"), window.get("app_id"), window.get("pid")
            if (
                type(window_id) is not int or window_id <= 0
                or not isinstance(app_id, str) or not app_id.strip()
                or type(window_pid) is not int or not 0 < window_pid <= 2**31 - 1
            ):
                return "niri-focus-unavailable"
            gaming = app_id in settings.game_app_ids
            if not gaming and settings.game_process_names:
                process = _PROC / str(window_pid)
                if process.stat().st_uid != uid or not _in_scope(window_pid, uid, scope):
                    return "niri-focus-unavailable"
                gaming = (process / "comm").read_text(encoding="utf-8").removesuffix("\n") in settings.game_process_names

            # Reject session changes during IPC rather than relying on a prior snapshot.
            if _session(uid, deadline) != session or not _in_scope(pid, uid, scope):
                return "session-changed"
            _remaining(deadline)
            # shortcut: no qualified explicit fullscreen/lock/game all-clear; upgrade only with verified coverage.
            return "gaming" if gaming else "fullscreen-unavailable"
    except (TimeoutError, subprocess.TimeoutExpired):
        return "session-stale"
    except (OSError, ValueError, RecursionError, subprocess.CalledProcessError):
        return "session-unavailable"
