"""Terminal entry point for JARVIS."""

import argparse
import re
import sys
from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from . import planner
from .config import KIND_PATTERN, ConfigError, Settings, load_settings
from .intent import REPORT_ALIASES, REPORT_LOOKUP as _SYSTEM_LOOKUP
from .personality import addressed_summary, greeting
from .speech import EVENT_PATTERN, Announcement, is_disabled, set_disabled, set_gaming, set_muted, speak
from .voice import VoiceError


_CHAT_COMMANDS = {
    **REPORT_ALIASES,
    "help": ("?",),
    "exit": ("quit",),
}
_CHAT_LOOKUP = {
    alias: command
    for command, aliases in _CHAT_COMMANDS.items()
    for alias in (command, *aliases)
}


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


def _chat_ask(question: str, settings: Settings, *, command: str = "/ask",
              source: str | None = None, memory: bool = False) -> None:
    if not settings.ask_enabled:
        print("/ask is disabled. Set [ask] enabled = true to opt in.", flush=True)
        return
    if not question:
        print("Usage: /ask <question>", flush=True)
        return

    from .ask import AskError, ask

    try:
        answer = ask(question, settings.ask_timeout_seconds, memory=memory)
        if source is not None:
            print(f"Source: {source}")
        print("".join(char if char.isprintable() or char in "\n\t" else "\uFFFD"
                      for char in answer), flush=True)
    except AskError as exc:
        print(f"jarvis: {command}: {exc}", file=sys.stderr)
    except KeyboardInterrupt:
        print(f"\njarvis: {command} cancelled", file=sys.stderr)


def _confirm_note(fd: int) -> bool:
    import os
    import termios
    import tty

    previous = termios.tcgetattr(fd)
    try:
        tty.setcbreak(fd, termios.TCSAFLUSH)
        return os.read(fd, 1) == b"Y"
    finally:
        termios.tcsetattr(fd, termios.TCSAFLUSH, previous)


def _foreground_terminal():
    import os

    return sys.stdin.isatty() and sys.stdout.isatty() and os.tcgetpgrp(sys.stdin.fileno()) == os.getpgrp()


def _chat_remember(text: str, settings: Settings) -> None:
    import json

    from .note import NoteError, prepare_entry, publish_entry

    if not (settings.memory_enabled and settings.memory_write_enabled and settings.memory_root):
        print("/remember is disabled. Enable [memory] and set write_enabled = true to opt in.", flush=True)
        return
    try:
        if not _foreground_terminal():
            raise NoteError("a foreground interactive terminal is required")
        name, content = prepare_entry(text)
        if is_disabled():
            return
        print(f"Destination: entries/{name}\nExact content (JSON string): {json.dumps(content)}\n"
              "Press uppercase Y to save; any other key cancels.", flush=True)
        if not _confirm_note(sys.stdin.fileno()) or is_disabled():
            print("/remember cancelled.", flush=True)
            return
        publish_entry(settings.memory_root, name, content)
        print(f"Saved: entries/{name}", flush=True)
    except (NoteError, OSError) as exc:
        print(f"jarvis: /remember: {exc}", file=sys.stderr)
    except KeyboardInterrupt:
        print("\njarvis: /remember interrupted; check the previewed destination before retrying", file=sys.stderr)


def _chat_note(command: str, argument: str, settings: Settings) -> None:
    import json

    from .note import NoteError, select_snapshot

    if not settings.ask_enabled:
        print(f"{command} is disabled. Set [ask] enabled = true to opt in.", flush=True)
        return
    if not argument:
        usage = "<exact relative path>" if command == "/note" else "<question>"
        print(f"Usage: {command} {usage}", flush=True)
        return
    try:
        if not _foreground_terminal():
            raise NoteError("a foreground interactive terminal is required")
        snapshot = select_snapshot(settings, argument, recall=command == "/recall")
        question = input("Question: ") if command == "/note" else argument
        path, message = snapshot.path, snapshot.message(question)
        if is_disabled():
            return
        confirmation = "Press uppercase Y to send; any other key cancels."
        print(f"Source: {path}\nExact message (JSON string): {json.dumps(message)}\n{confirmation}", flush=True)
        if not _confirm_note(sys.stdin.fileno()):
            print(f"{command} cancelled.", flush=True)
            return
        if not is_disabled():
            _chat_ask(message, settings, command=command, source=path, memory=True)
    except (NoteError, OSError) as exc:
        print(f"jarvis: {command}: {exc}", file=sys.stderr)
    except (KeyboardInterrupt, EOFError):
        print(f"\njarvis: {command} cancelled", file=sys.stderr)


def _route_report(line: str, settings: Settings) -> str | None:
    from .ask import AskError, ask
    from .intent import report_intent, report_prompt

    if not _foreground_terminal():
        print("Intent routing requires a foreground interactive terminal.", flush=True)
        return None
    try:
        prompt = report_prompt(line)
    except ValueError:
        print("Unsupported input. Type help for accepted queries.", flush=True)
        return None
    try:
        intent = report_intent(ask(prompt, settings.ask_timeout_seconds))
    except AskError as exc:
        print(f"jarvis: intent routing: {exc}", file=sys.stderr)
        return None
    if intent is None:
        print("No supported report matched. Rephrase or type help.", flush=True)
        return None
    if is_disabled():
        return None
    print(f"Matched report: {intent}. Enter: run | Esc: cancel", flush=True)
    if not _confirm_voice():
        print("Report cancelled.", flush=True)
        return None
    return intent if not is_disabled() else None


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
            line = input("jarvis> ").lstrip()
            if is_disabled():
                break
            if not line:
                continue
            name, *argument = line.split(maxsplit=1)
            name = name.casefold()
            if name == "/ask":
                _chat_ask(argument[0].rstrip() if argument else "", settings)
                continue
            if name == "/remember":
                _chat_remember(line[len(name):].removeprefix(" "), settings)
                continue
            if name in ("/note", "/recall"):
                value = argument[0] if argument else ""
                if name == "/note" and settings.memory_enabled and argument:
                    value = line[len(name):].removeprefix(" ")
                _chat_note(name, value, settings)
                continue
            typed = line.rstrip()
            line = typed.casefold()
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
                if settings.ask_enabled:
                    print("  /ask <question>: ask the local model (text only)")
                    source = "memory" if settings.memory_enabled else "synthetic"
                    print(f"  /note <exact relative path>: preview and ask about one {source} note")
                    print(f"  /recall <question>: select and preview one matching {source} note")
                if settings.memory_write_enabled:
                    print("  /remember <text>: preview and save one new Markdown entry")
                if settings.routing_enabled:
                    print("  Natural language: match a read-only report, then confirm with Enter")
            elif command is None:
                if settings.routing_enabled and not typed.startswith("/"):
                    try:
                        intent = _route_report(typed, settings)
                    except KeyboardInterrupt:
                        print("\nReport cancelled.", flush=True)
                        continue
                    if intent is not None:
                        result = _dispatch(intent, replace(settings, voice_enabled=False))
                        if result not in (0, 130):
                            return result
                else:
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
    terminal = commands.add_parser("tui", help="open the terminal control center")
    terminal.add_argument("--flight-deck", action="store_true", help="open the Flight Deck dashboard")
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

            if args.flight_deck:
                tui.run(settings, args.config, flight_deck=True)
            else:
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
