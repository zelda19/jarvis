# v0.2 Phase 2 verification

## Offline regression and policy checks

The launcher fixture stages temporary files and stubs dispatch. The report
fixture mocks metric reads; the speech fixtures mock tools or run short-lived
Python stand-ins on an isolated `PATH`. Session flags are synthetic inputs, not
measured from the host. The terminal interruption test delivers SIGINT to its
own foreground CLI fixture while each fake tool is active. The crash test
kills its own CLI fixture and verifies the fake audio child retains the lock
until it exits, after which the reservation still prevents a duplicate.

Run from the project root:

```sh
/usr/sbin/python -I -S -B - <<'PY'
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType

# Fail rather than import a host metrics backend or use real probes.
def unexpected(*args, **kwargs):
    raise AssertionError('unmocked metrics call')

psutil = ModuleType('psutil')
psutil.Error = type('Error', (Exception,), {})
for name in ('cpu_percent', 'sensors_temperatures', 'virtual_memory', 'sensors_battery',
             'disk_usage', 'net_if_stats', 'net_if_addrs'):
    setattr(psutil, name, unexpected)
sys.modules['psutil'] = psutil
sys.path.insert(0, str(Path('src').resolve()))
with TemporaryDirectory(dir=Path('tests').resolve()) as base:
    os.environ.clear()
    os.environ.update(HOME=base, TMPDIR=base, XDG_CONFIG_HOME=f'{base}/config',
                      XDG_STATE_HOME=f'{base}/state', XDG_RUNTIME_DIR=f'{base}/runtime',
                      XDG_DATA_HOME=f'{base}/data', XDG_CACHE_HOME=f'{base}/cache', PATH=base)
    full = unittest.defaultTestLoader.discover('tests', pattern='test_*.py')
    if not unittest.TextTestRunner(verbosity=2).run(full).wasSuccessful():
        raise SystemExit(1)
    targeted = unittest.defaultTestLoader.loadTestsFromNames(
        ['test_cli_config', 'test_speech_controls', 'test_voice'])
    raise SystemExit(not unittest.TextTestRunner(verbosity=2).run(targeted).wasSuccessful())
PY
```

Observed exit 0: **48 tests in 4.856 s (OK)**, then **31 targeted tests in
2.792 s (OK)**. Targeted checks include opt-in config and validation, local
quiet-hour inclusivity/exclusivity and midnight, gaming/fullscreen/lock and
unknown/stale/future suppression, per-kind cooldown and dedup boundaries,
state capacity, mute/unmute, simultaneous manual/automatic speech, cancellation
during synthesis/Piper playback/eSpeak fallback, and lock recovery after
parent death. The standalone Phase 1 manual checks were not rerun.

## Isolated resource sample

Seven alternating samples per mode, using the real CLI with both opt-ins.
`unknown` omits the session observation; `dedup` passes a fresh fixture
observation and hits one preseeded duplicate under the lock. Both
skip speech; samples include interpreter startup. Linux `wait4` measures
the CLI child only. These measurements are not a before/after release
comparison and do not quantify live audio, desktop/gaming/battery impact,
or idle RAM under future features.

```sh
/usr/sbin/python -I -S -B - <<'PY'
import json
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

src = str(Path('src').resolve())
with TemporaryDirectory(dir=Path('tests').resolve()) as base:
    root = Path(base)
    state = root / 'state/jarvis'
    state.mkdir(parents=True)
    env = dict(HOME=base, TMPDIR=base, XDG_CONFIG_HOME=f'{base}/config',
               XDG_STATE_HOME=str(state.parent), PATH=base, PYTHONPATH=src)
    config = root / 'measure.toml'
    config.write_text('[voice]\nenabled = true\n[announcements]\nenabled = true\n')
    history = json.dumps([['briefing', 'sample', int(time.time())]])
    (state / 'history.json').write_text(history)
    cmd = [sys.executable, '-S', '-B', '-m', 'jarvis.cli', '--config', str(config),
           'announce', 'briefing', 'sample', 'Fixture text']
    samples = {'unknown': [], 'dedup': []}
    for index in range(7):
        for mode in (('unknown', 'dedup') if index % 2 == 0 else ('dedup', 'unknown')):
            extra = [] if mode == 'unknown' else ['--session-json', json.dumps({
                'observed_ns': time.clock_gettime_ns(time.CLOCK_BOOTTIME),
                'gaming': False, 'fullscreen': False, 'locked': False,
            })]
            start = time.perf_counter_ns()
            with subprocess.Popen(cmd + extra, cwd=root, env=env, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT) as process:
                output = process.stdout.read()
                _, status, usage = os.wait4(process.pid, 0)
                wall_ms = (time.perf_counter_ns() - start) / 1_000_000
                process.returncode = os.waitstatus_to_exitcode(status)
            assert process.returncode == 0 and not output, (mode, output)
            samples[mode].append((wall_ms, (usage.ru_utime + usage.ru_stime) * 1000, usage.ru_maxrss))
    assert (state / 'history.json').read_text() == history
    assert (state / 'speech.lock').is_file()
    print(sys.version.split()[0], sys.executable)
    for mode, rows in samples.items():
        wall, cpu, rss = zip(*rows)
        print(f'{mode}: n={len(rows)} median wall {statistics.median(wall):.3f} ms; '
              f'median CPU {statistics.median(cpu):.3f} ms; max RSS {max(rss)} KiB')
PY
```

Observed exit 0, Python 3.14.10 (`/usr/sbin/python`):

| Mode | Median wall | Median user + system CPU | Max RSS |
|---|---:|---:|---:|
| Unknown session | 87.496 ms | 86.455 ms | 19,656 KiB |
| Duplicate event | 86.850 ms | 85.815 ms | 19,900 KiB |

These small sample differences do not establish a speedup or regression.
No installation, live desktop checks, device I/O, or audio tools were used.
The [manual Fish audio checks](../README.md#manual-speech-controls-v02-phase-2)
remain pending.
