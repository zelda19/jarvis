"""Collect a single snapshot using read-only local system interfaces."""

import logging
import socket
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from ipaddress import ip_address
from math import isfinite
from pathlib import Path
from typing import TypeVar

import psutil

logger = logging.getLogger(__name__)
_POWER_SUPPLY = Path("/sys/class/power_supply")
T = TypeVar("T")


@dataclass(frozen=True)
class CpuTemperature:
    celsius: float
    high: float | None = None


@dataclass(frozen=True)
class Snapshot:
    timestamp: datetime
    cpu_percent: float | None = None
    cpu_temperature: CpuTemperature | None = None
    memory_percent: float | None = None
    battery_percent: float | None = None
    battery_status: str | None = None
    storage_free_bytes: int | None = None
    uptime_seconds: int | None = None
    local_network: bool | None = None


def _read(metric: str, reader: Callable[[], T | None]) -> T | None:
    try:
        return reader()
    except (OSError, ValueError, NotImplementedError, psutil.Error) as exc:
        logger.debug("%s unavailable: %s", metric, exc)
        return None


def _cpu_temperature() -> CpuTemperature | None:
    sensors = psutil.sensors_temperatures()
    # AMD die temperature takes precedence over the fan-control reading.
    for driver, label in (("k10temp", "Tdie"), ("k10temp", "Tctl"), ("coretemp", "Package id ")):
        readings = [
            sensor for sensor in sensors.get(driver, ())
            if (sensor.label.startswith(label) if driver == "coretemp" else sensor.label == label)
            and isfinite(sensor.current)
        ]
        if readings:
            hottest = max(readings, key=lambda sensor: sensor.current)
            high = hottest.high
            return CpuTemperature(hottest.current, high if high and isfinite(high) and high > 0 else None)
    return None


def _battery_percent() -> float | None:
    battery = psutil.sensors_battery()
    return battery.percent if battery is not None else None


def _battery_status() -> str | None:
    # shortcut: do not infer a combined state on multi-battery hosts.
    batteries = [
        supply for supply in _POWER_SUPPLY.iterdir()
        if (supply / "type").read_text().strip() == "Battery"
    ]
    if len(batteries) != 1:
        return None
    status = (batteries[0] / "status").read_text().strip()
    return status if status in {"Charging", "Discharging", "Full", "Not charging"} else None


def _uptime() -> int:
    # Linux uptime includes suspend and is unaffected by wall-clock changes.
    with Path("/proc/uptime").open() as uptime_file:
        return int(float(uptime_file.read().partition(" ")[0]))


def _local_network() -> bool:
    stats = psutil.net_if_stats()
    for name, addresses in psutil.net_if_addrs().items():
        if name == "lo" or name not in stats or not stats[name].isup:
            continue
        for address in addresses:
            if address.family in (socket.AF_INET, socket.AF_INET6):
                ip = ip_address(address.address.split("%", 1)[0])
                if not ip.is_loopback and not ip.is_unspecified:
                    return True
    return False


def collect_snapshot(timestamp: datetime) -> Snapshot:
    """Take one short CPU sample and collect the remaining readings once."""
    return Snapshot(
        timestamp=timestamp,
        cpu_percent=_read("CPU usage", lambda: psutil.cpu_percent(interval=0.1)),
        cpu_temperature=_read("CPU temperature", _cpu_temperature),
        memory_percent=_read("memory usage", lambda: psutil.virtual_memory().percent),
        battery_percent=_read("battery percentage", _battery_percent),
        battery_status=_read("battery status", _battery_status),
        storage_free_bytes=_read("root disk free", lambda: psutil.disk_usage("/").free),
        uptime_seconds=_read("uptime", _uptime),
        local_network=_read("local network", _local_network),
    )
