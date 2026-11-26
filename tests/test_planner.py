import io
import os
import sqlite3
import unittest
from contextlib import closing, redirect_stderr, redirect_stdout
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from jarvis.cli import main
from jarvis import planner


class Clock(date):
    current = date(2026, 11, 22)

    @classmethod
    def today(cls):
        return cls.current


class PlannerTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory(dir=Path(__file__).parent)))
        self.enterContext(patch.dict(os.environ, {"XDG_STATE_HOME": str(self.root)}))
        self.enterContext(patch("jarvis.planner.date", Clock))
        self.enterContext(patch.object(Clock, "current", date(2026, 11, 22)))
        self.database = self.root / "jarvis/planner/planner.sqlite3"

    def plan(self, *args, code=0):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(main(["plan", *args]), code, errors.getvalue())
        if code:
            self.assertEqual(out.getvalue(), "")
            return errors.getvalue()
        self.assertEqual(errors.getvalue(), "")
        return out.getvalue()

    def test_backdate_correct_move_void_and_reopen_after_absence(self):
        self.plan("goal-add", "Find employment", "applications")
        self.plan("target-set", "1", "10")
        self.plan("log", "1", "2")
        Clock.current = date(2026, 11, 23)
        self.assertIn("Entry 2 recorded", self.plan("log", "1", "3", "--date", "2026-11-22"))
        self.assertIn("5 / 10 applications", self.plan("show", "--week", "2026-11-22"))
        self.assertIn("0 / no target", self.plan("show"))
        self.plan("correct", "2", "1")
        self.assertIn("3 / 10 applications", self.plan("show", "--week", "2026-11-22"))
        self.plan("correct", "2", "4", "--date", "2026-11-23")
        self.assertIn("2 / 10 applications", self.plan("show", "--week", "2026-11-22"))
        self.assertIn("4 / no target", self.plan("show"))
        self.plan("void", "2")
        self.assertIn("Entry 2: item 1, 2026-11-23, 4 (void)", self.plan("show"))
        self.assertIn("0 / no target", self.plan("show"))
        Clock.current = date(2027, 2, 3)
        self.plan("target-set", "1", "12", "--week", "2027-02-09")
        self.assertIn("[active]: 2 / 10", self.plan("show", "--week", "2026-11-22"))
        self.assertIn("0 / 12 applications", self.plan("show", "--week", "2027-02-09"))
        self.assertIn("current or future", self.plan("target-set", "1", "9", "--week", "2026-11-22", code=2))
        self.assertIn("2 / 10 applications", self.plan("show", "--week", "2026-11-22"))

    def test_goal_changes_and_standalone_target_keep_distinct_actuals(self):
        self.plan("goal-add", "Learn programming", "exercises")
        self.plan("goal-edit", "1", "Practise Python")
        self.plan("target-add", "Rebuild programs", "programs", "2")
        self.plan("log", "2", "1")
        self.plan("target-set", "2", "3")
        self.plan("goal-state", "1", "paused")
        totals = self.plan("show")
        self.assertIn("Practise Python [paused]: 0 / no target exercises", totals)
        self.assertIn("Rebuild programs [standalone]: 1 / 3 programs", totals)
        self.assertIn("not a personal goal", self.plan("goal-state", "2", "completed", code=2))
        for state in ("completed", "cancelled", "active"):
            self.plan("goal-state", "1", state)
            self.assertIn(f"[{state}]", self.plan("show"))

    def test_failed_target_write_rolls_back_new_standalone_item(self):
        self.plan("goal-add", "Existing goal", "hours")
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("""CREATE TRIGGER fail_target BEFORE INSERT ON target
                          BEGIN SELECT RAISE(ABORT, 'fixture failure'); END""")
        self.assertIn("no changes saved", self.plan("target-add", "Rolled back", "items", "2", code=1))
        self.assertNotIn("Rolled back", self.plan("show"))
        self.assertIn("Existing goal", self.plan("show"))

    def test_invalid_activity_does_not_write_and_store_is_private(self):
        self.plan("goal-add", "Existing goal", "hours")
        self.assertEqual(self.database.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.database.parent.stat().st_mode & 0o777, 0o700)
        self.assertIn("in the future", self.plan("log", "1", "2", "--date", "2026-11-23", code=2))
        self.assertIn("not found", self.plan("log", "42", "2", code=2))
        self.assertNotIn("Entry ", self.plan("show"))

    def test_unsafe_database_symlink_is_rejected(self):
        self.database.parent.mkdir(parents=True, mode=0o700)
        target = self.root / "sentinel"
        target.write_bytes(b"unchanged")
        self.database.symlink_to(target)
        self.assertIn("storage unavailable", self.plan("show", code=1))
        self.assertEqual(target.read_bytes(), b"unchanged")

    def test_commitments_keep_dates_after_absence_until_explicit_move(self):
        self.plan("goal-add", "Find employment", "applications")
        self.plan("commit-add", "Update CV")
        self.plan("commit-add", "Review CV", "--goal", "1", "--date", "2026-11-23")
        dashboard = self.plan("today")
        self.assertIn("Today\n#1 2026-11-22 [open] Update CV", dashboard)
        self.assertIn("Upcoming\n#2 2026-11-23 [open] Review CV — Find employment", dashboard)
        Clock.current = date(2026, 12, 1)
        dashboard = self.plan("today")
        self.assertIn("Today\nNothing planned today.", dashboard)
        self.assertIn("Previous unfinished\n#1 2026-11-22", dashboard)
        self.plan("commit-edit", "1", "Revise CV")
        self.assertIn("today or later", self.plan("commit-move", "1", "2026-11-30", code=2))
        self.plan("commit-move", "1", "2026-12-01")
        self.plan("commit-move", "1", "2026-12-01")
        self.plan("commit-cancel", "1")
        self.assertIn("Today\n#1 2026-12-01 [cancelled] Revise CV", self.plan("today"))
        self.plan("commit-reopen", "1")
        self.assertIn("Today\n#1 2026-12-01 [open] Revise CV", self.plan("today"))
        with closing(sqlite3.connect(self.database)) as db:
            self.assertEqual(db.execute("SELECT previous_day, new_day FROM commitment_move").fetchall(),
                             [("2026-11-22", "2026-12-01")])

    def test_commitment_transitions_never_add_or_remove_progress(self):
        self.plan("goal-add", "Learn programming", "minutes")
        self.plan("target-set", "1", "60")
        self.plan("commit-add", "Practise Python", "--goal", "1")
        self.plan("log", "1", "30")
        self.plan("commit-done", "1")
        self.assertIn("[completed] Practise Python", self.plan("today"))
        self.plan("commit-reopen", "1")
        self.assertIn("[open] Practise Python", self.plan("today"))
        self.assertIn("30 / 60 minutes", self.plan("show"))
        self.plan("correct", "1", "25")
        self.assertIn("25 / 60 minutes", self.plan("show"))
        self.plan("void", "1")
        self.assertIn("0 / 60 minutes", self.plan("show"))

    def test_failed_move_rolls_back_date_and_history(self):
        self.plan("commit-add", "Existing commitment")
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("""CREATE TRIGGER fail_move BEFORE UPDATE OF day ON commitment
                          BEGIN SELECT RAISE(ABORT, 'fixture failure'); END""")
        self.plan("commit-move", "1", "2026-11-24", code=1)
        self.assertIn("Today\n#1 2026-11-22", self.plan("today"))
        with closing(sqlite3.connect(self.database)) as db:
            self.assertEqual(db.execute("SELECT * FROM commitment_move").fetchall(), [])

    def test_delete_checks_snapshot_and_removes_only_selected_move_history(self):
        self.plan("commit-add", "Draft CV")
        self.plan("commit-add", "Read Python docs")
        self.plan("commit-move", "1", "2026-11-23")
        self.plan("commit-move", "2", "2026-11-24")
        old = SimpleNamespace(action="commit-delete", id=1, expected=("Draft CV", "2026-11-22", "open"))
        with self.assertRaisesRegex(planner.PlanningError, "commitment changed"):
            planner.execute(old)
        self.assertIn("Draft CV", self.plan("today"))
        old.expected = ("Draft CV", "2026-11-23", "open")
        planner.execute(old)
        self.assertNotIn("Draft CV", self.plan("today"))
        self.assertIn("Read Python docs", self.plan("today"))
        with closing(sqlite3.connect(self.database)) as db:
            self.assertEqual(db.execute("SELECT commitment_id FROM commitment_move").fetchall(), [(2,)])
