"""Opt-in Flight Deck curses adapter."""

import curses
import json
import os
import sys
from collections import deque
from datetime import datetime
from math import isfinite
from textwrap import wrap

from .ask import AskError
from .flight_events import ModelRequest, terminal_events
from .intent import REPORT_LOOKUP, report_intent, report_prompt
from .note import NoteError, browse_paths, browse_snapshot, prepare_entry, publish_entry, select_snapshot
from .speech import is_disabled, is_gaming, is_muted

_VIEWS = ("Home", "Core", "Chat", "Memory", "System", "Planning", "Voice", "Activity")
_ENTER = ("\n", "\r", curses.KEY_ENTER)
_SHORT_VIEWS = ("Home", "Core", "Chat", "Mem", "Sys", "Plan", "Voice", "Log")
_CORE = ("         +", "   .----[ ]----.", "--<   (( J ))   >--", "   '----[ ]----.'", "         +")


def _safe(text):
    return "".join(c if c.isprintable() or c == "\n" else "\ufffd" for c in text)


def _metric_lines(snapshot):
    def percent(label, value, digits=0):
        if value is None or not isfinite(value):
            return f"{label:<5}{'Unavailable':>18}"
        filled = min(5, max(0, int(value / 20 + .5)))
        bar = f"[{'#' * filled}{'.' * (5 - filled)}]"
        return f"{label:<5}{bar}{f'{value:.{digits}f}%':>11}"

    def reading(label, value):
        return f"{label:<11}{('Unavailable' if value is None else value):>12}"

    temp, free, uptime = snapshot.cpu_temperature, snapshot.storage_free_bytes, snapshot.uptime_seconds
    elapsed = None if uptime is None else f"{uptime // 3600}:{uptime // 60 % 60:02}:{uptime % 60:02}"
    return (
        f"Snapshot {snapshot.timestamp:%H:%M:%S}",
        "",
        percent("CPU", snapshot.cpu_percent),
        percent("RAM", snapshot.memory_percent),
        percent("Batt", snapshot.battery_percent, 1),
        reading("Charge", snapshot.battery_status),
        reading("CPU temp", None if temp is None else f"{temp.celsius:.0f} C"),
        reading("Free on /", None if free is None else f"{free / 1024**3:.2f} GiB"),
        reading("Uptime", elapsed),
        reading("Local net", {True: "Up / IP", False: "Down"}.get(snapshot.local_network)),
    )


def _visual_colors():
    try:
        if curses.has_colors():
            curses.use_default_colors()
            curses.init_pair(1, curses.COLOR_CYAN, -1)
            curses.init_pair(2, curses.COLOR_YELLOW, -1)
            return curses.color_pair(1), curses.color_pair(2)
    except curses.error:
        pass
    return 0, 0


def _draw(window, view, body, system, activity, status, draft, offset, composing,
          *, colors=(0, 0), confirming=False, failed=False, pending=False):
    rows, cols = window.getmaxyx()
    window.erase()
    width = cols - 1
    cyan, amber = colors
    heading = curses.A_BOLD | cyan

    def draw(y, x, text, width, style=0):
        if 0 <= y < rows and 0 <= x < cols - 1 and width > 0:
            try:
                window.addnstr(y, x, text, min(width, cols - x - 1), style)
            except curses.error:
                pass

    draw(0, 0, "JARVIS / FLIGHT DECK", width, heading)
    if cols >= 32:
        draw(0, width - 10, "LOCAL ONLY", 10)
    if cols < 40 or rows < 12:
        draw(1, 0, "Resize to 40x12 or larger", width)
        draw(rows - 1, 0, "Esc Back   Q Quit", width)
        window.refresh()
        return offset

    nav_row, x = 1, 0
    for i, name in enumerate(_VIEWS if cols >= 96 else _SHORT_VIEWS):
        active = _VIEWS[i] == view
        label = f"[{i} {name}]" if active else f"{i} {name}"
        if x + len(label) > width:
            nav_row, x = nav_row + 1, 0
        draw(nav_row, x, label, len(label), curses.A_REVERSE if active else 0)
        x += len(label) + 2
    top = nav_row + 2
    wide = cols >= 96 and rows >= 26
    medium = cols >= 72 and rows >= 22
    left = 26 if wide and view == "Home" else 0
    right = 26 if medium and view not in ("System", "Activity") else 0
    main = width - left - right

    if confirming:
        hints = ["PgUp/PgDn Preview"]
    elif composing:
        hints = ["Enter Submit", "Esc Cancel Locally" if pending else "Esc Leave Input", "PgUp/PgDn Scroll"]
    else:
        hints = ["Tab/Shift+Tab Switch View", "PgUp/PgDn Scroll", "R Refresh", "Enter Open/Compose",
                 "Esc Cancel Locally" if pending else "Esc Back", "Q Quit"]
    footer = []
    for hint in hints:
        if footer and len(footer[-1]) + len(hint) + 3 <= width:
            footer[-1] += "   " + hint
        else:
            footer.append(hint)
    notices = wrap(status, width) if status != "Ready" else []
    # Compact Home needs the heading, two Core lines, and the snapshot label.
    content_rows = 4 if view == "Home" and not medium and not confirming else 3
    notices = notices[:max(1, min(3, rows - top - len(footer) - content_rows))]
    if composing:
        footer.insert(0, "> " + draft[-(width - 2):])
    bottom = rows - len(footer) - len(notices)

    def rule(y, x, label, span):
        draw(y, x, (label + " ").ljust(span, "-"), span, heading)

    def pane(lines, x, span, y, scroll=0, *, cue=False):
        text = [part for line in lines for part in wrap(line, span, replace_whitespace=False,
                drop_whitespace=False) or [""]]
        capacity = max(1, bottom - y)
        clipped = cue and len(text) > capacity and capacity > 1
        capacity -= clipped
        end = max(0, len(text) - capacity)
        start = end if scroll < 0 else min(scroll, end)
        for row, line in enumerate(text[start:start + capacity], y):
            draw(row, x, line, span)
        if clipped:
            draw(bottom - 1, x, f"Lines {start + 1}-{min(start + capacity, len(text))}/{len(text)}", span, curses.A_DIM)
        return start

    if left:
        rule(top, 0, "4 System", 24)
        pane(system, 0, 24, top + 1)
    if right:
        label, content = ("7 Activity", activity) if left else ("4 System", system)
        rule(top, width - 24, label, 24)
        pane(content, width - 24, 24, top + 1)

    if view in ("Home", "Core") and not confirming:
        rule(top, left, "1 AI Core", main)
        if wide:
            for y, line in enumerate(_CORE, top + 1):
                draw(y, left, line.center(main), main, heading)
            draw(top + 6, left, "Local model".center(main), main)
            draw(top + 7, left, "Availability not checked".center(main), main)
            top += 9
        else:
            draw(top + 1, left, "+ (( J )) +  Local model", main, heading)
            draw(top + 2, left, "Availability not checked", main)
            top += 3
    if view == "Home" and not confirming and not medium:
        draw(top, left, f"4 System / {system[0]}", main, heading)
    elif view != "Core" or confirming:
        title = ("Confirmation" if confirming else {"Home": "2 Conversation / preview", "Chat": "2 Conversation",
                 "System": "4 System"}.get(view, view))
        rule(top, left, title, main)
        offset = pane(body, left, main, top + 1, offset, cue=True)
    for y, line in enumerate(notices, bottom):
        draw(y, 0, line, width, curses.A_BOLD | (amber if failed else 0))
    for y, line in enumerate(footer, bottom + len(notices)):
        draw(y, 0, line, width)
    window.refresh()
    return offset


def screen(window, settings):
    if os.tcgetpgrp(sys.stdin.fileno()) != os.getpgrp():
        raise OSError("Flight Deck requires a foreground interactive terminal")
    colors = _visual_colors()
    view = 0
    transcript = deque(maxlen=40)
    activity = deque(maxlen=8)
    system = ("Not checked",)
    refresh_failed = False
    detail = ()
    paths = ()
    listed = ()
    selected = offset = 0
    draft = ""
    composing = False
    filtering = False
    note_question = None
    confirmation = None
    job = None
    purpose = source = None
    status = "Ready"

    def report(label):
        from .app import run_report

        result = run_report(label)
        transcript.extend((result.title, *(line for title, lines in result.sections for line in (title, *lines))))

    def start(prompt, kind, path=None):
        nonlocal job, purpose, source, status
        if job:
            raise AskError("A model request is already pending.")
        if not settings.ask_enabled or is_disabled():
            raise AskError("Local model requests are disabled.")
        job = ModelRequest(prompt, settings.ask_timeout_seconds, memory=path is not None)
        purpose, source = kind, path
        status = "Waiting for local model"

    def preview(kind, target, text):
        nonlocal confirmation, offset, status
        curses.flushinp()  # Failure must not leave an armed confirmation.
        confirmation = kind, target, text
        offset = 0
        status = "Enter: run | Esc: cancel" if kind == "report" else "Fresh uppercase Y: confirm | Other key: cancel"

    with terminal_events(window, sys.stdin.fileno()) as wait:
        try:
            while not is_disabled():
                if confirmation:
                    kind, target, text = confirmation
                    body = (f"Matched report: {target}",) if kind == "report" else (
                        f"{'Destination' if kind == 'save' else 'Source'}: {target}",
                        "Exact preview (JSON string):", json.dumps(text))
                elif view in (0, 2):
                    body = tuple(transcript)
                elif view == 3:
                    body = detail or tuple(("> " if i == selected else "  ") + p for i, p in enumerate(paths)) or (
                        "R: list authorized paths. F: filter filenames.",)
                elif view == 4:
                    body = system
                elif view == 6:
                    body = ("VOICE", f"Muted: {'yes' if is_muted() else 'no'}",
                            f"Gaming mode: {'on' if is_gaming() else 'off'}", "Voice controls: jarvis tui")
                elif view == 7:
                    body = tuple(activity)
                else:
                    body = () if view == 1 else ("Planning tools remain available in jarvis tui.",)
                readings = system
                if refresh_failed:
                    readings = ((system[0].replace("Snapshot ", "Last known ", 1), *system[1:])
                                if len(system) > 1 else ("Refresh failed",))
                offset = _draw(window, _VIEWS[view], (readings if view == 4 and not confirmation else body)
                      or ("Enter to compose.",), readings, ("Current session", *activity),
                      f"Model pending | {status}" if job and status != "Waiting for local model" else status,
                      draft, offset, (composing or filtering) and not confirmation, colors=colors,
                      confirming=bool(confirmation), failed=refresh_failed and status.startswith("Refresh failed"),
                      pending=job is not None)
                try:
                    try:
                        key = wait(job)
                    except (AskError, OSError):
                        if job:
                            job.close()
                            job = None
                        raise
                    if is_disabled():
                        break
                    if isinstance(key, tuple):
                        job.close()
                        job = None
                        reply, = key
                        activity.append("Model reply received")
                        status = "Reply received"
                        if purpose == "route":
                            label = report_intent(reply)
                            if label:
                                preview("report", label, "")
                            else:
                                status = "No supported report matched."
                        else:
                            if source:
                                transcript.extend((f"Source: {source}", *_safe(reply).splitlines()[-39:]))
                            else:
                                transcript.extend(_safe(reply).splitlines()[-40:])
                            offset = -1
                        continue
                    if key == curses.KEY_RESIZE:
                        continue
                    if key in (curses.KEY_PPAGE, curses.KEY_NPAGE):
                        offset = max(0, offset + (-8 if key == curses.KEY_PPAGE else 8))
                        continue
                    if confirmation:
                        kind, target, text = confirmation
                        confirmation = None
                        status = "Cancelled"
                        if window.getmaxyx()[0] < 12 or window.getmaxyx()[1] < 40:
                            status = "Preview unavailable at this size; request cancelled."
                        elif kind == "report" and key in _ENTER:
                            report(target)
                            view, offset = 2, -1
                            status = "Report ready"
                        elif kind == "send" and key == "Y":
                            start(text, "ask", target)
                        elif kind == "save" and key == "Y":
                            publish_entry(settings.memory_root, target.removeprefix("entries/"), text)
                            activity.append("Memory entry saved")
                            status = f"Saved: {target}"
                        continue
                    if key == "\x1b" and job:
                        job.close()
                        job = None
                        status = "Request cancelled locally"
                        continue
                    if filtering:
                        if key == "\x1b" or key in _ENTER:
                            if key in _ENTER:
                                paths = tuple(path for path in listed if draft.casefold() in path.casefold())
                                selected, offset, detail = 0, 0, ()
                                status = f"{len(paths)} matching paths"
                            draft, filtering = "", False
                        elif key in ("\b", "\x7f", curses.KEY_BACKSPACE):
                            draft = draft[:-1]
                        elif isinstance(key, str) and key.isprintable() and len(draft) < 256:
                            draft += key
                        continue
                    if composing:
                        if key == "\x1b":
                            composing = False
                            note_question = None
                        elif key in _ENTER:
                            typed, draft, composing = draft.lstrip(), "", False
                            offset, view = 0, 2
                            if note_question:
                                snapshot, note_question = note_question, None
                                preview("send", snapshot.path, snapshot.message(typed))
                            elif label := REPORT_LOOKUP.get(typed.rstrip().casefold()):
                                report(label)
                                offset, status = -1, "Report ready"
                            elif typed:
                                if job:
                                    raise AskError("A model request is already pending.")
                                name = typed.split(maxsplit=1)[0].casefold()
                                text = typed[len(name):].removeprefix(" ")
                                if name == "/ask" and text.strip():
                                    start(text.rstrip(), "ask")
                                elif name == "/note" and text:
                                    note_question = select_snapshot(settings, text)
                                    composing, status = True, "Question about selected note:"
                                elif name == "/recall" and text:
                                    snapshot = select_snapshot(settings, text, recall=True)
                                    preview("send", snapshot.path, snapshot.message(text))
                                elif name == "/remember" and settings.memory_enabled and settings.memory_write_enabled:
                                    target, content = prepare_entry(text)
                                    preview("save", f"entries/{target}", content)
                                elif settings.routing_enabled and not typed.startswith("/"):
                                    start(report_prompt(typed.rstrip()), "route")
                                else:
                                    status = "Unsupported or disabled command."
                        elif key in ("\b", "\x7f", curses.KEY_BACKSPACE):
                            draft = draft[:-1]
                        elif isinstance(key, str) and key.isprintable() and len(draft) < 8400:
                            draft += key
                    elif key in ("q", "Q"):
                        return
                    elif key in ("r", "R"):
                        if view == 3:
                            listed = paths = browse_paths(settings)
                            selected, detail, offset = 0, (), 0
                            status = f"{len(paths)} available paths"
                        else:
                            try:
                                from .collectors import collect_snapshot

                                system = _metric_lines(collect_snapshot(datetime.now().astimezone()))
                            except (OSError, ValueError, ImportError) as exc:
                                refresh_failed = True
                                status = f"Refresh failed; R retry. {_safe(str(exc))}"
                            else:
                                refresh_failed = False
                                activity.append("Snapshot collected")
                                status = "Snapshot refreshed"
                    elif key in ("\t", curses.KEY_BTAB) or isinstance(key, str) and key in "01234567":
                        view = ((view + (1 if key == "\t" else -1)) % len(_VIEWS)
                                if key in ("\t", curses.KEY_BTAB) else int(key))
                        offset, detail = 0, ()
                    elif key == "\x1b":
                        view, detail, offset = (3 if detail else 0), (), 0
                    elif view == 3 and key in ("f", "F"):
                        draft, filtering, status = "", True, "Filter listed filenames:"
                    elif view == 3 and paths and key in (curses.KEY_UP, curses.KEY_DOWN):
                        selected = (selected + (1 if key == curses.KEY_DOWN else -1)) % len(paths)
                        offset = selected
                    elif key in _ENTER:
                        if view == 3 and paths:
                            snapshot = browse_snapshot(settings, paths[selected])
                            detail, offset = (snapshot.path, *snapshot.text.splitlines()), 0
                        else:
                            view, composing = 2, True
                except KeyboardInterrupt:
                    if job:
                        job.close()
                        job = None
                    confirmation, note_question, composing, filtering = None, None, False, False
                    status = "Cancelled locally"
                except (AskError, NoteError, OSError, ValueError, curses.error) as exc:
                    status = _safe(str(exc)) or "Operation failed"
        finally:
            if job:
                job.close()
