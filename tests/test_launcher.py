import os
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from launcher_fixture import ROOT, setup_command, stage


class LauncherTests(unittest.TestCase):
    def setUp(self) -> None:
        fixture = self.enterContext(TemporaryDirectory(dir=ROOT / "tests"))
        self.base = Path(fixture)
        self.entry, self.cwd, self.env = stage(self.base)
        self.env["JARVIS_FIXTURE_DISPATCH"] = "1"
        self.project = self.entry.parents[2]
        self.setup = self.project / "setup-local.py"
        self.setup.write_bytes((ROOT / self.setup.name).read_bytes())
        self.launcher = Path(self.env["PATH"]) / "jarvis"
        self.config = Path(self.env["XDG_CONFIG_HOME"]) / "jarvis/config.toml"
        self.model = self.project / "models/voice/jarvis-medium.onnx"
        self.model.parent.mkdir(parents=True)
        self.model.touch()
        self.model.with_suffix(".onnx.json").touch()

    def run_command(self, *argv: str, code: int = 0) -> subprocess.CompletedProcess:
        result = subprocess.run(argv, cwd=self.cwd, env=self.env, text=True,
                                capture_output=True, timeout=10)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result

    def provision(self, target: str, code: int = 0, *, prefix: Path | None = None) -> subprocess.CompletedProcess:
        return self.run_command(*setup_command(self.setup, prefix or self.entry.parents[1], target), code=code)

    def test_all_commands_from_path_without_activation_and_opt_in_voice(self) -> None:
        self.provision("launcher")
        self.assertEqual(self.launcher.readlink(), self.entry)
        self.assertFalse(self.config.parent.exists())
        self.assertIn("Already linked", self.provision("launcher").stdout)
        for command in ("status", "health", "briefing"):
            self.assertEqual(self.run_command("jarvis", command).stdout, f"{command}\nFalse\nNone\n")

        self.provision("voice-config")
        before = self.config.read_bytes()
        self.assertIn("left unchanged", self.provision("voice-config", code=2).stderr)
        self.assertEqual(before, self.config.read_bytes())
        for command in ("status", "health", "briefing"):
            self.assertEqual(self.run_command("jarvis", command).stdout,
                             f"{command}\nTrue\n{self.model}\n")
            explicit = str(ROOT / "config.example.toml")
            self.assertEqual(self.run_command("jarvis", "--config", explicit, command).stdout,
                             f"{command}\nFalse\nNone\n")

    def test_external_prefix_wins_over_checkout_and_path_entries(self) -> None:
        prefix = self.base / "external venv"
        external = prefix / "bin/jarvis"
        external.parent.mkdir(parents=True)
        external.write_bytes(self.entry.read_bytes())
        external.chmod(0o700)
        self.env["PATH"] += os.pathsep + str(self.entry.parent)
        self.provision("launcher", prefix=prefix)
        self.assertEqual(self.launcher.readlink(), external)
        for command in ("status", "health", "briefing"):
            self.assertEqual(self.run_command("jarvis", command).stdout, f"{command}\nFalse\nNone\n")

    def test_invalid_xdg_and_explicit_configs_fail_before_dispatch(self) -> None:
        self.provision("launcher")
        self.config.parent.mkdir()
        explicit = self.cwd / "explicit.toml"
        self.config.write_text("[voice", encoding="utf-8")
        explicit.write_text('[voice]\nenabled = "yes"', encoding="utf-8")
        for args, path, error in (
            ((), self.config, "invalid TOML"),
            (("--config", explicit.name), Path(explicit.name), "voice.enabled must be true or false"),
        ):
            result = self.run_command("jarvis", *args, "health", code=2)
            self.assertEqual(result.stdout, "")
            self.assertIn(f"{path}: {error}", result.stderr)
            self.assertNotIn("Traceback", result.stderr)

    def test_home_config_fallback_with_empty_or_unset_xdg(self) -> None:
        self.provision("launcher")
        self.env.pop("XDG_CONFIG_HOME")
        self.provision("voice-config")
        self.assertTrue((Path(self.env["HOME"]) / ".config/jarvis/config.toml").is_file())
        self.env["XDG_CONFIG_HOME"] = ""
        self.assertEqual(self.run_command("jarvis", "briefing").stdout,
                         f"briefing\nTrue\n{self.model}\n")

    def test_dangling_destination_links_are_never_followed_or_replaced(self) -> None:
        missing = self.base / "missing"
        for target, destination in (("launcher", self.launcher), ("voice-config", self.config)):
            with self.subTest(target=target):
                destination.parent.mkdir(parents=True)
                destination.symlink_to(missing)
                self.assertIn("left unchanged", self.provision(target, code=2).stderr)
                self.assertEqual(destination.readlink(), missing)
                self.assertFalse(os.path.lexists(missing))

    def test_existing_files_are_preserved(self) -> None:
        for target, destination in (("launcher", self.launcher), ("voice-config", self.config)):
            with self.subTest(target=target):
                destination.parent.mkdir(parents=True)
                destination.write_bytes(b"user content")
                self.assertIn("left unchanged", self.provision(target, code=2).stderr)
                self.assertEqual(destination.read_bytes(), b"user content")

    def test_bad_prerequisites_do_not_create_destination_directories(self) -> None:
        prefix = self.base / "external venv"
        missing = prefix / "bin/jarvis"
        self.env["PATH"] += os.pathsep + str(self.entry.parent)
        for kind in ("missing", "directory"):
            with self.subTest(kind=kind):
                if kind == "directory":
                    missing.mkdir(parents=True)
                error = self.provision("launcher", code=2, prefix=prefix).stderr
                self.assertIn(f"expected an installed, executable entry point at {missing}", error)
                self.assertFalse(self.launcher.parent.exists())

        self.entry.chmod(0o600)
        self.assertIn("executable entry point", self.provision("launcher", code=2).stderr)
        self.assertFalse(self.launcher.parent.exists())
        self.env["XDG_CONFIG_HOME"] = "relative"
        self.assertIn("absolute XDG", self.provision("voice-config", code=2).stderr)
        self.assertFalse((self.cwd / "relative").exists())
