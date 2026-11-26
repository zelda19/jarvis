"""Foreground planning and private SQLite storage."""

import os
import stat
import sys
from contextlib import closing
from datetime import date, timedelta

from .speech import _prepare_state


_STATES = ("active", "paused", "completed", "cancelled")
_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS subject (
        id INTEGER PRIMARY KEY, title TEXT NOT NULL, unit TEXT NOT NULL,
        state TEXT CHECK(state IN ('active', 'paused', 'completed', 'cancelled'))
    )""",
    """CREATE TABLE IF NOT EXISTS target (
        subject_id INTEGER NOT NULL REFERENCES subject(id), week TEXT NOT NULL,
        amount INTEGER NOT NULL CHECK(amount > 0), PRIMARY KEY (subject_id, week)
    )""",
    """CREATE TABLE IF NOT EXISTS progress (
        id INTEGER PRIMARY KEY, subject_id INTEGER NOT NULL REFERENCES subject(id),
        day TEXT NOT NULL, amount INTEGER NOT NULL CHECK(amount > 0),
        void INTEGER NOT NULL DEFAULT 0 CHECK(void IN (0, 1))
    )""",
    "CREATE INDEX IF NOT EXISTS progress_week ON progress(day, subject_id)",
    """CREATE TABLE IF NOT EXISTS commitment (
        id INTEGER PRIMARY KEY, title TEXT NOT NULL, goal_id INTEGER REFERENCES subject(id),
        day TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'open'
        CHECK(state IN ('open', 'completed', 'cancelled'))
    )""",
    """CREATE TABLE IF NOT EXISTS commitment_move (
        id INTEGER PRIMARY KEY, commitment_id INTEGER NOT NULL REFERENCES commitment(id),
        previous_day TEXT NOT NULL, new_day TEXT NOT NULL
    )""",
)


class PlanningError(ValueError):
    """A planner request cannot be applied."""


class StorageError(RuntimeError):
    """The planner store could not complete the action."""


def _text(value):
    value = value.strip()
    if not value or len(value) > 120 or not value.isprintable():
        raise ValueError("expected 1–120 printable characters")
    return value


def _number(value):
    if not value.isascii() or not value.isdecimal() or len(value) > 9 or int(value) == 0:
        raise ValueError("expected a positive whole number of at most nine digits")
    return int(value)


def _date(value):
    day = date.fromisoformat(value)
    if day.isoformat() != value:
        raise ValueError("expected YYYY-MM-DD")
    return day


def _monday(day):
    return day - timedelta(days=day.weekday())


def add_commands(commands):
    plan = commands.add_parser("plan", help="manage goals, weekly progress, and commitments")
    actions = plan.add_subparsers(dest="action", required=True)
    for name, help_text in (
        ("goal-add", "create an active personal goal"),
        ("goal-edit", "rename a personal goal"),
        ("goal-state", "set a personal goal's state"),
        ("target-add", "create a standalone weekly target"),
        ("target-set", "set a target for an existing goal or standalone item"),
        ("log", "record work for a goal or standalone item"),
        ("correct", "replace the amount and optionally the activity date of a progress entry"),
        ("void", "exclude a progress entry without deleting it"),
        ("show", "show targets, actuals, and progress entries for a week"),
        ("today", "show weekly totals and commitments"),
        ("commit-add", "add a commitment for today or a future day"),
        ("commit-edit", "change a commitment title"),
        ("commit-done", "complete an open commitment"),
        ("commit-reopen", "reopen a completed or cancelled commitment"),
        ("commit-cancel", "cancel an open commitment"),
        ("commit-move", "reschedule a commitment"),
    ):
        action = actions.add_parser(name, help=help_text)
        if name.startswith("commit-") and name != "commit-add":
            action.add_argument("id", type=_number, help="commitment ID")
        if name in {"goal-edit", "goal-state", "target-set", "log", "correct", "void"}:
            action.add_argument("id", type=_number, help="progress entry ID" if name in {"correct", "void"}
                                else "goal or standalone item ID")
        if name in {"goal-add", "goal-edit", "target-add", "commit-add", "commit-edit"}:
            action.add_argument("title", type=_text)
        if name in {"goal-add", "target-add"}:
            action.add_argument("unit", type=_text)
        if name in {"target-add", "target-set", "log", "correct"}:
            action.add_argument("amount", type=_number)
        if name == "goal-state":
            action.add_argument("state", choices=_STATES)
        if name in {"target-add", "target-set", "show"}:
            action.add_argument("--week", type=_date, help="any local date in the chosen week (default: current)")
        if name in {"log", "correct"}:
            action.add_argument("--date", type=_date, help="local activity date, YYYY-MM-DD")
        if name == "commit-add":
            action.add_argument("--date", type=_date, help="scheduled date (default: today)")
            action.add_argument("--goal", type=_number, help="optional personal goal ID")
        if name == "commit-move":
            action.add_argument("date", type=_date, help="new scheduled date")


def _database_path():
    directory = _prepare_state() / "planner"
    directory.mkdir(mode=0o700, exist_ok=True)
    info = directory.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise OSError("unsafe planner directory")
    path = directory / "planner.sqlite3"
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o077 or info.st_nlink != 1):
            raise OSError("unsafe planner database")
    finally:
        os.close(fd)
    return path


def _window(week):
    last = min(6, (date.max - week).days)
    return week.isoformat(), (week + timedelta(days=last)).isoformat()


def _weekly(db, week):
    start, end = _window(week)
    rows = db.execute("""
        SELECT subject.id, title, unit, state, target.amount, COALESCE(actual.total, 0)
        FROM subject
        LEFT JOIN target ON target.subject_id = subject.id AND target.week = ?
        LEFT JOIN (
            SELECT subject_id, SUM(amount) AS total FROM progress
            WHERE day BETWEEN ? AND ? AND NOT void GROUP BY subject_id
        ) actual ON actual.subject_id = subject.id
        ORDER BY subject.id
    """, (start, start, end))
    return rows.fetchall()


def _entries(db, week):
    return db.execute("""
        SELECT progress.id, subject_id, day, amount, void, title, unit
        FROM progress JOIN subject ON subject.id = subject_id
        WHERE day BETWEEN ? AND ? ORDER BY day, progress.id
    """, _window(week)).fetchall()


def _show(db, week):
    rows = _weekly(db, week)
    result = [f"Week of {week}"]
    for key, title, unit, state, target, actual in rows:
        planned = target if target is not None else "no target"
        result.append(f"{key}. {title} [{state or 'standalone'}]: {actual} / {planned} {unit}")
    for key, subject, day, amount, void, _, _ in _entries(db, week):
        result.append(f"Entry {key}: item {subject}, {day}, {amount}" + (" (void)" if void else ""))
    return "\n".join(result)


def _commitments(db, today):
    return db.execute("""
        SELECT commitment.id, commitment.title, day, commitment.state, subject.title
        FROM commitment LEFT JOIN subject ON subject.id = goal_id
        WHERE day >= ? OR commitment.state = 'open' ORDER BY day, commitment.id
    """, (today.isoformat(),)).fetchall()


def _dashboard(db, today):
    lines = ["Planning", "This week", _show(db, _monday(today))]
    rows = _commitments(db, today)
    current, unfinished, upcoming = [], [], []
    for key, title, day, state, goal in rows:
        group = current if day == today.isoformat() else unfinished if day < today.isoformat() else upcoming
        group.append(f"#{key} {day} [{state}] {title}" + (f" — {goal}" if goal else ""))
    for heading, group, empty in (
        ("Today", current, "Nothing planned today."),
        ("Previous unfinished", unfinished, "No previous unfinished commitments."),
        ("Upcoming", upcoming, "No future commitments."),
    ):
        lines.extend(("", heading, *(group or [empty])))
    return "\n".join(lines)


def _commitment(db, args, today):
    action = args.action
    if action in {"commit-add", "commit-move"}:
        day = args.date or today
        if day < today:
            raise PlanningError("scheduled date must be today or later")
        day = day.isoformat()
    if action == "commit-add":
        if args.goal is not None and not db.execute(
            "SELECT 1 FROM subject WHERE id = ? AND state IS NOT NULL", (args.goal,)
        ).fetchone():
            raise PlanningError("personal goal not found")
        key = db.execute("INSERT INTO commitment(title, goal_id, day) VALUES (?, ?, ?)",
                         (args.title, args.goal, day)).lastrowid
        return f"Commitment {key} added."
    row = db.execute("SELECT day, state, title FROM commitment WHERE id = ?", (args.id,)).fetchone()
    if row is None:
        raise PlanningError("commitment not found")
    previous, state, title = row
    if action == "commit-delete":
        if (title, previous, state) != args.expected:
            raise PlanningError("commitment changed; refresh and try again")
        db.execute("DELETE FROM commitment_move WHERE commitment_id = ?", (args.id,))
        db.execute("DELETE FROM commitment WHERE id = ?", (args.id,))
        return "Commitment deleted."
    if action == "commit-edit":
        db.execute("UPDATE commitment SET title = ? WHERE id = ?", (args.title, args.id))
    elif action == "commit-move":
        if day != previous:
            db.execute("INSERT INTO commitment_move(commitment_id, previous_day, new_day) VALUES (?, ?, ?)",
                       (args.id, previous, day))
            db.execute("UPDATE commitment SET day = ? WHERE id = ?", (day, args.id))
    else:
        new_state = {"commit-done": "completed", "commit-reopen": "open", "commit-cancel": "cancelled"}[action]
        if (state == "open") == (new_state == "open"):
            raise PlanningError(f"cannot apply this action to a {state} commitment")
        db.execute("UPDATE commitment SET state = ? WHERE id = ?", (new_state, args.id))
    return f"Commitment {args.id} updated."


def _apply(db, args, today):
    action = args.action
    if action.startswith("commit-"):
        return _commitment(db, args, today)
    if action == "today":
        return _dashboard(db, today)
    if action == "snapshot":
        week = _monday(today)
        return today, _weekly(db, week), _entries(db, week), _commitments(db, today)
    week = _monday(getattr(args, "week", None) or today)
    if action == "show":
        return _show(db, week)
    if action in {"target-add", "target-set"} and week < _monday(today):
        raise PlanningError("target edits are allowed only for current or future weeks")
    if action in {"goal-add", "target-add"}:
        state = "active" if action == "goal-add" else None
        key = db.execute("INSERT INTO subject(title, unit, state) VALUES (?, ?, ?)",
                         (args.title, args.unit, state)).lastrowid
        if action == "goal-add":
            return f"Goal {key} created."
    elif action in {"goal-edit", "goal-state", "target-set", "log"}:
        key = args.id
        subject = db.execute("SELECT state FROM subject WHERE id = ?", (key,)).fetchone()
        if subject is None:
            raise PlanningError("planning item not found")
        if action in {"goal-edit", "goal-state"}:
            if subject[0] is None:
                raise PlanningError("planning item is not a personal goal")
            if action == "goal-edit":
                db.execute("UPDATE subject SET title = ? WHERE id = ?", (args.title, key))
            else:
                db.execute("UPDATE subject SET state = ? WHERE id = ?", (args.state, key))
            return f"Goal {key} updated."
    if action in {"target-add", "target-set"}:
        db.execute("""
            INSERT INTO target VALUES (?, ?, ?)
            ON CONFLICT(subject_id, week) DO UPDATE SET amount = excluded.amount
        """, (key, week.isoformat(), args.amount))
        return f"Target set for item {key}, week of {week}."
    if action in {"correct", "void"}:
        entry = db.execute("SELECT day, void FROM progress WHERE id = ?", (args.id,)).fetchone()
        if entry is None:
            raise PlanningError("progress entry not found")
        if action == "void":
            db.execute("UPDATE progress SET void = 1 WHERE id = ?", (args.id,))
            return f"Entry {args.id} voided."
        if entry[1]:
            raise PlanningError("a voided entry cannot be corrected")
        day = args.date or date.fromisoformat(entry[0])
    else:
        day = args.date or today
    if day > today:
        raise PlanningError("activity date cannot be in the future")
    if action == "correct":
        db.execute("UPDATE progress SET day = ?, amount = ? WHERE id = ?",
                   (day.isoformat(), args.amount, args.id))
        return f"Entry {args.id} corrected."
    entry_id = db.execute("INSERT INTO progress(subject_id, day, amount) VALUES (?, ?, ?)",
                          (key, day.isoformat(), args.amount)).lastrowid
    return f"Entry {entry_id} recorded."


def execute(args):
    """Evaluate one foreground action atomically for the CLI or TUI."""
    try:
        import sqlite3
    except ImportError as exc:
        raise StorageError("planning requires Python's sqlite3 module") from exc

    try:
        with closing(sqlite3.connect(_database_path())) as db, db:
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("BEGIN IMMEDIATE")
            for statement in _SCHEMA:
                db.execute(statement)
            result = _apply(db, args, date.today())
        return result
    except (OSError, sqlite3.Error) as exc:
        raise StorageError("planning storage unavailable; no changes saved") from exc


def run(args):
    try:
        result = execute(args)
    except PlanningError as exc:
        print(f"jarvis: planning: {exc}", file=sys.stderr)
        return 2
    except StorageError as exc:
        print(f"jarvis: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    print(result)
    return 0
