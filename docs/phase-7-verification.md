# v0.2 Phase 7 offline verification

**Offline regression and resource sampling passed; Phase 7 remains open.**
This was a verification-only pass. No runtime, configuration, dependency,
timer, launcher, or fixture files were changed. The runs used fresh
project-local fixture state, mocked metrics and session queries, and mocked
or fixture-owned Python speech tools. No real sensors, metrics collection,
device, playback, microphone, systemd user manager, or external service was
queried. Resource counters describe only the verification processes.

## Full regression and scheduled suppression samples

From the project root, stopping on failure:

```sh
env -i /usr/sbin/python -I -S -B tests/phase3_fixture.py tests && env -i /usr/sbin/python -I -S -B tests/phase3_fixture.py measure
```

Both commands exited 0. Full discovery reported `Ran 94 tests in 6.492s`
and `OK`. Relevant assertions covered:

- Early and stale slots suppress before desktop lookup, report collection,
  speech, or state creation. Simulated elapsed suspend time or a slot change
  blocks the playback recheck. Re-enabling after a missed window does not
  replay it; a later eligible slot can speak through the mock.
- In fixture processes, manual and automatic speech share the lock;
  Ctrl+C during each fake tool stops without fallback, cleans the temporary
  voice workspace and releases the lock for the next attempt. A killed
  parent does not prematurely release a lock held by its fake child.
  A mocked tool timeout asserts that the direct child is killed and waited
  for; this is not a real stuck-process or forced-death cleanup audit.
- Typed chat, master controls, preferred address, text-first reports and
  Piper/fallback routing retain their offline coverage. None of these checks
  adds manual, audible, or hardware signoff.

The existing `measure` mode ran seven alternating samples per case on
Python 3.14.10 (`/usr/sbin/python`). Each starts a fresh CLI process with
voice, announcements, and login opted in and a stub returning
`session-unavailable`. Both cases exit 0, print
`scheduled: suppressed: session-unavailable`, and the benchmark asserts that
no speech state was created. These login paths are safe suppression fixtures,
not a supported-login or evening-timer acceptance test.

| Existing scheduled fixture | Runs | Median wall (ms) | Median user + system CPU (ms) | Max peak RSS (KiB) |
|---|---:|---:|---:|---:|
| `login --check` | 7 | 88.773 | 87.835 | 26,492 |
| `login` trigger | 7 | 90.849 | 89.526 | 26,492 |

Wall covers launch through reap, including interpreter startup. Linux
`wait4` reports the measured CLI process's CPU and peak RSS here; the stub
path launches no command children. This excludes the measurement harness.

## Mocked system checks and fake speech process samples

Five alternating samples per case in fresh interpreter processes, using
named tests selected through the existing isolated runner:

- **Mocked system checks:** two tests per sample. One fixture snapshot runs
  production collection logic with fake metric and filesystem inputs (no
  real 0.1 s CPU sampling wait); a separate test renders three voice-off reports
  (`status`, `health`, `briefing`) against a fixed snapshot and a stand-in
  console. This is not a real or end-to-end system check.
- **Fake speech master gate:** one fixture test per sample, with five CLI
  child invocations (two manual voice attempts and `disable`, `state`,
  `enable`). The held fake `piper` completes but its playback is skipped;
  the next attempt starts fake `piper` and `pw-play`, for three fake tool
  processes per sample. The manual report is stubbed. This measures fixture
  Python startup, lock and stage gating, not synthesis or playback.

| Fixture | Runs × tests per run | Median wall (ms) | Median CPU self / children / combined (ms) | Max peak RSS self / largest waited child (KiB) |
|---|---:|---:|---:|---:|
| Mocked system checks | 5 × 2 | 181.780 | 151.523 / 0.000 / 151.523 | 31,296 / none |
| Fake speech master gate | 5 × 1 | 792.906 | 162.307 / 539.715 / 702.022 | 31,432 / 31,432 |

Wall is measured around the Python subprocess and includes launch, test
discovery, workload, cleanup and exit. `getrusage` samples user + system CPU
and Linux peak RSS once after each workload: `RUSAGE_SELF` is the test
interpreter; `RUSAGE_CHILDREN` includes waited-for descendants only insofar as
intermediate processes reaped them. Combined CPU is the median of per-run
sums. RSS columns are individual high-water marks (max across samples);
the child figure is the largest accounted child, can reflect memory
inherited at fork, and is **not** a concurrent process-tree peak. Do not add
these peaks or treat them as a cgroup total. `KiB` is 1,024 bytes.

Exact measurement command (also prints individual samples and stops on an
unexpected result):

```sh
env -i /usr/sbin/python -I -S -B - <<'PY'
import statistics
import subprocess
import sys
import time

child = '''
import resource
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path('tests').resolve()))
import phase3_fixture
unittest.defaultTestLoader.testNamePatterns = ['*.' + name for name in sys.argv[1:]]
sys.argv[1:] = ['tests']
code = phase3_fixture.main()
for who in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN):
    use = resource.getrusage(who)
    print(1000 * (use.ru_utime + use.ru_stime), use.ru_maxrss)
raise SystemExit(code)
'''
cases = {
    'mocked-system-checks': ('test_collects_every_metric_in_one_snapshot',
                             'test_disabled_commands_print_without_speaking'),
    'fake-speech-master-gate': ('test_other_process_can_disable_during_synthesis_without_stopping_it',),
}
rows = {name: [] for name in cases}
print(sys.version.split()[0], sys.executable, flush=True)
for index in range(5):
    for name in (tuple(cases) if index % 2 == 0 else tuple(reversed(cases))):
        start = time.perf_counter_ns()
        result = subprocess.run([sys.executable, '-I', '-S', '-B', '-c', child, *cases[name]],
                                capture_output=True, text=True, timeout=30)
        wall = (time.perf_counter_ns() - start) / 1e6
        if (result.returncode or f'Ran {len(cases[name])} test' not in result.stderr
                or not result.stderr.rstrip().endswith('OK')):
            raise SystemExit(f'{name} sample {index + 1}: {result.returncode}\n{result.stderr}\n{result.stdout}')
        self_use, child_use = (tuple(map(float, line.split())) for line in result.stdout.splitlines())
        self_cpu, self_rss = self_use
        child_cpu, child_rss = child_use
        rows[name].append((wall, self_cpu, child_cpu, self_cpu + child_cpu, self_rss, child_rss))
        print(f'{name} sample {index + 1}: wall {wall:.3f} ms; '
              f'CPU self/children {self_cpu:.3f}/{child_cpu:.3f} ms; '
              f'peak RSS self/largest waited child {self_rss:.0f}/{child_rss:.0f} KiB', flush=True)
for name, data in rows.items():
    wall, own, children, total, own_rss, children_rss = zip(*data)
    print(f'{name} n={len(data)} tests/sample={len(cases[name])}: median wall {statistics.median(wall):.3f} ms; '
          f'median CPU self/children/combined {statistics.median(own):.3f}/'
          f'{statistics.median(children):.3f}/{statistics.median(total):.3f} ms; '
          f'max RSS self/largest waited child {max(own_rss):.0f}/{max(children_rss):.0f} KiB')
PY
```

## Target evidence and open checks

| Target or check | Evidence and status |
|---|---|
| Near-zero dedicated idle RAM in scheduled-only mode | The shipped timer delegates to a `Type=oneshot` service and the scheduled CLI handles one attempt and returns. No Jarvis process is designed to wait between slots; this is architecture, not an idle RAM measurement or a statement about systemd's own memory. |
| System checks: <60 MB peak | The mocked suite peaked at 31,296 KiB (32.05 MB, decimal). This sample is below the numerical target, but real system-check peak memory is unknown. |
| Piper synthesis: <500 MB peak | Fake tools do not load Piper, its model, or PipeWire. Real synthesis peak, including concurrent memory, is unknown. |
| Wake listener: <150 MB idle | Not applicable while recognition, push-to-talk, and wake are on indefinite hold. No listener or idle measurement. |
| Missed slot after resume | Simulated stale-window, expiry and re-enable behavior passed. Live suspend/resume still needs user-only verification; no live gate is closed. |
| Real workload comparison | Real checks and synthesis, measured idle, and matched latency, CPU, concurrent memory, battery and gaming workloads remain pending user-only evidence. |

The [historical evening briefing](phase-3-verification.md#live-evening-briefing)
is user evidence for one audible full-service run: 9.098 s wall, 7.240 s CPU,
187.7 MiB service peak. Its scope includes the service workload and is not a
synthesis-only measurement, CLI RSS, or a matched baseline. Do not infer a
speedup, regression, or target pass by comparing it numerically with the
offline samples.

## Isolated chat startup, idle and exit

Five fresh voice-off and five fresh fixture-voice chat sessions on Python
3.14.10, alternating order. The harness drove the real CLI through pipes with
project-local temporary config/state, a stub `time` report, and an isolated
`PATH`. The fake Piper accepted stdin and wrote placeholder bytes; fake
`pw-play` validated them and slept for 50 ms. Neither produced audio.

| Chat mode | Runs | Median launch to first prompt | Median idle RSS (max) | Median session CPU |
|---|---:|---:|---:|---:|
| Voice off | 5 | 80.936 ms | 17,516 KiB (17,552) | 95.143 ms |
| Fixture voice | 5 | 246.545 ms | 17,612 KiB (17,676) | 334.454 ms |

Startup includes interpreter launch and, for fixture voice, the opening
greeting's two fake tools. Idle is a one-second wait at the first prompt;
RSS is the chat process's Linux `VmRSS` after that wait. No idle CPU ticks
were recorded in any sample (10 ms tick granularity). Session CPU is Linux
`wait4` user + system time for the chat process and its waited children,
including startup, idle, three replies, and exit. Fixture reply latency
from sending `time` to the next prompt was median 147.126 ms (15 replies,
146.747–179.690 ms); this is **not audible response duration**.

All 10 sessions exited with status 0. The chat descriptor count stayed at
three across replies; all 10 chat PIDs and 40 fixture tool PIDs were absent
after exit. No temporary voice workspace remained, and the persistent
speech lock could be acquired after every fixture-voice exit. This checks
normal exit in the sampled workload, not leak-freedom for arbitrary use.

### Remaining live checks

- Installed launcher startup, chat idle RSS/CPU, real Piper synthesis and
  audible playback duration (first to last audible word, separate from
  command-to-prompt latency), and real speech-process cleanup after exit.
- Real system-check and Piper memory targets, scheduled-only idle usage,
  battery and gaming impact, and a missed briefing slot after resume.
