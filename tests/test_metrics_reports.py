import socket
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import mock_open, patch

import psutil

from jarvis.app import run_report
from jarvis.collectors import CpuTemperature, Snapshot, collect_snapshot
from jarvis.reports import build_report


NOW = datetime(2026, 11, 25, 9, 30, tzinfo=timezone.utc)


class CollectorTests(unittest.TestCase):
    def setUp(self) -> None:
        backend = patch("jarvis.collectors.psutil", wraps=psutil)
        self.psutil = backend.start()
        self.addCleanup(backend.stop)
        self.psutil.Error = psutil.Error
        self.psutil.cpu_percent.return_value = 0.0
        self.psutil.sensors_temperatures.return_value = {
            "amdgpu": [SimpleNamespace(label="edge", current=99.0, high=90.0)],
            "k10temp": [
                SimpleNamespace(label="Tctl", current=62.0, high=None),
                SimpleNamespace(label="Tdie", current=54.0, high=90.0),
            ],
        }
        self.psutil.virtual_memory.return_value = SimpleNamespace(percent=31.0)
        self.psutil.sensors_battery.return_value = SimpleNamespace(percent=76.0)
        self.psutil.disk_usage.return_value = SimpleNamespace(free=12 * 1024**3)
        self.psutil.net_if_stats.return_value = {"lo": SimpleNamespace(isup=True), "eth0": SimpleNamespace(isup=True)}
        self.psutil.net_if_addrs.return_value = {
            "lo": [SimpleNamespace(family=socket.AF_INET, address="127.0.0.1")],
            "eth0": [SimpleNamespace(family=socket.AF_INET6, address="fe80::1%eth0")],
        }

    def snapshot(self) -> Snapshot:
        supply = Path("/fake/BAT0")
        with (
            patch.object(Path, "iterdir", return_value=iter([supply])),
            patch.object(Path, "read_text", side_effect=["Battery\n", "Not charging\n"]),
            patch.object(Path, "open", mock_open(read_data="3601.25 9000.00\n")),
        ):
            return collect_snapshot(NOW)

    def test_collects_every_metric_in_one_snapshot(self) -> None:
        self.assertEqual(
            self.snapshot(),
            Snapshot(NOW, 0.0, CpuTemperature(54.0, 90.0), 31.0, 76.0, "Not charging", 12 * 1024**3, 3601, True),
        )
        self.psutil.cpu_percent.assert_called_once_with(interval=0.1)
        self.psutil.disk_usage.assert_called_once_with("/")

    def test_failed_readings_do_not_replace_other_data(self) -> None:
        self.psutil.cpu_percent.side_effect = PermissionError
        self.psutil.sensors_temperatures.return_value.pop("k10temp")
        self.psutil.sensors_battery.return_value = None
        self.psutil.net_if_stats.side_effect = OSError
        snapshot = self.snapshot()
        self.assertIsNone(snapshot.cpu_percent)
        self.assertIsNone(snapshot.cpu_temperature)
        self.assertIsNone(snapshot.battery_percent)
        self.assertIsNone(snapshot.local_network)
        self.assertEqual(snapshot.memory_percent, 31.0)

    def test_loopback_only_is_verified_no_local_interface(self) -> None:
        self.psutil.net_if_stats.return_value.pop("eth0")
        self.assertIs(self.snapshot().local_network, False)


class ReportTests(unittest.TestCase):
    def test_each_command_takes_one_snapshot(self) -> None:
        for command, title in (
            ("status", "System status"), ("health", "System health"), ("briefing", "Daily briefing")
        ):
            with self.subTest(command=command), patch("jarvis.app.collect_snapshot", return_value=Snapshot(NOW)) as collect:
                self.assertEqual(run_report(command).title, title)
                collect.assert_called_once()

    def test_status_shows_all_metrics_and_preserves_zero(self) -> None:
        report = build_report("status", Snapshot(NOW, cpu_percent=0.0, uptime_seconds=3601))
        self.assertEqual(
            dict(report.sections)["System readings"],
            (
                "CPU usage: 0%", "CPU temperature: Unavailable", "Memory usage: Unavailable",
                "Battery: Unavailable", "Battery charging state: Unavailable",
                "Free storage on /: Unavailable", "Uptime: 1:00:01", "Local network: Unavailable",
            ),
        )

    def test_health_warns_only_from_verified_readings(self) -> None:
        readings = Snapshot(NOW, cpu_temperature=CpuTemperature(90.0, 90.0), storage_free_bytes=0, local_network=False)
        sections = dict(build_report("health", readings).sections)
        self.assertEqual(
            sections["Warnings"],
            ("CPU temperature reached the sensor's high limit (90 °C).", "No free storage on /.",
             "No active non-loopback interface with an IP address."),
        )
        unknown = dict(build_report("health", Snapshot(NOW)).sections)
        self.assertEqual(
            unknown["Warnings"], ("Warnings could not be checked because no system readings were available.",)
        )
        self.assertIn("Local network", unknown["Unavailable readings"])

    def test_briefing_has_local_time_greeting_status_and_warnings(self) -> None:
        for hour, greeting in ((9, "Good morning"), (12, "Good afternoon"), (18, "Good evening")):
            with self.subTest(hour=hour):
                snapshot = Snapshot(NOW.replace(hour=hour), storage_free_bytes=0)
                sections = dict(build_report("briefing", snapshot).sections)
                self.assertEqual(sections["Local time"][0], f"{greeting}.")
                self.assertIn(f"25 November 2026, {hour:02}:30 UTC", sections["Local time"][1])
                self.assertIn("No free storage on /.", sections["Warnings"])
                self.assertIn("Free storage on /: 0.00 GiB", sections["System readings"])

    def test_status_and_briefing_say_rounded_battery_instead_of_display_format(self) -> None:
        for battery, value in ((72.36, "72.4"), (0, "0.0"), (None, None)):
            snapshot = Snapshot(NOW, cpu_percent=0, battery_percent=battery, storage_free_bytes=0)
            for command in ("status", "briefing"):
                with self.subTest(command=command, battery=battery):
                    report = build_report(command, snapshot)
                    speech = report.speech_text
                    status = "CPU usage is at 0 percent."
                    briefing = "Good morning. It's 9 30 AM. The system drive is out of free space."
                    self.assertTrue(speech.startswith(status if command == "status" else briefing))
                    self.assertIn("Some readings were unavailable.", speech)
                    self.assertNotRegex(speech, r"System readings|Warnings|Local time|%|GiB|/|\n")
                    self.assertLessEqual(speech.count("free space"), 1)
                    if value is None:
                        self.assertIn("Battery: Unavailable", dict(report.sections)["System readings"])
                        self.assertNotIn("Battery is at", speech)
                    else:
                        self.assertIn(f"Battery: {value}%", dict(report.sections)["System readings"])
                        self.assertEqual(speech.count(f"Battery is at {value} percent."), 1)

    def test_health_speech_qualifies_no_warnings_and_summarizes_verified_warnings(self) -> None:
        full = Snapshot(NOW, 0, CpuTemperature(45, 90), 0, 0, "Discharging", 1024**3, 0, True)
        self.assertEqual(build_report("health", full).speech_text, "No warnings in the available readings.")
        partial = Snapshot(NOW, storage_free_bytes=1024**3)
        self.assertEqual(
            build_report("health", partial).speech_text,
            "No warnings in the available readings. Some readings were unavailable.",
        )
        warning = Snapshot(NOW, cpu_temperature=CpuTemperature(90, 90), storage_free_bytes=0, local_network=False)
        self.assertEqual(
            build_report("health", warning).speech_text,
            "The CPU reached its temperature limit. The system drive is out of free space. "
            "There's no active local network interface with an IP address. Some readings were unavailable.",
        )

    def test_all_missing_speech_does_not_confirm_health_or_report_zero(self) -> None:
        for command in ("status", "health", "briefing"):
            with self.subTest(command=command):
                speech = build_report(command, Snapshot(NOW)).speech_text
                self.assertIn("no system readings were available", speech.lower())
                self.assertNotIn("No warnings", speech)
                self.assertNotIn("percent", speech)
