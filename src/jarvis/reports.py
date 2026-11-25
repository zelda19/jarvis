"""Generate structured reports without performing I/O."""

from dataclasses import dataclass
from datetime import timedelta

from .collectors import Snapshot


@dataclass(frozen=True)
class Report:
    title: str
    sections: tuple[tuple[str, tuple[str, ...]], ...]
    speech_text: str


def _warnings(snapshot: Snapshot) -> tuple[tuple[str, str], ...]:
    warnings = []
    temperature = snapshot.cpu_temperature
    if temperature and temperature.high is not None and temperature.celsius >= temperature.high:
        warnings.append((
            f"CPU temperature reached the sensor's high limit ({temperature.high:g} °C).",
            "The CPU reached its temperature limit.",
        ))
    if snapshot.storage_free_bytes == 0:
        warnings.append(("No free storage on /.", "The system drive is out of free space."))
    if snapshot.local_network is False:
        warnings.append((
            "No active non-loopback interface with an IP address.",
            "There's no active local network interface with an IP address.",
        ))
    return tuple(warnings)


def _readings(snapshot: Snapshot) -> tuple[tuple[str, str | None], ...]:
    cpu, temp, ram = snapshot.cpu_percent, snapshot.cpu_temperature, snapshot.memory_percent
    battery, free, uptime = snapshot.battery_percent, snapshot.storage_free_bytes, snapshot.uptime_seconds
    network = {True: "Interface up with an IP address", False: "No active interface with an IP address"}
    return (
        ("CPU usage", None if cpu is None else f"{cpu:g}%"),
        ("CPU temperature", None if temp is None else f"{temp.celsius:g} °C"),
        ("Memory usage", None if ram is None else f"{ram:g}%"),
        ("Battery", None if battery is None else f"{battery:.1f}%"),
        ("Battery charging state", snapshot.battery_status),
        ("Free storage on /", None if free is None else f"{free / 1024**3:.2f} GiB"),
        ("Uptime", None if uptime is None else str(timedelta(seconds=uptime))),
        ("Local network", None if snapshot.local_network is None else network[snapshot.local_network]),
    )


def build_report(command: str, snapshot: Snapshot) -> Report:
    """Build a status, health or briefing report from the same measurements."""
    readings = _readings(snapshot)
    unavailable = tuple(name for name, value in readings if value is None)
    all_missing = len(unavailable) == len(readings)
    missing = ""
    if unavailable:
        missing = "One reading was unavailable." if len(unavailable) == 1 else "Some readings were unavailable."
    battery = snapshot.battery_percent
    charge = "" if battery is None else f"Battery is at {battery:.1f} percent."
    metrics = ("System readings", tuple(f"{name}: {value or 'Unavailable'}" for name, value in readings))
    if command == "status":
        if all_missing:
            return Report("System status", (metrics,), "No system readings were available.")
        cpu, memory = snapshot.cpu_percent, snapshot.memory_percent
        highlights = (
            "" if cpu is None else f"CPU usage is at {cpu:g} percent.",
            "" if memory is None else f"Memory usage is at {memory:g} percent.",
            charge,
        )
        summary = " ".join(filter(None, highlights)) or "See the report for the available readings."
        return Report("System status", (metrics,), f"{summary} {missing}".strip())

    warnings = _warnings(snapshot)
    no_warnings = (
        "Warnings could not be checked because no system readings were available."
        if all_missing else "No warnings detected in available readings."
    )
    spoken_health = tuple(spoken for _, spoken in warnings) or (
        no_warnings if all_missing else "No warnings in the available readings.",
    )
    if missing and not all_missing:
        spoken_health += (missing,)
    sections = (
        ("Warnings", tuple(text for text, _ in warnings) or (no_warnings,)),
        ("Unavailable readings", unavailable or ("None",)),
    )
    if command == "health":
        return Report("System health", sections, " ".join(spoken_health))
    if command == "briefing":
        now = snapshot.timestamp
        greeting = "Good morning" if now.hour < 12 else "Good afternoon" if now.hour < 18 else "Good evening"
        opening = ("Local time", (f"{greeting}.", now.strftime("%A, %d %B %Y, %H:%M %Z").strip()))
        minutes = f" {now.minute:02}" if now.minute else ""
        local_time = f"It's {now.hour % 12 or 12}{minutes} {'AM' if now.hour < 12 else 'PM'}."
        speech = " ".join(filter(None, (f"{greeting}.", local_time, *spoken_health, charge)))
        return Report("Daily briefing", (opening, *sections, metrics), speech)
    raise ValueError(f"Unsupported command: {command}")
