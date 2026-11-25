"""Coordinate a single collection and report."""

from datetime import datetime

from .collectors import collect_snapshot
from .reports import Report, build_report


def run_report(command: str) -> Report:
    """Capture local time once and build a report from one snapshot."""
    return build_report(command, collect_snapshot(datetime.now().astimezone()))
