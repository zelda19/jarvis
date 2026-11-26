"""Terminal entry point for JARVIS."""

import argparse
import re
import sys
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from . import planner
from .config import KIND_PATTERN, ConfigError, Settings, load_settings
from .personality import addressed_summary, greeting
from .speech import EVENT_PATTERN, Announcement, is_disabled, set_disabled, set_gaming, set_muted, speak
from .voice import VoiceError


_CHAT_COMMANDS = {
    "status": ("show system status",),
    "health": ("how healthy is my system",),
    "briefing": ("give me a briefing",),
    "battery": ("what's my battery percentage",),
    "temperature": ("temp", "what's the cpu temperature"),
    "memory": ("ram", "how much memory am i using"),
    "storage": ("disk", "how much storage is free"),
    "time": ("what time is it",),
    "help": ("?",),
    "exit": ("quit",),
}
_CHAT_LOOKUP = {
    alias: command
    for command, aliases in _CHAT_COMMANDS.items()
    for alias in (command, *aliases)
}
_SYSTEM_LOOKUP = {alias: intent for alias, intent in _CHAT_LOOKUP.items() if intent not in {"help", "exit"}}


def _confirm_voice():
    import os
    import termios
    import tty

    fd = sys.stdin.fileno()
    previous = termios.tcgetattr(fd)
    try:
        tty.setcbreak(fd, termios.TCSAFLUSH)
        return os.read(fd, 1) in (b"\r", b"\n")
    finally:
        termios.tcsetattr(fd, termios.TCSAFLUSH, previous)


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

    sys.stdout.flush()
    if settings.voice_enabled:
        return _speech(addressed_summary(report.speech_text, settings.address), settings)
    return 0


def _chat(settings: Settings) -> int:
    try:
        if is_disabled():
            return _chat_disabled()
        opening = f"{greeting(datetime.now().hour)}, {settings.address}. How may I assist you?"
        print(opening, flush=True)
        if settings.voice_enabled:
            _speech(opening, settings)
        print("Type help for accepted queries or exit to leave.")
        while not is_disabled():
            line = input("jarvis> ").strip().casefold()
            if is_disabled():
                break
            if not line:
                continue
            if line == "/voice":
                from .voice_check import recognize

                if not sys.stdin.isatty():
                    print("Voice input requires an interactive terminal.")
                    continue
                preview, command = recognize(settings, lambda message: print(message, flush=True))
                print(preview, flush=True)
                if command not in _SYSTEM_LOOKUP.values():
                    continue
                print(f"Matched: {command}. Enter: run | Esc: cancel", flush=True)
                if not _confirm_voice():
                    continue
                if is_disabled():
                    break
            else:
                command = _CHAT_LOOKUP.get(line)
            if command == "exit":
                return 0
            if command == "help":
                print("Accepted inputs:")
                for name, aliases in _CHAT_COMMANDS.items():
                    print(f"  {name}: {', '.join(aliases)}")
                if settings.vosk_python is not None:
                    print("  /voice: capture one USB voice request")
            elif command is None:
                print("Unsupported input. Type help for accepted queries.")
            else:
                result = _dispatch(command, settings)
                if result not in (0, 130):  # Speech cancellation is local to the reply.
                    return result
        return _chat_disabled()
    except EOFError:
        print()
    except KeyboardInterrupt:
        print()
        return 130
    except OSError as exc:
        print(f"jarvis: chat unavailable: {exc}", file=sys.stderr)
        return 1
    return 0


def _chat_disabled() -> int:
    print("jarvis: disabled; run jarvis enable to open chat.", file=sys.stderr)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Parse arguments, validate settings, then dispatch the chosen command."""
    parser = argparse.ArgumentParser(prog="jarvis", description="Local system reports and briefings")
    parser.add_argument("--config", type=Path, help="use this TOML file instead of the XDG default")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status", help="show local system readings")
    commands.add_parser("health", help="show system warnings and unavailable readings")
    commands.add_parser("briefing", help="show a short system briefing")
    commands.add_parser("chat", help="open a prompt for typed system queries")
    commands.add_parser("tui", help="open the terminal control center")
    commands.add_parser("mic-check", help="run one bounded USB microphone diagnostic")
    voice_check = commands.add_parser("voice-check", help="recognize one USB utterance without running it")
    voice_check.add_argument("--model", type=Path, required=True, help="path to the extracted local Vosk model")
    voice_check.add_argument("--grammar", action="store_true", help="restrict decoding to existing report phrases")
    planner.add_commands(commands)
    commands.add_parser("enable", help="remove the master blocker without starting speech")
    commands.add_parser("disable", help="block chat and new speech")
    commands.add_parser("state", help="show whether Jarvis is enabled or disabled")
    commands.add_parser("mute", help="block new microphone capture and speech without changing config")
    commands.add_parser("unmute", help="restore configured voice input and speech")
    gaming = commands.add_parser("gaming", help="block or restore automatic speech policy without changing config")
    gaming.add_argument("mode", choices=("on", "off"))
    announce = commands.add_parser("announce", help="try one opt-in automatic announcement")
    announce.add_argument("kind", help="announcement kind used for cooldowns")
    announce.add_argument("event_id", help="stable event ID used for deduplication")
    announce.add_argument("text", help="short text to speak if eligible")
    announce.add_argument("--session-json", help="deprecated; ignored (logind is checked directly)")
    scheduled = commands.add_parser("scheduled", help="handle one installed login or timer trigger")
    scheduled.add_argument("trigger", nargs="?", choices=("login", "morning", "evening"))
    checks = scheduled.add_mutually_exclusive_group()
    checks.add_argument("--check", action="store_true", help="evaluate a trigger without writing state or speaking")
    checks.add_argument("--desktop-check", action="store_true", help="check logind eligibility without a trigger")

    args = parser.parse_args(argv)
    if args.command == "mic-check":
        from .mic import run

        return run()
    if args.command == "voice-check":
        from .voice_check import run

        return run(args.model, _SYSTEM_LOOKUP, grammar=args.grammar)
    if args.command == "plan":
        return planner.run(args)
    if args.command == "scheduled" and args.desktop_check == (args.trigger is not None):
        scheduled.error("supply either a trigger or --desktop-check")
    if args.command in {"mute", "unmute", "gaming", "enable", "disable", "state"}:
        try:
            if args.command == "gaming":
                set_gaming(args.mode == "on")
            elif args.command == "state":
                print("disabled" if is_disabled() else "enabled")
            elif args.command in {"enable", "disable"}:
                set_disabled(args.command == "disable")
            else:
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

    if args.command == "chat":
        return _chat(settings)
    if args.command == "tui":
        try:
            from . import tui

            tui.run(settings, args.config)
        except (ImportError, OSError) as exc:
            print(f"jarvis: terminal control center unavailable: {exc}", file=sys.stderr)
            return 1
        except KeyboardInterrupt:
            return 130
        return 0
    if args.command == "announce":
        return _speech(args.text, settings, Announcement(args.kind, args.event_id))
    if args.command == "scheduled":
        if args.desktop_check:
            from .desktop import check

            try:
                result = check()
                print(f"scheduled: desktop: {result if isinstance(result, str) else 'session-eligible'}")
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
