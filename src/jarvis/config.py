"""Load and validate local settings without changing the filesystem."""

import os
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

HISTORY_SECONDS = 24 * 60 * 60
KIND_PATTERN = r"[a-z][a-z0-9_-]{0,31}"
ASK_TIMEOUT_SECONDS = 30.0
MAX_MEMORY_RECALL_PATHS = 32


class ConfigError(ValueError):
    """The selected configuration could not be read or validated."""


@dataclass(frozen=True)
class Settings:
    voice_enabled: bool = False
    piper_model: Path | None = None
    announcements_enabled: bool = False
    quiet_hours: tuple[int, int] | None = None
    cooldowns: dict[str, int] = field(default_factory=dict)
    login_greeting: bool = False
    morning: str | None = None
    evening: str | None = None
    address: str = "sir"
    vosk_python: Path | None = None
    vosk_model: Path | None = None
    ask_enabled: bool = False
    routing_enabled: bool = False
    ask_timeout_seconds: float = ASK_TIMEOUT_SECONDS
    memory_enabled: bool = False
    memory_root: Path | None = None
    memory_recall_paths: tuple[str, ...] = ()
    memory_write_enabled: bool = False


def _canonical_components(path: str) -> bool:
    return path.isprintable() and "\\" not in path and all(
        part not in ("", ".", "..") and part == part.strip() for part in path.split("/")
    )


def valid_memory_note_path(path: object) -> bool:
    return (isinstance(path, str) and path.endswith(".md") and _canonical_components(path)
            and len(path.encode("utf-8")) <= 4096)


def _memory_settings(data: object) -> tuple[bool, Path | None, tuple[str, ...], bool]:
    if not isinstance(data, dict) or data.keys() - {"enabled", "root", "recall_paths", "write_enabled"}:
        raise ValueError("[memory] must be a table with only enabled, root, recall_paths, and write_enabled")
    enabled = data.get("enabled", False)
    if not isinstance(enabled, bool):
        raise ValueError("memory.enabled must be true or false")
    root = data.get("root")
    if root is None:
        if enabled:
            raise ValueError("memory.enabled requires an explicit memory.root")
    else:
        if isinstance(root, str) and root.startswith("~/"):
            home = os.environ.get("HOME", "")
            root = home + root[1:] if home.startswith("/") and _canonical_components(home[1:]) else ""
        if not isinstance(root, str) or not root.startswith("/") or not _canonical_components(root[1:]):
            raise ValueError("memory.root must be a canonical absolute or ~/ directory path")
        root = Path(root)
    paths = data.get("recall_paths", [])
    if (not isinstance(paths, list) or len(paths) > MAX_MEMORY_RECALL_PATHS
            or not all(valid_memory_note_path(path) for path in paths) or len(set(paths)) != len(paths)):
        raise ValueError("memory.recall_paths must be an array of up to 32 unique canonical relative Markdown paths")
    write_enabled = data.get("write_enabled", False)
    if not isinstance(write_enabled, bool) or (write_enabled and not enabled):
        raise ValueError("memory.write_enabled must be boolean and requires memory.enabled when true")
    if write_enabled and len(paths) == MAX_MEMORY_RECALL_PATHS:
        raise ValueError("memory.write_enabled requires at least one free recall slot")
    return enabled, root, tuple(paths), write_enabled


def _minute(value: object) -> int:
    if not _valid_time(value):
        raise ValueError("quiet_start and quiet_end must both be quoted HH:MM (00:00–23:59)")
    return int(value[:2]) * 60 + int(value[3:])


def _valid_time(value: object) -> bool:
    return isinstance(value, str) and re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", value) is not None


def _validate_legacy_game_names(data: dict, key: str, limit: int) -> None:
    values = data.get(key, [])
    if not isinstance(values, list) or len(values) > 64 or any(
        not isinstance(value, str) or not value.strip() or not value.isprintable()
        or len(value.encode("utf-8")) > limit for value in values
    ):
        raise ValueError(f"schedule.{key} must be an array of up to 64 nonblank printable strings (max {limit} UTF-8 bytes each)")


def _announcement_settings(data: object) -> tuple[bool, tuple[int, int] | None, dict[str, int]]:
    if not isinstance(data, dict) or data.keys() - {"enabled", "quiet_start", "quiet_end", "cooldowns"}:
        raise ValueError("[announcements] must be a table with only enabled, quiet_start, quiet_end, and cooldowns")
    enabled = data.get("enabled", False)
    if not isinstance(enabled, bool):
        raise ValueError("enabled must be true or false")
    quiet = None
    if "quiet_start" in data or "quiet_end" in data:
        quiet = (_minute(data.get("quiet_start")), _minute(data.get("quiet_end")))
        if quiet[0] == quiet[1]:
            raise ValueError("quiet_start and quiet_end must differ")
    cooldowns = data.get("cooldowns", {})
    if not isinstance(cooldowns, dict) or len(cooldowns) > 32 or any(
        not re.fullmatch(KIND_PATTERN, kind)
        or type(seconds) is not int or not 0 <= seconds <= HISTORY_SECONDS
        for kind, seconds in cooldowns.items()
    ):
        raise ValueError("cooldowns must map up to 32 lowercase kinds to integer seconds (0–86400)")
    return enabled, quiet, cooldowns


def config_path() -> Path:
    """Return the default configuration path."""
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "jarvis/config.toml"


def load_settings(path: Path | None = None) -> Settings:
    """Load an explicit or XDG config file; a missing file uses defaults."""
    path = config_path() if path is None else path
    try:
        with path.open("rb") as file:
            data = tomllib.load(file)
    except FileNotFoundError:
        return Settings()
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        raise ConfigError(f"{path}: invalid TOML: {exc}") from exc
    except OSError as exc:
        raise ConfigError(f"{path}: could not read configuration: {exc.strerror}") from exc

    if data.keys() - {"voice", "announcements", "schedule", "personality", "voice_input", "ask", "memory"}:
        raise ConfigError(f"{path}: unsupported configuration section")
    try:
        memory_enabled, memory_root, memory_paths, memory_write_enabled = _memory_settings(data.get("memory", {}))
    except ValueError as exc:
        raise ConfigError(f"{path}: {exc}") from exc
    ask = data.get("ask", {})
    if not isinstance(ask, dict) or ask.keys() - {"enabled", "timeout_seconds", "routing_enabled"}:
        raise ConfigError(f"{path}: [ask] must be a table with only enabled, timeout_seconds, and routing_enabled")
    ask_enabled = ask.get("enabled", False)
    if not isinstance(ask_enabled, bool):
        raise ConfigError(f"{path}: ask.enabled must be true or false")
    routing_enabled = ask.get("routing_enabled", False)
    if not isinstance(routing_enabled, bool) or (routing_enabled and not ask_enabled):
        raise ConfigError(f"{path}: ask.routing_enabled must be boolean and requires ask.enabled when true")
    ask_timeout = ask.get("timeout_seconds", ASK_TIMEOUT_SECONDS)
    if type(ask_timeout) not in (int, float) or not 0 < ask_timeout <= 300:
        raise ConfigError(f"{path}: ask.timeout_seconds must be a number greater than 0 and at most 300")
    voice_input = data.get("voice_input")
    recognizer = (None, None)
    if voice_input is not None:
        if not isinstance(voice_input, dict) or set(voice_input) != {"python", "model"} or any(
            not isinstance(value, str) or not value.strip() or not value.isprintable()
            for value in voice_input.values()
        ):
            raise ConfigError(f"{path}: [voice_input] requires nonblank python and model paths")
        recognizer = tuple((path.parent / voice_input[key]).absolute() for key in ("python", "model"))
    personality = data.get("personality", {})
    if not isinstance(personality, dict) or personality.keys() - {"address"}:
        raise ConfigError(f"{path}: [personality] must be a table with only address")
    address = personality.get("address", "sir")
    if not isinstance(address, str) or not address.isprintable() or not address.strip():
        raise ConfigError(f"{path}: personality.address must be a nonblank printable single-line string")
    voice = data.get("voice", {})
    if not isinstance(voice, dict):
        raise ConfigError(f"{path}: voice must be a TOML table")
    if voice.keys() - {"enabled", "piper_model"}:
        raise ConfigError(f"{path}: [voice] only accepts enabled and piper_model")

    enabled = voice.get("enabled", False)
    if not isinstance(enabled, bool):
        raise ConfigError(f"{path}: voice.enabled must be true or false")

    model = voice.get("piper_model")
    if model is not None and (not isinstance(model, str) or not model.strip() or "\0" in model):
        raise ConfigError(f"{path}: voice.piper_model must be a non-empty file path")
    try:
        automatic, quiet, cooldowns = _announcement_settings(data.get("announcements", {}))
    except ValueError as exc:
        raise ConfigError(f"{path}: announcements: {exc}") from exc
    schedule = data.get("schedule", {})
    if not isinstance(schedule, dict) or schedule.keys() - {
        "login_greeting", "morning", "evening", "game_app_ids", "game_process_names",
    }:
        raise ConfigError(f"{path}: [schedule] only accepts login_greeting, morning, evening, game_app_ids, and game_process_names")
    login = schedule.get("login_greeting", False)
    if not isinstance(login, bool):
        raise ConfigError(f"{path}: schedule.login_greeting must be true or false")
    for slot in ("morning", "evening"):
        if slot in schedule and not _valid_time(schedule[slot]):
            raise ConfigError(f"{path}: schedule.{slot} must be quoted HH:MM (00:00–23:59)")
    morning, evening = schedule.get("morning"), schedule.get("evening")
    if morning is not None and morning == evening:
        raise ConfigError(f"{path}: schedule.morning and schedule.evening must differ")
    try:
        _validate_legacy_game_names(schedule, "game_app_ids", 255)
        _validate_legacy_game_names(schedule, "game_process_names", 15)
    except ValueError as exc:
        raise ConfigError(f"{path}: {exc}") from exc
    return Settings(enabled, path.parent / model if model is not None else None,
                    automatic, quiet, cooldowns, login, morning, evening, address.strip(), *recognizer,
                    ask_enabled=ask_enabled, ask_timeout_seconds=ask_timeout,
                    routing_enabled=routing_enabled,
                    memory_enabled=memory_enabled, memory_root=memory_root, memory_recall_paths=memory_paths,
                    memory_write_enabled=memory_write_enabled)
