"""Foreground, on-demand terminal controls."""

import curses
import sys
from textwrap import wrap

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


def run(settings, config_path):
    """Run the foreground screen and restore the terminal on exit."""
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise OSError("requires an interactive terminal")
    try:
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
        if refresh:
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
