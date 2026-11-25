"""Generate structured reports without performing I/O."""

from dataclasses import dataclass
from datetime import timedelta

from .collectors import Snapshot


@dataclass(frozen=True)
class Report:
    title: str
    sections: tuple[tuple[str, tuple[str, ...]], ...]

    def speech_text(self) -> str:
        """Read report content in display order as plain text, without terminal styling."""
        return "\n".join(f"{heading}.\n" + "\n".join(lines) for heading, lines in self.sections)


def _warnings(snapshot: Snapshot) -> tuple[str, ...]:
    warnings = []
    temperature = snapshot.cpu_temperature
    if temperature and temperature.high is not None and temperature.celsius >= temperature.high:
        warnings.append(f"CPU temperature reached the sensor's high limit ({temperature.high:g} °C).")
    if snapshot.storage_free_bytes == 0:
        warnings.append("No free storage on /.")
    if snapshot.local_network is False:
        warnings.append("No active non-loopback interface with an IP address.")
    return tuple(warnings) or ("No warnings detected in available readings.",)


def _readings(snapshot: Snapshot) -> tuple[tuple[str, str | None], ...]:
    cpu, temp, ram = snapshot.cpu_percent, snapshot.cpu_temperature, snapshot.memory_percent
    battery, free, uptime = snapshot.battery_percent, snapshot.storage_free_bytes, snapshot.uptime_seconds
    network = {True: "Interface up with an IP address", False: "No active interface with an IP address"}
    return (
        ("CPU usage", None if cpu is None else f"{cpu:g}%"),
        ("CPU temperature", None if temp is None else f"{temp.celsius:g} °C"),
        ("Memory usage", None if ram is None else f"{ram:g}%"),
        ("Battery", None if battery is None else f"{battery:g}%"),
        ("Battery charging state", snapshot.battery_status),
        ("Free storage on /", None if free is None else f"{free / 1024**3:.2f} GiB"),
        ("Uptime", None if uptime is None else str(timedelta(seconds=uptime))),
        ("Local network", None if snapshot.local_network is None else network[snapshot.local_network]),
    )


def build_report(command: str, snapshot: Snapshot) -> Report:
    """Build a status, health or briefing report from the same measurements."""
    readings = _readings(snapshot)
    metrics = ("System readings", tuple(f"{name}: {value or 'Unavailable'}" for name, value in readings))
    if command == "status":
        return Report("System status", (metrics,))

    unavailable = tuple(name for name, value in readings if value is None)
    sections = (
        ("Warnings", _warnings(snapshot)),
        ("Unavailable readings", unavailable or ("None",)),
    )
    if command == "health":
        return Report("System health", sections)
    if command == "briefing":
        now = snapshot.timestamp
        greeting = "Good morning" if now.hour < 12 else "Good afternoon" if now.hour < 18 else "Good evening"
        opening = ("Local time", (f"{greeting}.", now.strftime("%A, %d %B %Y, %H:%M %Z").strip()))
        return Report("Daily briefing", (opening, *sections, metrics))
    raise ValueError(f"Unsupported command: {command}")
