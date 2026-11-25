"""Coordinate a single collection and report."""

from datetime import datetime

from .collectors import Snapshot, collect_snapshot
from .reports import Report, build_report


def run_report(command: str) -> Report:
    """Read local time once; collect one snapshot only for system readings."""
    now = datetime.now().astimezone()
    return build_report(command, Snapshot(now) if command == "time" else collect_snapshot(now))
