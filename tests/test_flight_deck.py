import os
import curses
import unittest
from contextlib import contextmanager
from datetime import datetime
from unittest.mock import Mock, patch

from jarvis.config import Settings
from jarvis.collectors import CpuTemperature, Snapshot
from jarvis.flight_deck import _draw, _metric_lines, screen
from test_note import NoteFixture


class FlightDeckTests(NoteFixture, unittest.TestCase):
    def drive(self, keys, settings, job=None, sizes=None):
        window = Mock()
        window.getmaxyx.return_value = (24, 80)
        events = iter(keys)
        if sizes:
            window.getmaxyx.side_effect = sizes

        @contextmanager
        def terminal(*_):
            yield lambda active: next(events)

        with patch.object(os, "tcgetpgrp", return_value=os.getpgrp()), \
                patch("jarvis.flight_deck.terminal_events", terminal), \
                patch("jarvis.flight_deck.curses.flushinp"), \
                patch("jarvis.flight_deck.ModelRequest", return_value=job) as worker:
            screen(window, settings)
        shown = " ".join(call.args[2] for call in window.addnstr.call_args_list)
        return shown, worker

    def test_recall_never_starts_worker_until_fresh_confirmation(self):
        settings = Settings(ask_enabled=True, memory_enabled=True, memory_root=self.notes,
                            memory_recall_paths=("Context.md",))
        keys = ["\n", *"/recall synthetic", "\n"]
        shown, worker = self.drive([*keys, "n", "q"], settings)
        self.assertIn("Exact preview", shown)
        worker.assert_not_called()
        job = Mock()
        shown, worker = self.drive([*keys, "Y", ("synthetic answer",), "q"], settings, job)
        self.assertIn("synthetic answer", shown)
        self.assertIn("Source: Context.md", shown)
        self.assertIn("Synthetic café.", worker.call_args.args[0])
        self.assertTrue(worker.call_args.kwargs["memory"])
        job.close.assert_called_once()

    def test_model_route_only_dispatches_after_enter(self):
        settings = Settings(ask_enabled=True, routing_enabled=True)
        keys = ["\n", *"What is the current clock reading?", "\n", ("time",)]
        with patch("jarvis.app.run_report") as report:
            shown, _ = self.drive([*keys, "\x1b", "q"], settings, Mock())
            self.assertIn("Matched report: time", shown)
            report.assert_not_called()
            report.return_value.title = "Local time"
            report.return_value.sections = ()
            self.drive([*keys, "\n", "q"], settings, Mock())
            report.assert_called_once_with("time")

    def test_long_memory_reply_keeps_application_source_label(self):
        settings = Settings(ask_enabled=True, memory_enabled=True, memory_root=self.notes,
                            memory_recall_paths=("Context.md",))
        reply = "\n".join(f"answer {i}" for i in range(45))
        shown, _ = self.drive(
            ["\n", *"/recall synthetic", "\n", "Y", (reply,), *[curses.KEY_PPAGE] * 5, "q"],
            settings, Mock(),
        )
        self.assertIn("answer 44", shown)
        self.assertGreaterEqual(shown.count("Source: Context.md"), 2)

    def test_refresh_failure_keeps_last_snapshot_or_reports_no_snapshot(self):
        snapshot = Snapshot(datetime(2026, 12, 6, 11, 18, 21), battery_percent=72.4)
        with patch("jarvis.collectors.collect_snapshot", side_effect=[OSError("offline"), snapshot, OSError("offline")]) as collect:
            shown, _ = self.drive(["r", "r", "r", "q"], Settings())
        self.assertEqual(collect.call_count, 3)
        for text in ("Not checked", "4 System", "Refresh failed", "R retry", "Snapshot 11:18:21",
                     "Last known 11:18:21", "[####.]", "72.4%"):
            self.assertIn(text, shown)

    def test_resize_keeps_compose_draft_and_compact_key_hint(self):
        shown, _ = self.drive(
            ["\n", "a", curses.KEY_RESIZE, "b", "\x1b", "q"], Settings(),
            sizes=[(26, 96)] * 3 + [(12, 40)] * 3,
        )
        self.assertIn("> ab", shown)
        self.assertIn("Enter Submit   Esc Leave Input", shown)


class FlightDeckRenderingTests(unittest.TestCase):
    def render(self, cols, rows, view, colors=(0, 0), status="Ready"):
        frame = [[" "] * cols for _ in range(rows)]
        window = Mock()
        window.getmaxyx.return_value = (rows, cols)

        def draw(y, x, text, n, style):
            text = text[:n]
            self.assertLessEqual(x + len(text), cols - 1)
            self.assertFalse("".join(frame[y][x:x + len(text)]).strip(), (y, x, text))
            frame[y][x:x + len(text)] = text

        window.addnstr.side_effect = draw
        snapshot = Snapshot(datetime(2026, 12, 6, 11, 18, 21), cpu_percent=10,
                            memory_percent=0, cpu_temperature=CpuTemperature(54),
                            storage_free_bytes=86 * 1024**3, local_network=True)
        _draw(window, view, ("Example reply",), _metric_lines(snapshot), ("Current session",),
              status, "", 0, False, colors=colors)
        return "\n".join("".join(row) for row in frame), window

    def test_approved_sizes_with_and_without_color(self):
        for colors in ((0, 0), (256, 512)):
            for cols, rows, view in ((96, 26, "Home"), (72, 22, "Chat"), (40, 12, "Home")):
                with self.subTest(size=(cols, rows), colors=colors):
                    frame, window = self.render(cols, rows, view, colors)
                    label = "[0 Home]" if view == "Home" else "[2 Chat]"
                    self.assertIn(label, frame)
                    active, = (c.args for c in window.addnstr.call_args_list if c.args[2] == label)
                    self.assertEqual(active[-1], curses.A_REVERSE)
                    self.assertIn("Snapshot 11:18:21", frame)
                    if cols >= 72:
                        for value in ("[#....]", "[.....]", "Unavailable", "86.00 GiB", "Example reply"):
                            self.assertIn(value, frame)
                    self.assertEqual("(( J ))" in frame, view == "Home")
                    self.assertEqual("Current session" in frame, cols == 96)
                    if cols == 40:
                        self.assertIn("Q Quit", frame)

    def test_system_detail_does_not_repeat_snapshot_in_rail(self):
        frame, _ = self.render(96, 26, "System")
        self.assertNotIn("Snapshot 11:18:21", frame)  # Only the supplied main body is drawn.

    def test_compact_home_refresh_error_does_not_overwrite_snapshot_line(self):
        frame, _ = self.render(40, 12, "Home", status="Refresh failed; R retry. " + "Detail " * 12)
        self.assertIn("4 System / Snapshot 11:18:21", frame)
        self.assertIn("Refresh failed; R retry", frame)
