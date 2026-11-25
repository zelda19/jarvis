"""Terminal entry point for JARVIS."""

import argparse
import re
import sys
from collections.abc import Sequence
from pathlib import Path

from .config import KIND_PATTERN, ConfigError, Settings, load_settings
from .speech import EVENT_PATTERN, Announcement, set_muted, speak
from .voice import VoiceError


def _speech(text: str, settings: Settings, event: Announcement | None = None) -> int:
    try:
        if event is None:
            speak(text, settings)
        else:
            speak(text, settings, event)
    except VoiceError as exc:
        print(f"jarvis: speech unavailable: {exc}", file=sys.stderr)
    except KeyboardInterrupt:
        print("jarvis: speech cancelled", file=sys.stderr)
        return 130
    return 0


def _dispatch(command: str, settings: Settings) -> int:
    # Keep help and configuration validation available without report dependencies.
    try:
        from rich.console import Console

        from .app import run_report
    except ModuleNotFoundError as exc:
        if exc.name not in {"psutil", "rich"}:
            raise
        print(f"jarvis: missing dependency {exc.name}; install the project dependencies", file=sys.stderr)
        return 1

    report = run_report(command)
    console = Console()
    console.print(report.title, style="bold", markup=False, highlight=False)
    for heading, lines in report.sections:
        console.print(f"\n{heading}", style="bold", markup=False, highlight=False)
        for line in lines:
            console.print(line, markup=False, highlight=False)

    if settings.voice_enabled:
        sys.stdout.flush()
        return _speech(report.speech_text, settings)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Parse arguments, validate settings, then dispatch the chosen command."""
    parser = argparse.ArgumentParser(prog="jarvis", description="Local system reports and briefings")
    parser.add_argument("--config", type=Path, help="use this TOML file instead of the XDG default")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status", help="show local system readings")
    commands.add_parser("health", help="show system warnings and unavailable readings")
    commands.add_parser("briefing", help="show a short system briefing")
    commands.add_parser("mute", help="silence future speech without changing config")
    commands.add_parser("unmute", help="restore configured speech")
    announce = commands.add_parser("announce", help="try one opt-in automatic announcement")
    announce.add_argument("kind", help="announcement kind used for cooldowns")
    announce.add_argument("event_id", help="stable event ID used for deduplication")
    announce.add_argument("text", help="short text to speak if eligible")
    announce.add_argument("--session-json", default="", help="fresh local session observation")
    scheduled = commands.add_parser("scheduled", help="handle one installed login or timer trigger")
    scheduled.add_argument("trigger", nargs="?", choices=("login", "morning", "evening"))
    checks = scheduled.add_mutually_exclusive_group()
    checks.add_argument("--check", action="store_true", help="evaluate a trigger without writing state or speaking")
    checks.add_argument("--desktop-check", action="store_true", help="check desktop compatibility without a trigger")

    args = parser.parse_args(argv)
    if args.command == "scheduled" and args.desktop_check == (args.trigger is not None):
        scheduled.error("supply either a trigger or --desktop-check")
    if args.command in {"mute", "unmute"}:
        try:
            set_muted(args.command == "mute")
        except OSError as exc:
            print(f"jarvis: speech state: {exc}", file=sys.stderr)
            return 1
        return 0
    if args.command == "announce" and (
        not re.fullmatch(KIND_PATTERN, args.kind) or not re.fullmatch(EVENT_PATTERN, args.event_id)
        or not args.text.strip() or len(args.text) > 512
    ):
        announce.error("expected a lowercase kind (1–32), an event ID (1–128), and nonblank text (up to 512)")
    try:
        settings = load_settings(args.config)
    except ConfigError as exc:
        if args.command == "scheduled":
            print("scheduled: suppressed: invalid-config", file=sys.stderr)
        else:
            print(f"jarvis: configuration error: {exc}", file=sys.stderr)
        return 2

    if args.command == "announce":
        return _speech(args.text, settings, Announcement(args.kind, args.event_id, args.session_json))
    if args.command == "scheduled":
        if args.desktop_check:
            from .desktop import desktop_reason

            try:
                print(f"scheduled: desktop: {desktop_reason(settings)}")
            except KeyboardInterrupt:
                return 130
            return 0
        from .schedule import run

        try:
            reason = run(args.trigger, settings, check=args.check)
        except (OSError, VoiceError):
            reason = "runtime-unavailable"
        except KeyboardInterrupt:
            return 130
        if reason:
            print(f"scheduled: suppressed: {reason}")
        elif args.check:
            print("scheduled: preflight clear (lock/history not checked)")
        return 0
    return _dispatch(args.command, settings)


if __name__ == "__main__":
    raise SystemExit(main())
