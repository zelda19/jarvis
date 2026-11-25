"""Run Phase 3 offline regressions or collect short-lived CLI resource samples."""

import os
import statistics
import subprocess
import sys
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def regressions(mode):
    def unexpected(*args, **kwargs):
        raise AssertionError("unmocked metrics call")

    psutil = ModuleType("psutil")
    psutil.Error = type("Error", (Exception,), {})
    for name in ("cpu_percent", "sensors_temperatures", "virtual_memory", "sensors_battery",
                 "disk_usage", "net_if_stats", "net_if_addrs"):
        setattr(psutil, name, unexpected)
    sys.modules["psutil"] = psutil
    loader = unittest.defaultTestLoader
    if mode == "focused":
        suite = loader.loadTestsFromNames(("test_schedule", "test_desktop", "test_speech_controls.PolicyTests"))
    else:
        suite = loader.discover(str(ROOT / "tests"), pattern="test_*.py")
    run = subprocess.run

    def isolated_run(argv, *args, **kwargs):
        if Path(argv[0]).name in {"loginctl", "busctl"}:
            raise AssertionError("unmocked logind call")
        return run(argv, *args, **kwargs)

    with patch.object(subprocess, "run", isolated_run):
        return int(not unittest.TextTestRunner(verbosity=2, failfast=True).run(suite).wasSuccessful())


def measure(base):
    config = Path(base) / "fixture.toml"
    config.write_text(
        "[voice]\nenabled = true\n[announcements]\nenabled = true\n[schedule]\nlogin_greeting = true\n",
        encoding="utf-8",
    )
    cases = {"login-check": ("login", "--check"), "login-trigger": ("login",)}
    samples = {name: [] for name in cases}
    fixture = ('from jarvis import desktop, cli; desktop.check = lambda **kw: "session-unavailable"; '
               'raise SystemExit(cli.main())')
    cmd = [sys.executable, "-S", "-B", "-c", fixture, "--config", str(config), "scheduled"]
    for attempt in range(7):
        for case in (tuple(cases) if not attempt % 2 else tuple(reversed(cases))):
            start = time.perf_counter_ns()
            with subprocess.Popen([*cmd, *cases[case]], cwd=base, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT) as process:
                output = process.stdout.read()
                _, status, usage = os.wait4(process.pid, 0)
                wall = (time.perf_counter_ns() - start) / 1_000_000
                process.returncode = os.waitstatus_to_exitcode(status)
            if process.returncode or output != b"scheduled: suppressed: session-unavailable\n":
                raise SystemExit(f"unexpected {case} result: {process.returncode}: {output!r}")
            samples[case].append((wall, 1000 * (usage.ru_utime + usage.ru_stime), usage.ru_maxrss))
    if Path(os.environ["XDG_STATE_HOME"]).exists():
        raise SystemExit("unexpected speech state")
    print(sys.version.split()[0], sys.executable)
    for name, rows in samples.items():
        wall, cpu, rss = zip(*rows)
        print(f"{name}: n={len(rows)}, median wall {statistics.median(wall):.3f} ms, "
              f"median CPU {statistics.median(cpu):.3f} ms, max RSS {max(rss)} KiB")
    return 0


def main():
    if sys.argv[1:] not in (["focused"], ["tests"], ["measure"]):
        raise SystemExit("usage: phase3_fixture.py {focused,tests,measure}")
    mode = sys.argv[1]
    sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "src")]
    with TemporaryDirectory(dir=ROOT / "tests") as base:
        os.environ.clear()
        os.environ.update(HOME=base, PATH=base, TMPDIR=base, PYTHONPATH=str(ROOT / "src"),
                          XDG_CONFIG_HOME=f"{base}/config", XDG_STATE_HOME=f"{base}/state",
                          XDG_RUNTIME_DIR=f"{base}/runtime", XDG_CACHE_HOME=f"{base}/cache",
                          XDG_DATA_HOME=f"{base}/data", LC_ALL="C")
        return measure(base) if mode == "measure" else regressions(mode)


if __name__ == "__main__":
    raise SystemExit(main())
