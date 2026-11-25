"""Terminal entry point for JARVIS."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from .config import ConfigError, Settings, load_settings
from .voice import VoiceError, speak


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

    if command == "briefing" and settings.voice_enabled:
        sys.stdout.flush()
        try:
            speak(report.speech_text(), settings.piper_model)
        except VoiceError as exc:
            print(f"jarvis: speech unavailable: {exc}", file=sys.stderr)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Parse arguments, validate settings, then dispatch the chosen command."""
    parser = argparse.ArgumentParser(prog="jarvis", description="Local system reports and briefings")
    parser.add_argument("--config", type=Path, help="use this TOML file instead of the XDG default")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status", help="show local system readings")
    commands.add_parser("health", help="show system warnings and unavailable readings")
    commands.add_parser("briefing", help="show a short system briefing")

    args = parser.parse_args(argv)
    try:
        settings = load_settings(args.config)
    except ConfigError as exc:
        print(f"jarvis: configuration error: {exc}", file=sys.stderr)
        return 2

    return _dispatch(args.command, settings)


if __name__ == "__main__":
    raise SystemExit(main())
