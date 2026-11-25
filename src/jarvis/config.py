"""Load and validate local settings without changing the filesystem."""

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path


class ConfigError(ValueError):
    """The selected configuration could not be read or validated."""


@dataclass(frozen=True)
class Settings:
    voice_enabled: bool = False
    piper_model: Path | None = None


def load_settings(path: Path | None = None) -> Settings:
    """Load an explicit or XDG config file; a missing file uses defaults."""
    if path is None:
        config_home = os.environ.get("XDG_CONFIG_HOME")
        base = Path(config_home) if config_home else Path.home() / ".config"
        path = base / "jarvis" / "config.toml"

    try:
        with path.open("rb") as file:
            data = tomllib.load(file)
    except FileNotFoundError:
        return Settings()
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        raise ConfigError(f"{path}: invalid TOML: {exc}") from exc
    except OSError as exc:
        raise ConfigError(f"{path}: could not read configuration: {exc.strerror}") from exc

    if data.keys() - {"voice"}:
        raise ConfigError(f"{path}: only the [voice] section is supported")
    voice = data.get("voice", {})
    if not isinstance(voice, dict):
        raise ConfigError(f"{path}: voice must be a TOML table")
    if voice.keys() - {"enabled", "piper_model"}:
        raise ConfigError(f"{path}: [voice] only accepts enabled and piper_model")

    enabled = voice.get("enabled", False)
    if not isinstance(enabled, bool):
        raise ConfigError(f"{path}: voice.enabled must be true or false")

    model = voice.get("piper_model")
    if model is None:
        return Settings(voice_enabled=enabled)
    if not isinstance(model, str) or not model.strip() or "\0" in model:
        raise ConfigError(f"{path}: voice.piper_model must be a non-empty file path")
    return Settings(voice_enabled=enabled, piper_model=path.parent / model)
