"""Isolated console-script fixture and offline Linux startup measurement."""

import hashlib
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]


def stage(base: Path) -> tuple[Path, Path, dict[str, str]]:
    project = base / 'fixture project "quoted"'
    entry = project / ".venv/bin/jarvis"
    entry.parent.mkdir(parents=True)
    entry.write_text(
        f"#!{sys.executable} -BS\n"
        "import os\n"
        "from jarvis import cli\n"
        "if os.environ.get('JARVIS_FIXTURE_DISPATCH'):\n"
        "    def dispatch(command, settings):\n"
        "        print(command, settings.voice_enabled, settings.piper_model, sep='\\n')\n"
        "        return 0\n"
        "    cli._dispatch = dispatch\n"
        "raise SystemExit(cli.main())\n",
        encoding="utf-8",
    )
    entry.chmod(0o700)
    home, xdg, cwd = (base / name for name in ("home", "xdg", "elsewhere"))
    for directory in (home, xdg, cwd):
        directory.mkdir()
    env = {
        "HOME": str(home),
        "XDG_CONFIG_HOME": str(xdg),
        "PATH": str(home / ".local/bin"),
        "PYTHONPATH": str(ROOT / "src"),
        "PYTHONNOUSERSITE": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "LC_ALL": "C",
    }
    return entry, cwd, env


def setup_command(setup: Path, prefix: Path, target: str) -> list[str]:
    # Simulate venv prefix detection without creating or installing into a venv.
    return [sys.executable, "-I", "-S", "-B", "-c",
            "import runpy, sys; sys.prefix = sys.argv.pop(1); "
            "runpy.run_path(sys.argv.pop(1), run_name='__main__')",
            str(prefix), str(setup), target]


def measure(mode: str) -> None:
    with TemporaryDirectory(dir=ROOT / "tests") as directory:
        entry, cwd, env = stage(Path(directory))
        command = [str(entry), "--help"]
        if mode == "after":
            setup = entry.parents[2] / "setup-local.py"
            setup.write_bytes((ROOT / setup.name).read_bytes())
            subprocess.run(setup_command(setup, entry.parents[1], "launcher"),
                           cwd=cwd, env=env, check=True)
            command[0] = "jarvis"
        print(sys.version.replace("\n", " "), sys.executable, flush=True)
        print("sample wall_ms user_ms system_ms peak_rss_KiB help_sha256")
        for sample in range(1, 8):
            start = perf_counter_ns()
            with subprocess.Popen(command, cwd=cwd, env=env, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT) as process:
                output = process.stdout.read()
                _, status, usage = os.wait4(process.pid, 0)
                wall = (perf_counter_ns() - start) / 1_000_000
                process.returncode = os.waitstatus_to_exitcode(status)
            if process.returncode or not output.startswith(b"usage: jarvis "):
                raise SystemExit(output.decode())
            print(f"{sample} {wall:.3f} {usage.ru_utime * 1000:.3f} "
                  f"{usage.ru_stime * 1000:.3f} {usage.ru_maxrss} {hashlib.sha256(output).hexdigest()}")


if __name__ == "__main__":
    if sys.argv[1:] not in (["before"], ["after"]):
        raise SystemExit("usage: launcher_fixture.py {before,after}")
    measure(sys.argv[1])
