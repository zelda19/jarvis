# v0.2 Phase 1 verification

This is historical evidence. The user later confirmed the remaining fresh-shell
status, health and explicit override checks; see the [Phase 1 closure](06-plan.md#v02-phase-1-simpler-cli-launcher).

## Offline startup baseline and comparison

Historical samples from the checkout root, before the original launcher change
and then after (both runs predate correction attempt 1):

```sh
/usr/sbin/python -I -B tests/launcher_fixture.py before
/usr/sbin/python -I -B tests/launcher_fixture.py after
```

The workload is the pre-existing CLI's `--help`. Both runs use the same
synthetic console entry script calling `jarvis.cli.main`, source via
`PYTHONPATH`, and `/usr/sbin/python` 3.14.10 (GCC 16.2.1). There is no `.venv` in
the verification checkout, so this is an entry-point fixture, not a venv
benchmark. Both runs isolate HOME, XDG config, `PATH`, and a non-root cwd under
`tests/`. The baseline executes the fixture entry script by absolute path; the
comparison resolves `jarvis` via the setup-created symlink on fixture `PATH`.
Setup itself is not timed. All 14 exit codes were zero and the captured help
output had the same SHA-256 on every run
(`8515c2afd701daa46b7fe44f3d7621dee1a93c20c78d28db9c563eee4a97253f`).

Wall time is spawn through output capture and reap (`perf_counter_ns`);
CPU time is child user and system time from Linux `wait4`; RSS is the child's
Linux high-water mark (`ru_maxrss`, KiB). No report dependencies, probes,
config reads, or audio run on this path.

| Sample | Before wall ms | Before user ms | Before system ms | Before RSS KiB | After wall ms | After user ms | After system ms | After RSS KiB |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 91.519 | 78.913 | 10.878 | 20360 | 85.292 | 71.011 | 12.812 | 20372 |
| 2 | 76.204 | 59.396 | 15.854 | 20632 | 94.817 | 78.505 | 14.700 | 20516 |
| 3 | 83.801 | 70.644 | 12.266 | 20632 | 79.150 | 63.054 | 14.782 | 20516 |
| 4 | 84.009 | 67.082 | 15.928 | 20632 | 83.206 | 71.749 | 10.603 | 20516 |
| 5 | 78.660 | 70.122 | 7.666 | 20632 | 100.345 | 84.265 | 14.302 | 20516 |
| 6 | 79.358 | 68.929 | 9.605 | 20632 | 96.785 | 85.040 | 9.897 | 20516 |
| 7 | 78.351 | 61.640 | 15.880 | 20760 | 114.733 | 95.631 | 17.719 | 20516 |

Median wall latency rose from 79.358 to 94.817 ms; median total child CPU
(user + system per sample) rose from 78.534 to 93.205 ms. Largest observed peak
RSS was 20,760 vs. 20,516 KiB. These are two short sequential batches without
cache resets or control for host scheduling/load. They do not isolate symlink
overhead or establish a regression or improvement. No live report timing,
synthesis, hardware checks, battery or gaming impact, or Phase 7 targets were
measured.

## Correction attempt 1: regression and Phase 1 tests

The fixtures use a scratch HOME, XDG config, launcher bin, and cwd inside
`tests/`. The setup subprocess simulates the interpreter's `sys.prefix` for
both a project-local and an external layout; no venv is created. The external
case verifies that checkout and `PATH` entries do not win. Missing, directory,
and non-executable sources fail before the launcher directory is created.
Regular-file and dangling-link destination collisions are preserved. The
entry-point stand-ins exercise the real parser and loader with stubbed report
dispatch. The metrics and speech regressions use mocks; this command skips
site initialization and supplies a `psutil` stand-in to prevent backend imports.
Run from the checkout root:

```sh
/usr/sbin/python -I -S -B - <<'PY'
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType

# The regressions already mock each metrics call; prohibit real backend imports.
def unexpected(*args, **kwargs):
    raise AssertionError('unmocked metrics call')

psutil = ModuleType('psutil')
psutil.Error = type('Error', (Exception,), {})
for name in ('cpu_percent', 'sensors_temperatures', 'virtual_memory', 'sensors_battery',
             'disk_usage', 'net_if_stats', 'net_if_addrs'):
    setattr(psutil, name, unexpected)
sys.modules['psutil'] = psutil
sys.path.insert(0, str(Path('src').resolve()))
with TemporaryDirectory(dir=Path('tests').resolve()) as home:
    os.environ.update(HOME=home, XDG_CONFIG_HOME=str(Path(home) / 'xdg'), TMPDIR=home)
    suite = unittest.defaultTestLoader.discover('tests', pattern='test_*.py')
    result = unittest.TextTestRunner(verbosity=2).run(suite)
raise SystemExit(not result.wasSuccessful())
PY
```

```text
Ran 31 tests in 2.078s

OK
```

24 v0.1 regressions and 7 launcher tests passed. The updated fixture was
also smoke-checked from the checkout root:

```sh
/usr/sbin/python -I -S -B tests/launcher_fixture.py before && /usr/sbin/python -I -S -B tests/launcher_fixture.py after
```

Both modes exited 0, with seven successful help invocations each and the same
SHA-256 as the historical samples above. This checks that the fixture still
works, not performance in either installed venv. The user-side
[fresh Fish shell check](../README.md#manual-fresh-shell-verification-v02-phase-1)
is pending. No real venv, home config, model, device, or audio playback was
used. No install or Fish/`PATH` change was performed.

## Correction attempt 2: Piper precedence

With project-local HOME/XDG, `setup-local.py voice-config` generated a TOML
with speech enabled and an absolute model path. The original enables speech
and uses a relative path. The real config loader resolved both to this
checkout's same `models/voice/jarvis-medium.onnx`, with the same adjacent
`jarvis-medium.onnx.json`. The read-only metadata check found `en_GB`,
phonemizer voice `en-gb-x-rp`, 22,050 Hz, one speaker, and inference values
`length_scale = 1.15`, `noise_scale = 0.667`, `noise_w = 0.8`. Its recorded
Piper version (`1.0.0`) is metadata, not the installed executable's version.

The probe used the real CLI parser and speech code, stubbed report dispatch
with fixed text, simulated the executing venv's `sys.prefix`, and resolved
tools on controlled `PATH` inside a mock `subprocess.run`. No tools ran.
Before the fix, both configs selected venv Piper with activation-style `PATH`
and system Piper without it; an unactivated `PATH` with only eSpeak routed
there instead. After the fix, all four config/launch combinations selected
venv Piper and then `pw-play`, with identical model argument, output flag, and
stdin. With no venv Piper the mock still selected system Piper, or eSpeak if
neither Piper was found. Jarvis passes no speed or volume override. A failure
of the selected Piper or its playback still goes straight to eSpeak.

The full offline suite ran with `/usr/sbin/python -I -S -B -`, using the
discovery and `psutil` stand-in above. In this run, `TemporaryDirectory.cleanup`
was overridden to detach the finalizer and retain the new project-local
fixtures rather than delete them; HOME, XDG, and TMPDIR were isolated. The
result was `Ran 32 tests in 2.439s`, `OK`, including
`test_unactivated_venv_prefers_its_piper_without_losing_system_tools`.
No real venv, launcher, persistent config, synthesis, or playback was tested
or changed. Audible speech alone does not identify the engine.

### Read-only Fish diagnostics (user-side)

Run this in the fresh Fish shell. It reads the two configs using the installed
loader, prints both resolved model and metadata paths and the relevant
metadata, and compares the installed module path, venv Piper, and `PATH`
candidate. The `PATH` candidate alone is not proof of the route.

```fish
set -l project /home/ame/Projects/jarvis
type -a jarvis piper pw-play espeak-ng
"$HOME/.venv/bin/python" -I -B -c '
import json, os, shutil, sys
from pathlib import Path
from jarvis import voice
from jarvis.config import load_settings

print("Voice code:", voice.__file__, "Python prefix:", sys.prefix)
print("Venv Piper:", shutil.which(str(Path(sys.prefix) / "bin/piper")))
print("PATH Piper:", shutil.which("piper"))
base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
for conf in (Path(sys.argv[1]), base / "jarvis/config.toml"):
    print(conf.resolve(), "exists:", conf.is_file())
    settings = load_settings(conf)
    print("Voice enabled:", settings.voice_enabled)
    if settings.piper_model is not None:
        model = settings.piper_model
        meta = model.with_suffix(".onnx.json")
        print("Model:", model.resolve(), "exists:", model.is_file())
        print("Metadata:", meta.resolve(), "exists:", meta.is_file())
        if meta.is_file():
            data = json.loads(meta.read_bytes())
            print({k: data.get(k) for k in ("audio", "espeak", "inference", "piper_version")})
' "$project/voice.toml"
```

To see the actual route, if `strace` is already available, trace each run
from its own shell (fresh: first command; already activated: second). These
commands run normal reports and can play audio; they don't alter configuration
or write trace files. First use `type -a jarvis` to rule out a Fish function or
alias; the trace uses the executable on `PATH`.

```fish
# Fresh Fish shell:
strace -f -e trace=execve,execveat -- (command -s jarvis) briefing
# Activated Fish shell:
strace -f -e trace=execve,execveat -- (command -s jarvis) --config /home/ame/Projects/jarvis/voice.toml briefing
```

Compare successful `execve` paths and child exit statuses for `piper`,
`pw-play`, and `espeak-ng`. Piper can start and fail, so look for a subsequent
eSpeak call before attributing audio to Piper. If `strace` is unavailable,
skip the trace rather than installing anything. Manual acceptance stays pending.
