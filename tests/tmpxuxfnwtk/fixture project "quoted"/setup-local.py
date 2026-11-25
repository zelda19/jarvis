"""Opt-in local setup for Jarvis."""

import argparse
import json
import os
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=("launcher", "voice-config"))
    args = parser.parse_args()
    try:
        if args.target == "launcher":
            entry = Path(sys.prefix) / "bin/jarvis"
            if not entry.is_file() or not os.access(entry, os.X_OK):
                parser.error(f"expected an installed, executable entry point at {entry}")
            destination = Path.home() / ".local/bin/jarvis"
            destination.parent.mkdir(parents=True, exist_ok=True)
            try:
                destination.symlink_to(entry)
            except FileExistsError:
                if destination.is_symlink() and destination.readlink() == entry:
                    print(f"Already linked: {destination}")
                    return 0
                raise
        else:
            base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
            if not base.is_absolute():
                parser.error("voice-config requires an absolute XDG config directory")
            destination = base / "jarvis/config.toml"
            model = Path(__file__).resolve().parent / "models/voice/jarvis-medium.onnx"
            if not model.is_file() or not model.with_suffix(".onnx.json").is_file():
                parser.error(f"expected the local Piper model and matching .onnx.json at {model}")
            # TOML basic strings use JSON escapes except for literal DEL.
            path = json.dumps(str(model), ensure_ascii=False).replace("\x7f", r"\u007f")
            content = f"[voice]\nenabled = true\npiper_model = {path}\n".encode("utf-8")
            destination.parent.mkdir(parents=True, exist_ok=True)
            with destination.open("xb") as config:
                config.write(content)
    except FileExistsError as exc:
        parser.error(f"already exists; left unchanged: {exc.filename2 or exc.filename}")
    except (OSError, UnicodeError) as exc:
        parser.error(str(exc))

    print(f"Created: {destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
