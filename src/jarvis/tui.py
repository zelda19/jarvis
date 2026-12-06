"""Foreground, on-demand terminal controls."""

import curses
import sys
from textwrap import wrap
from types import SimpleNamespace

from . import planner
from .config import ConfigError, load_settings
from .personality import addressed_summary
from .speech import is_disabled, is_gaming, is_muted, set_disabled, set_gaming, set_muted, speak
from .voice import VoiceError


_BANNER = r"""      __       ___      .______     ____    ____  __       _______.
     |  |     /   \     |   _  \    \   \  /   / |  |     /       |
     |  |    /  ^  \    |  |_)  |    \   \/   /  |  |    |   (----`
.--. |  |   /  /_\  \   |      /      \      /   |  |     \   \
|  `-'  |  /  _____  \  |  |\  \----.  \    /    |  | .----)   |
 \_____/  /__/     \__\ | _| `._____|   \__/     |__| |_______/""".splitlines()
_ENTER = (10, 13, curses.KEY_ENTER)
_REPORTS = (
    ("status", "System status"), ("health", "System health"), ("briefing", "Briefing"),
    ("battery", "Battery"), ("temperature", "CPU temperature"), ("memory", "Memory"),
    ("storage", "Storage"), ("time", "Local time"),
)
_TABS = ("Today", "Weekly", "Goals", "Upcoming")
_TITLE = ("title", "Title", planner._text)
_UNIT = ("unit", "Unit", planner._text)
_AMOUNT = ("amount", "Amount", planner._number)
_WEEK = ("week", "Week date (YYYY-MM-DD; blank for this week)", planner._date, None)
_DAY = ("date", "Date (YYYY-MM-DD; blank for today)", planner._date, None)
_EDIT_DAY = ("date", "Activity date (blank to keep it)", planner._date, None)
_MOVE_DAY = ("date", "New date (YYYY-MM-DD)", planner._date)


def _plan_render(window, cyan, heading, rows, selected, footer):
    height, width = window.getmaxyx()
    window.erase()
    margin = 2 if width >= 48 else 0
    inner = max(1, width - margin - 1)

    def draw(row, text, style=0, col=margin):
        if 0 <= row < height and width > col + 1:
            try:
                window.addnstr(row, col, text, width - col - 1, style)
            except curses.error:
                pass  # A resize can race getmaxyx().

    banner = _BANNER if width > max(map(len, _BANNER)) and height >= 17 else ()
    for index, line in enumerate(banner):
        draw(index, line, cyan | curses.A_BOLD, 0)
    top = len(banner)
    if height >= 3:
        draw(top, heading, cyan | curses.A_BOLD)
        top += 1
    if height - top >= 10:
        top += 1
    capacity = max(1, height - top - 1)
    wrapped = []
    cursor = 0
    for index, text in enumerate(rows):
        active = index == selected
        if active:
            cursor = len(wrapped)
        parts = wrap(text, max(1, inner - 2)) or [""]
        for part_index, part in enumerate(parts):
            label = ("> " if active and part_index == 0 else "  ") + part
            style = cyan | curses.A_REVERSE | curses.A_BOLD if active else 0
            wrapped.append((label.ljust(inner) if active else label, style))
    first = max(0, min(cursor, len(wrapped) - capacity))
    for index, (line, style) in enumerate(wrapped[first:first + capacity], top):
        draw(index, line, style)
    if height > 1:
        draw(height - 1, footer, cyan)
    window.refresh()


def _plan_input(window, cyan, prompt, value=""):
    while True:
        room = max(1, window.getmaxyx()[1] - 8)
        _plan_render(window, cyan, prompt, (value[-room:] or "_",), 0,
                     "Enter: next/save  Esc: cancel")
        key = window.get_wch()
        if key == "\x1b":
            return None
        if key in ("\n", "\r", curses.KEY_ENTER):
            return value.strip()
        if key in ("\b", "\x7f", curses.KEY_BACKSPACE):
            value = value[:-1]
        elif isinstance(key, str) and key.isprintable() and len(value) < 120:
            value += key


def _plan_choose(window, cyan, heading, labels):
    selected = 0
    while True:
        _plan_render(window, cyan, heading, labels, selected, "Enter: select  Esc: back")
        key = window.getch()
        if key == 27:
            return None
        if key in _ENTER:
            return selected
        if key in (curses.KEY_UP, curses.KEY_DOWN):
            selected = (selected + (1 if key == curses.KEY_DOWN else -1)) % len(labels)


def _plan_action(window, cyan, option, *, initial=None, **args):
    _, action, *fields = option
    for name, prompt, parse, *default in fields:
        value = _plan_input(window, cyan, prompt, (initial or {}).get(name, ""))
        if value is None:
            return "Cancelled."
        try:
            args[name] = default[0] if default and not value else parse(value)
        except ValueError:
            return f"Invalid {name}; no changes saved."
    planner.execute(SimpleNamespace(action=action, **args))
    return "Saved."


def _nice_day(day):
    return planner._date(day).strftime("%d %b %Y")


def _planning(window, cyan):
    tab = selected = 0
    message = ""
    data = None
    refresh = True
    while True:
        if refresh:
            try:
                data = planner.execute(SimpleNamespace(action="snapshot"))
            except planner.StorageError as exc:
                if not message:
                    message = str(exc)
                data = None
            refresh = False

        name = _TABS[tab]
        items = []
        if data is not None:
            today, subjects, entries, commitments = data
            if tab in (0, 3):
                for key, title, day, state, goal in commitments:
                    if (day > today.isoformat()) != (tab == 3):
                        continue
                    previous = " · Previous unfinished" if day < today.isoformat() else ""
                    linked = f" · {goal}" if goal else ""
                    items.append((f"[{state.title()}] {title} · {_nice_day(day)}{previous}{linked}",
                                  ("commitment", key, title, day, state)))
            elif tab == 2:
                items = [(f"[{state.title()}] {title} · {unit}", ("goal", key, title, state))
                         for key, title, unit, state, _, _ in subjects if state is not None]
            else:
                for key, title, unit, _, target, actual in subjects:
                    filled = min(10, 10 * actual // target) if target else 0
                    progress = f"[{'#' * filled}{'-' * (10 - filled)}] {actual}/{target}" if target else (
                        f"{actual} · No target"
                    )
                    items.append((f"{title} · {progress} {unit}", ("target", key, title, target)))
                for key, _, day, amount, void, title, unit in entries:
                    label = "Voided" if void else "Logged"
                    items.append((f"[{label}] {title} · {amount} {unit} · {_nice_day(day)}",
                                  None if void else ("entry", key, title, day, amount)))

        selected = min(selected, max(0, len(items) - 1))
        item = items[selected][1] if items else None
        toggle = None
        if item and item[0] == "commitment":
            toggle = ("Complete", "commit-done") if item[-1] == "open" else ("Reopen", "commit-reopen")
        heading = "  ".join(f"[{label}]" if label == name else label for label in _TABS)
        if len(heading) > window.getmaxyx()[1] - 5:
            heading = f"Planning · {name}"
        rows = [label for label, _ in items]
        if not rows:
            rows = ["Planning unavailable" if data is None else
                    ("Nothing planned today." if tab == 0 else f"No {name.lower()} items.")]
        footer = "Tab: tabs  Esc: back"
        if data is not None:
            footer = "A: add  " + footer
        if item:
            footer = "Enter: menu  " + footer
            if item[0] in ("target", "goal"):
                footer = "L: log  " + footer
        if toggle:
            footer = f"Space: {toggle[0].lower()}  " + footer
        if len(footer) + 2 > window.getmaxyx()[1]:
            footer = "Tab Esc" + (" A" if data is not None else "") + (" Enter" if item else "")
            if toggle:
                footer += " Space"
            elif item and item[0] in ("target", "goal"):
                footer += " L"
        _plan_render(window, cyan, heading, rows, selected if items else None,
                     message or footer)

        key = window.getch()
        if key in (ord("q"), ord("Q")):
            return True
        if key == 27:
            return False
        if key == curses.KEY_RESIZE:
            continue
        message = ""
        if key in (9, curses.KEY_BTAB):
            tab, selected = (tab + (-1 if key == curses.KEY_BTAB else 1)) % len(_TABS), 0
        elif key in (curses.KEY_UP, curses.KEY_DOWN) and items:
            selected = (selected + (1 if key == curses.KEY_DOWN else -1)) % len(items)
        elif key in (ord("r"), ord("R")):
            refresh = True
        elif data is not None:
            try:
                if key == ord(" ") and toggle:
                    message = _plan_action(window, cyan, toggle, id=item[1])
                elif key in (ord("l"), ord("L")) and item and item[0] in ("target", "goal"):
                    message = _plan_action(window, cyan, ("Log progress", "log", _AMOUNT, _DAY), id=item[1])
                elif key in (ord("a"), ord("A")):
                    if tab in (0, 3):
                        title = _plan_input(window, cyan, "Commitment title")
                        if title is None:
                            continue
                        day = _plan_input(window, cyan, _DAY[1])
                        if day is None:
                            continue
                        goals = [(key, title) for key, title, _, state, _, _ in subjects if state is not None]
                        choice = _plan_choose(window, cyan, "Link a goal (optional)",
                                              ["No goal", *(title for _, title in goals)]) if goals else 0
                        if choice is None:
                            continue
                        message = _plan_action(window, cyan, ("Add commitment", "commit-add"),
                                               title=planner._text(title), date=planner._date(day) if day else None,
                                               goal=goals[choice - 1][0] if choice else None)
                    else:
                        option = (("Add goal", "goal-add", _TITLE, _UNIT) if tab == 2 else
                                  ("Add standalone target", "target-add", _TITLE, _UNIT, _AMOUNT, _WEEK))
                        message = _plan_action(window, cyan, option)
                elif key in _ENTER and item:
                    message = _plan_menu(window, cyan, item, toggle)
                else:
                    continue
                refresh = message == "Saved."
            except (ValueError, planner.StorageError) as exc:
                message = str(exc)


def _plan_menu(window, cyan, item, toggle):
    kind, key, title, *values = item
    initial = {}
    if kind == "commitment":
        options = [toggle, ("Edit title", "commit-edit", _TITLE), ("Reschedule", "commit-move", _MOVE_DAY)]
        if values[-1] == "open":
            options.append(("Cancel commitment", "commit-cancel"))
        options.append(("Delete commitment…", "commit-delete"))
        initial = {"title": title}
    elif kind == "entry":
        options = [("Correct log", "correct", _AMOUNT, _EDIT_DAY), ("Void log", "void")]
        initial = {"amount": str(values[-1])}
    else:
        options = [("Log progress", "log", _AMOUNT, _DAY), ("Set weekly target", "target-set", _WEEK, _AMOUNT)]
        if kind == "goal":
            options.extend((("Rename goal", "goal-edit", _TITLE), ("Change goal state", "goal-state")))
            initial = {"title": title}
        elif values[0] is not None:
            initial = {"amount": str(values[0])}
    choice = _plan_choose(window, cyan, title, [label for label, *_ in options])
    if choice is None:
        return ""
    option = options[choice]
    args = {"id": key}
    if option[1] == "commit-delete":
        day, state = values
        confirm = _plan_choose(window, cyan, "Delete commitment permanently?",
                               ["Keep commitment", f"Delete “{title}” · {_nice_day(day)}"])
        if confirm != 1:
            return "Kept commitment."
        args["expected"] = (title, day, state)
    if option[1] == "goal-state":
        state = _plan_choose(window, cyan, "Goal state", [label.title() for label in planner._STATES])
        if state is None:
            return ""
        args["state"] = planner._STATES[state]
    if option[1] == "log":
        initial = {}
    return _plan_action(window, cyan, option, initial=initial, **args)


def run(settings, config_path, *, flight_deck=False):
    """Run the foreground screen and restore the terminal on exit."""
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise OSError("requires an interactive terminal")
    try:
        if flight_deck:
            from .flight_deck import screen

            curses.wrapper(screen, settings)
        else:
            curses.wrapper(_screen, settings, config_path)
    except curses.error as exc:
        raise OSError("curses could not initialize or restore the terminal") from exc


def _screen(window, settings, config_path):
    try:
        curses.curs_set(0)
    except curses.error:
        pass
    cyan = green = red = 0
    if curses.has_colors():
        try:
            for pair, color in enumerate((curses.COLOR_CYAN, curses.COLOR_GREEN, curses.COLOR_RED), 1):
                curses.init_pair(pair, color, curses.COLOR_BLACK)
            cyan, green, red = (curses.color_pair(pair) for pair in (1, 2, 3))
        except curses.error:
            pass

    readers = (is_disabled, is_muted, is_gaming)
    setters = (set_disabled, set_muted, set_gaming)
    flags = tuple(read() for read in readers)
    selected = offset = 0
    view = None
    lines = ()
    message = ""
    pending_speech = None

    while True:
        height, width = window.getmaxyx()
        window.erase()

        margin = 2 if width >= 48 else 0
        inner = max(1, width - 2 * margin - 1)

        def draw(row, text, style=0, col=margin):
            if row < height and width > col + 1:
                # A resize can race getmaxyx(); redraw on the next key.
                try:
                    window.addnstr(row, col, text, width - col - 1, style)
                except curses.error:
                    pass

        header = _BANNER if width > max(map(len, _BANNER)) and height >= 17 else ("JARVIS",)
        for row, line in enumerate(header):
            draw(row, line, cyan | curses.A_BOLD, 0)
        start = len(header) + int(height >= 12) if height >= 3 else 0
        capacity = max(1, height - start - 1)
        details = (
            f"Morning briefing (configured): {settings.morning or 'Off'}",
            f"Evening briefing (configured): {settings.evening or 'Off'}",
            f"Voice opt-in: {'On' if settings.voice_enabled else 'Off'} | "
            f"Announcements: {'On' if settings.announcements_enabled else 'Off'}",
            f"Preferred address: {settings.address}",
        )
        if view is None:
            disabled, muted, gaming = flags
            groups = (
                ("System reports", tuple((intent, label, 0) for intent, label in _REPORTS)),
                ("Controls", (
                    (0, f"Master       {'Disabled' if disabled else 'Enabled'}", red if disabled else green),
                    (1, f"Voice mute   {'On' if muted else 'Off'}", green if muted else red),
                    (2, f"Gaming mode  {'On' if gaming else 'Off'}", green if gaming else red),
                )),
                ("Briefing settings", (("settings", "Configured times and preferences", 0),)),
                ("", (("planning", "Planning", 0),)),
                ("", (("exit", "Exit", 0),)),
            )
            rows, actions = [], []
            for title, entries in groups:
                if rows and height >= 12:
                    rows.append(("", 0))
                if title:
                    rows.append((title, cyan | curses.A_BOLD))
                for action, label, color in entries:
                    active = len(actions) == selected
                    if active:
                        cursor = len(rows)
                    actions.append(action)
                    label = ("> " if active else "  ") + label
                    if active:
                        label = label[:inner].ljust(min(inner, 40))
                        color = (color or cyan) | curses.A_REVERSE | curses.A_BOLD
                    rows.append((label, color))
            first = max(0, min(cursor - capacity // 2, len(rows) - capacity))
            for index, (line, style) in enumerate(rows[first:first + capacity], start):
                draw(index, line, style)
        else:
            content = ("Briefing settings", *details) if view == "settings" else lines
            wrapped = [(part, cyan | curses.A_BOLD if not index else 0)
                       for index, line in enumerate(content)
                       for part in (wrap(line, inner) or [""])]
            offset = min(offset, max(0, len(wrapped) - capacity))
            for index, (line, style) in enumerate(wrapped[offset:offset + capacity], start):
                draw(index, line, style)
        if height > 1:
            hint = "Esc: back  Arrows: scroll  R: refresh  Q: exit" if view is not None else (
                "Arrows: navigate  Enter: select  R: refresh  Q: exit"
            )
            if view is None and settings.vosk_python is not None:
                hint = "V: voice  " + hint
            draw(height - 1, message or hint, cyan)
        window.refresh()

        if pending_speech is not None:
            text, pending_speech = pending_speech, None
            try:
                speak(text, settings)
            except VoiceError as exc:
                message = f"Speech unavailable: {exc}"
                continue
            except KeyboardInterrupt:
                message = "Speech cancelled"
                continue

        key = window.getch()
        if key in (ord("q"), ord("Q")):
            return None
        if key == curses.KEY_RESIZE:
            continue
        if view is not None and (key == 27 or key in _ENTER):
            view = None
            message = ""
            continue
        if key in (curses.KEY_UP, curses.KEY_DOWN):
            step = 1 if key == curses.KEY_DOWN else -1
            if view is None:
                selected = (selected + step) % len(actions)
            else:
                offset = max(0, offset + step)
            continue
        refresh = key in (ord("r"), ord("R"))
        if view is None and key in (ord("v"), ord("V")) and settings.vosk_python is not None:
            from .voice_check import recognize

            def prompt(text):
                _plan_render(window, cyan, "Voice input", (text,), None, "")

            preview, intent = recognize(settings, prompt)
            if intent not in dict(_REPORTS):
                message = preview
                continue
            # Discard keys queued during recording, not confirmation keys.
            try:
                curses.flushinp()
            except curses.error:
                pass
            while True:
                _plan_render(window, cyan, f"Matched: {intent}", (preview,), None, "Enter: run  Esc: cancel")
                choice = window.getch()
                if choice != curses.KEY_RESIZE:
                    break
            if choice not in _ENTER or is_disabled():
                message = "Voice request cancelled"
                continue
            view, offset, message = intent, 0, ""
        elif refresh:
            try:
                settings = load_settings(config_path)
                flags = tuple(read() for read in readers)
                message = ""
            except (ConfigError, OSError) as exc:
                message = f"Refresh failed: {exc}"
                continue
            if view is None or view == "settings":
                continue
        elif key in _ENTER:
            message = ""
            action = actions[selected]
            if isinstance(action, int):
                try:
                    setters[action](not readers[action]())
                    flags = tuple(read() for read in readers)
                except OSError as exc:
                    message = f"Control failed: {exc}"
                continue
            if action == "exit":
                return None
            if action == "planning":
                if _planning(window, cyan):
                    return None
                continue
            view, offset = action, 0
            if view == "settings":
                continue
        else:
            continue

        try:
            from .app import run_report

            report = run_report(view)
            lines = [report.title]
            for heading, readings in report.sections:
                lines.extend(("", heading, *readings))
            if not refresh and settings.voice_enabled:
                pending_speech = addressed_summary(report.speech_text, settings.address)
        except ModuleNotFoundError as exc:
            if exc.name != "psutil":
                raise
            lines = ("Report unavailable: missing psutil",)
