import io
import os
import re
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from jarvis.cli import main
from jarvis.config import ConfigError, Settings, load_settings


class CliConfigTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.home = self.root / "home"
        self.xdg = self.root / "xdg"
        env = patch.dict(os.environ, {"HOME": str(self.home), "XDG_CONFIG_HOME": str(self.xdg)})
        env.start()
        self.addCleanup(env.stop)

    def write_config(self, path: Path, content: str) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def test_help_lists_commands_without_loading_config(self) -> None:
        output = io.StringIO()
        with redirect_stdout(output), patch("jarvis.cli.load_settings") as load:
            with self.assertRaises(SystemExit) as exit_info:
                main(["--help"])
        self.assertEqual(exit_info.exception.code, 0)
        load.assert_not_called()
        for command in ("status", "health", "briefing", "announce", "mute", "unmute"):
            self.assertIn(command, output.getvalue())

    def test_routes_every_command_with_default_settings(self) -> None:
        for command in ("status", "health", "briefing"):
            with self.subTest(command=command), patch("jarvis.cli._dispatch", return_value=0) as dispatch:
                self.assertEqual(main([command]), 0)
                dispatch.assert_called_once_with(command, Settings(voice_enabled=False))

    def test_explicit_path_overrides_xdg_and_model_is_relative_to_config(self) -> None:
        self.write_config(self.xdg / "jarvis/config.toml", "[voice]\nenabled = false")
        explicit = self.write_config(
            self.root / "explicit/config.toml",
            '[voice]\nenabled = true\npiper_model = "model.onnx"',
        )
        with patch("jarvis.cli._dispatch", return_value=0) as dispatch:
            self.assertEqual(main(["--config", str(explicit), "briefing"]), 0)
        dispatch.assert_called_once_with("briefing", Settings(True, explicit.parent / "model.onnx"))

    def test_xdg_config_is_used_when_set(self) -> None:
        self.write_config(self.xdg / "jarvis/config.toml", "[voice]\nenabled = true")
        self.assertEqual(load_settings(), Settings(voice_enabled=True))

    def test_home_fallback_when_xdg_is_unset_or_empty(self) -> None:
        self.write_config(self.home / ".config/jarvis/config.toml", "[voice]\nenabled = true")
        for xdg_value in (None, ""):
            with self.subTest(xdg_value=xdg_value):
                if xdg_value is None:
                    os.environ.pop("XDG_CONFIG_HOME", None)
                else:
                    os.environ["XDG_CONFIG_HOME"] = xdg_value
                self.assertEqual(load_settings(), Settings(voice_enabled=True))

    def test_missing_explicit_file_uses_defaults_not_xdg(self) -> None:
        self.write_config(self.xdg / "jarvis/config.toml", "[voice]\nenabled = true")
        self.assertEqual(load_settings(self.root / "missing.toml"), Settings())

    def test_example_config_keeps_voice_off(self) -> None:
        example = Path(__file__).resolve().parents[1] / "config.example.toml"
        self.assertTrue(example.is_file())
        self.assertEqual(load_settings(example), Settings())

    def test_invalid_config_exits_before_dispatch(self) -> None:
        for content, message in (
            ("[voice", "invalid TOML"),
            ("voice = true", "voice must be a TOML table"),
            ('[voice]\nenabled = "yes"', "voice.enabled must be true or false"),
            ('[voice]\npiper_model = " "', "voice.piper_model must be a non-empty file path"),
            ("[voice]\nenabeld = true", "only accepts enabled and piper_model"),
            ("[unsupported]", "unsupported configuration section"),
            ('[voice_input]\npython = "python"', "[voice_input] requires nonblank python and model paths"),
            ("announcements = true", "[announcements] must be a table"),
            ('[announcements]\nenabled = "yes"', "enabled must be true or false"),
            ('[announcements]\nquiet_start = "22:00"', "must both be quoted HH:MM"),
            ('[announcements]\nquiet_start = "24:00"\nquiet_end = "07:00"', "must both be quoted HH:MM"),
            ('[announcements]\nquiet_start = "07:00"\nquiet_end = "07:00"', "must differ"),
            ("[announcements.cooldowns]\nbriefing = true", "integer seconds"),
            ("[announcements.cooldowns]\nbriefing = 86401", "integer seconds"),
            ("[announcements.cooldowns]\nBriefing = 10", "lowercase kinds"),
        ):
            with self.subTest(content=content):
                path = self.write_config(self.root / "bad.toml", content)
                errors = io.StringIO()
                with redirect_stderr(errors), patch("jarvis.cli._dispatch") as dispatch:
                    self.assertEqual(main(["--config", str(path), "briefing"]), 2)
                dispatch.assert_not_called()
                self.assertIn(str(path), errors.getvalue())
                self.assertIn(message, errors.getvalue())
                self.assertNotIn("Traceback", errors.getvalue())

    def test_optional_preferred_address_and_validation(self):
        self.assertEqual(load_settings(self.root / "missing.toml").address, "sir")
        path = self.write_config(self.root / "custom.toml", '[personality]\naddress = "  Captain Reyes  "')
        self.assertEqual(load_settings(path).address, "Captain Reyes")
        for i, (content, message) in enumerate((
            ('personality = true', "[personality]"),
            ('[personality]\nunknown = true', "[personality]"),
            ('[personality]\naddress = 2', "personality.address"),
            ('[personality]\naddress = " "', "personality.address"),
            ('[personality]\naddress = "Captain\\nReyes"', "personality.address"),
            ('[personality]\naddress = "Captain\\u2028Reyes"', "personality.address"),
        )):
            with self.subTest(content=content):
                invalid = self.write_config(self.root / f"invalid-{i}.toml", content)
                with self.assertRaisesRegex(ConfigError, re.escape(message)):
                    load_settings(invalid)

    def test_load_announcement_settings(self) -> None:
        path = self.write_config(
            self.root / "auto.toml",
            '[voice]\nenabled = true\n[announcements]\nenabled = true\n'
            'quiet_start = "22:00"\nquiet_end = "07:30"\n[announcements.cooldowns]\nbriefing = 0\n',
        )
        self.assertEqual(load_settings(path), Settings(True, None, True, (1320, 450), {"briefing": 0}))

    def test_invalid_announcement_arguments_do_not_load_settings(self) -> None:
        for kind, key, text in (("INVALID", "ok", "hi"), ("briefing", "bad id", "hi"), ("briefing", "ok", " ")):
            with (
                self.subTest(kind=kind, key=key, text=text),
                redirect_stderr(io.StringIO()),
                patch("jarvis.cli.load_settings") as load,
                self.assertRaises(SystemExit) as raised,
            ):
                main(["announce", kind, key, text])
            self.assertEqual(raised.exception.code, 2)
            load.assert_not_called()
