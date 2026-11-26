# Plan

One phase at a time. Tick a box only after its verification passes.

## Phase 1: CLI and configuration
- [x] Lay out the Python package and wire up `status`, `health`, and `briefing` with `argparse`.
- [x] Add TOML config loading, the XDG fallback, defaults (voice off), validation, and `config.example.toml`.
- **Verify:** `python -m unittest discover -s tests -p 'test_cli_config.py'`. Use isolated config fixtures and stubbed dispatch to check help, routing, explicit path and XDG fallback, missing-file defaults, and invalid TOML or values producing a clear error and nonzero exit before collection or playback.

## Phase 2: Metrics and reports
- [x] Collect the in-scope metrics in one timestamped snapshot per command, using a short CPU sample and no external probes or background polling.
- [x] Build the status, health, and system-only briefing reports from the snapshot; distinguish unknown from verified readings without assuming numeric warning thresholds.
- **Verify:** `python -m unittest discover -s tests -p 'test_metrics_reports.py'`. Use fake collectors and a fixed clock to check one snapshot per command, metric coverage, greeting/time/warnings, and that a failed collector yields unknown while other readings survive. No live sensors or network are needed.

## Phase 3: Optional local voice
- [x] Keep text first and voice off by default; when enabled for briefing, try a local British Piper model with `pw-play`, then eSpeak NG `en-gb` if needed. Do not download tools or models.
- [x] Use safe subprocess argument lists, stdin for speech text, and timeouts. Keep text visible if synthesis or playback fails.
- **Verify:** `python -m unittest discover -s tests -p 'test_voice.py'`. Mock subprocesses to check no audio process launches when disabled, Piper-to-`pw-play` order, fallback after a missing tool/model, failure, or timeout, and text preservation when both routes fail. Do not play real audio in tests.

## Phase 4: Documentation and verification
- [x] Write a README with Fish quick-start and usage instructions: setup and `.venv/bin/activate.fish`, commands, an example config in the XDG location or via an explicit path, and offline tests. Explain optional local voice prerequisites, opt-in, fallback, and troubleshooting.
- [x] Run the offline suite and document a manual audible-playback check for the user.
- [x] Apply the approved v0.1 correction: make all three commands obey `voice.enabled`, print and flush the full report before one natural summary from the same snapshot, distinguish missing evidence from verified results, and report battery percentage to one decimal place. Keep the existing voice path and nonfatal fallback behavior.
- **Verify:** From the project root run `env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -m unittest discover -s tests -p 'test_*.py' -v`. Review the README against the CLI and configs. For manual verification, the user runs all three commands with `voice.toml` and `config.example.toml`, confirming text first and a short audible summary when enabled and no speech when disabled. This manual check stays pending until the user supplies evidence.

### Phase 4 verification record

The record below predates the all-command voice correction.

The README was reviewed against the package metadata, CLI, config loader,
`config.example.toml`, `voice.toml`, and speech implementation. The original
template remains below the Jarvis guide. Setup is documented but was not run.

The three discovery targets were inspected before execution: `test_cli_config.py`
uses temporary fixtures under `tests/`, isolated HOME/XDG values, and stubbed
dispatch; `test_metrics_reports.py` mocks metric reads with a fixed timestamp
for snapshot data; `test_voice.py` mocks subprocesses and the WAV workspace.
No live reports, network probes, or playback were run by the verifier.

Command run from the project root:

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -m unittest discover -s tests -p 'test_*.py'
```

```text
....................
----------------------------------------------------------------------
Ran 20 tests in 0.049s

OK
```

| PRD acceptance criterion | Evidence |
|---|---|
| One on-demand snapshot per command; no polling or external probes | `test_each_command_takes_one_snapshot` checks all three commands; `test_collects_every_metric_in_one_snapshot` checks a single short CPU sample. Inspection of `cli.py`, `app.py`, and `collectors.py` shows synchronous local reads, with no background poller or outbound probe. |
| Status shows all in-scope metrics and distinguishes failures from verified data | `test_collects_every_metric_in_one_snapshot`, `test_failed_readings_do_not_replace_other_data`, and `test_status_shows_all_metrics_and_preserves_zero` cover collection, independent failures, all eight labels, and unavailable versus zero. Inspection of `reports.py` confirms formatting for each available value. |
| Health warns from verified readings and calls out missing evidence, without guessed numeric thresholds | `test_health_warns_only_from_verified_readings` exercises the sensor-provided high limit, zero free space, verified network absence, and missing data. `test_loopback_only_is_verified_no_local_interface` checks that verified absence is not unknown. `reports.py` uses the sensor's limit, not a hard-coded temperature threshold. |
| Briefing has a greeting, local time, and system warnings and remains usable without speech | `test_briefing_has_local_time_greeting_status_and_warnings` verifies content. `test_disabled_briefing_and_enabled_non_briefings_never_launch_audio` verifies successful dispatch without an audio process; `test_text_is_printed_first_and_survives_both_routes_failing` verifies text at each attempted speech call, a stdout flush, a diagnostic, and a successful exit. `cli.py` places the flush before speech. User evidence below covers audibility, not text-before-speech ordering. |

**User-observed playback:** The user ran `jarvis --config voice.toml briefing`
and reported hearing the intended voice. Audible playback is user-confirmed;
there was no separate user observation supplied about whether the text appeared
first. The automated test and CLI inspection establish text-first behavior
without real audio, but the plan's manual text-first confirmation remains pending.

### v0.1 voice correction verification

The same three test modules were inspected before discovery. Config fixtures
are temporary and project-local. Report and voice tests mock collection or
individual system reads, subprocesses, model checks, and the WAV workspace.
No live metrics, external probes, or playback were run.

```sh
env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -m unittest discover -s tests -p 'test_*.py' -v
```

```text
Ran 24 tests in 0.055s

OK
```

The regressions cover enabled and disabled speech, full output before flush
and before the single shared speech call, nonfatal failure of both voice
routes, command-specific summaries, one-decimal battery values, and the
distinction between zero, missing readings, and no warnings in available data.

**User-confirmed manual acceptance:** The user ran the README loop for
`status`, `health`, and `briefing` with both configs. With `voice.toml`, each
command printed the full report before exactly one spoken summary. With
`config.example.toml`, each printed the full report and stayed silent.

This user report verifies the corrected behavior; the earlier audible briefing
result above does not. The 24 passing automated tests above are the last recorded
run and were not rerun for this update.

## v0.2 — phased approvals

The two gates for starting v0.2 Phase 1 are:

1. The user reports manual v0.1 results for `status`, `health`, and `briefing`
   with both configurations: `voice.toml` prints the full report before exactly
   one audible summary; `config.example.toml` prints the full report and stays
   silent.
2. The user explicitly approves starting **v0.2 Phase 1**. Approval to add this
   plan is not implementation approval.

Both gates were met: v0.1 manual signoff is recorded above, and Astra confirmed
the user's explicit approval to implement Phase 1 only at that time. Phase 1
is now closed, and Phase 2 was separately approved and closed. The user then
approved Phase 3 and closed it under the revised criteria below. The user
withdrew Phase 4 without completing it. The user approved typed chat for Phase 5;
offline verification passed and the user reported partial live results.
Remaining manual checks are pending. Phase 7 is the active milestone for
approved offline reliability and performance verification only. Recognition,
push-to-talk, and wake are on indefinite hold, not completed. Gmail and other
external integrations remain postponed. Candidate dependencies are not
selections or compatibility claims.

### v0.2 Phase 1: Simpler CLI launcher

- **Acceptance:** `jarvis status`, `jarvis health`, and `jarvis briefing` work
  without activating a virtual environment or supplying a config argument. Keep
  XDG config lookup and defaults, and preserve `jarvis --config PATH <command>`
  as an explicit override.
- **Risk:** A launcher that depends on the working directory or ambient Python
  could select the wrong environment or config.
- **Verify:** From a fresh shell outside the repo, check all three commands with
  no activation or config argument; use distinct fixtures to confirm explicit
  config precedence and unchanged config errors.
- [x] Implement and verify offline: launcher, explicit voice-config setup,
  config precedence and errors, and collision protection. Correction attempt 1
  selects the executing Python's prefix for both external and project-local
  venvs. Correction attempt 2 preserves venv Piper precedence without
  activation. The [verification record](phase-1-verification.md) includes 32
  passing tests and the historical before/after startup samples.
- [x] User verifies the [fresh Fish shell steps](../README.md#manual-fresh-shell-verification-v02-phase-1)
  with the real installed venv, all three commands, and the explicit override.
  Use the verified `~/.venv/bin/python` for setup; no reinstall or changes to
  the working voice config. The staged entry points exercise the real parser
  and config loader with fake dispatch, not playback or real venv behavior.
  The user explicitly confirmed that fresh-shell `jarvis status`, `jarvis health`,
  and the explicit `--config` override passed. Together with the prior briefing
  and launcher confirmation below, this closes Phase 1; no separate Phase 1
  manual rerun was performed.
- [x] User confirmed that `jarvis` runs from their home directory without
  activating a virtual environment, resolves to `/home/ame/.venv/bin/jarvis`,
  and produces system reports. This round did not verify all three commands
  individually or the explicit config override.
- [x] Persistent voice acceptance: the user confirms plain `jarvis briefing`
  now uses the original JARVIS voice and that the persistent config and
  launcher work. No further voice debugging is needed. In the earlier round,
  plain briefing sounded different from the activated run with `voice.toml`;
  the [staged comparison and Fish diagnostics](phase-1-verification.md#correction-attempt-2-piper-precedence)
  did not establish which speech route the real launcher took.

### v0.2 Phase 2: Opt-in announcement controls

- **Acceptance:** Automatic announcements are opt-in and honor quiet hours and
  cooldowns. A shared cross-command lock and deduplication prevent overlapping
  speech and repeated announcements. Stay silent when gaming, fullscreen, locked,
  or when session state cannot be determined reliably.
- **Risk:** Desktop signals can be missing or stale; simultaneous invocations
  can race. Suppress speech when eligibility cannot be established.
- **Verify:** Use controlled clocks and session fixtures for opt-in, quiet-hour
  boundaries, cooldowns, and every suppression state. Exercise simultaneous
  commands and verify no overlap or duplicate playback request.
- [x] Implement and verify offline: opt-in entry point, session and quiet-hours
  suppression, cooldown and bounded deduplication, shared nonblocking speech
  lock, mute/unmute, and foreground cancellation. The [verification record](phase-2-verification.md)
  has 48 passing regression tests, 31 passing targeted tests, and isolated
  resource samples.
- [x] User confirmed the [manual Fish audio controls](../README.md#manual-speech-controls-v02-phase-2):
  mute preserved the terminal report and silenced speech, unmute restored the
  original JARVIS voice, and Ctrl+C cancelled playback without fallback. The
  next briefing played normally.

**Status: closed for the agreed Phase 2 scope.** The offline policy and
concurrency fixtures and the user's real-audio signoff meet the documented
gates. The fixtures validate locked, fullscreen, gaming, and unknown-session
suppression; live desktop/session checks remain unverified. No trusted desktop
detector has been added. Automatic speech stays silent when session state is
unknown, including when a trusted caller has not supplied all required fresh
signals.

### v0.2 Phase 3: Scheduled briefings

- **Acceptance:** Offer opt-in morning/evening systemd user timers for briefings.
  Coalesce nearby triggers and skip stale catch-up.
  `announce` and `scheduled` require fresh active local graphical logind
  evidence with an explicit unlocked hint. Keep opt-ins, quiet hours, mute,
  deduplication, cooldown and shared lock/rechecks. Gaming mode blocks only
  automatic speech and never overrides another gate. No compositor or fullscreen gate.
- **Risk:** Resume and timer events may bunch up or arrive after their
  intended window.
- **Verify:** Exercise scheduled times, overlapping triggers, and stale
  playback suppression offline. The live missed-slot-after-resume check is
  deferred to Phase 7 and is not a Phase 3 acceptance gate.
- [x] Offline verification: corrected the shared test clock and verified
  quiet-hours boundaries and suppression. The [Phase 3 verification record](phase-3-verification.md)
  records 14 focused and 62 full passing tests and both isolated resource samples.
- [x] Prior, superseded desktop compatibility experiment: logind/Niri
  diagnostics; see the [historical record](phase-3-verification.md#desktop-compatibility-offline-verification).
- [x] Approved policy change verified offline: compositor-free logind checks
  and automatic-only gaming mode. See the [current record](phase-3-verification.md#current-offline-verification)
  for 34 focused and 74 full passing tests.
- **Live evidence:** The diagnostic stage used the
  [user-only diagnostics](../README.md#read-only-diagnostics-no-activation-or-speech).
  The user ran `env -u NIRI_SOCKET "$HOME/.local/bin/jarvis" scheduled --desktop-check`
  in a graphical terminal and observed `scheduled: desktop: session-eligible`.
  This is evidence for the terminal diagnostic only, not for a systemd user
  oneshot.
  The user also reported that the scratch-config diagnostics matched expected
  behavior and that the original JARVIS voice worked. No exact outputs were
  supplied for the scratch-config checks.
  The user reported that the graphical login greeting did not work and
  explicitly withdrew it from acceptance. It did not pass and will not be
  debugged. See [how to back up the autostart link](../README.md#back-up-the-withdrawn-login-autostart-link).
- [x] Evening briefing: the user heard the original JARVIS voice at 18:30
  without manual intervention. The user-supplied systemd journal records
  a start at 18:30:00 and finish at 18:30:09, with 7.240 seconds of CPU time,
  9.098 seconds of wall-clock time, and 187.7 MiB peak memory. This was
  [one real service run](phase-3-verification.md#live-evening-briefing),
  separate from the isolated resource samples.
- **Morning briefing:** The timer remains available and automated verification
  passed. The user waived live verification because they rarely use it in the
  morning; this is not a live pass.

**Status: closed under the [user's revised criteria](phase-3-verification.md#phase-3-closeout).**

### v0.2 Phase 4: Lightweight system alerts

**Status: withdrawn by the user, not completed.** Phase numbering is unchanged.
Do not add periodic monitoring, polling, an alert timer, or a background
process. Automatic battery, charging-state, temperature, and storage alerts
are out of scope.
Manual health information and existing scheduled briefings remain unchanged.

- **Former proposal (historical):** Offer opt-in alerts for low battery,
  charging-state changes, high CPU temperature, and low free space on `/`.
  Use configurable thresholds
  where applicable, track recovery so a later recurrence can alert, and apply
  cooldowns and Phase 2 controls. Unknown data must not create an alert or
  falsely clear one. Use short-lived, lightweight checks.
- **Former risk assessment:** Noisy readings can cause flapping; missing
  sensors or battery data can look like recovery if unknown is mistaken for
  normal.
- **Former verification plan (not run):** Use fixture sequences for all four
  alerts, threshold crossings, recovery and recurrence, cooldowns, charging
  transitions, and unknown or intermittent readings. Confirm checks exit
  without leaving a worker running.

### v0.2 Phase 5: Interactive `jarvis chat`

**Status: typed chat and its extension verified offline; partial live results
reported by the user. Remaining manual checks are pending.**
Offline recognition and the former push-to-talk proposal are on indefinite hold,
not completed, because the built-in microphone performs poorly. The
[offline speech compatibility assessment](offline-speech-assessment.md) is
accepted as research only, not a dependency decision or compatibility result.
It records the user's USB source-identification observations and a proposed
metadata-only recognizer preflight. Neither resumes push-to-talk or approves
capture.
Gmail and other external integrations remain postponed and outside Phase 5 scope.

- **Acceptance:** `jarvis chat` opens a foreground terminal prompt. Each line
  matches a fixed command or alias after trimming whitespace and ignoring
  case. Allow only `status`, `health`, `briefing`, `battery`, `temperature`,
  `memory`, `storage`, `time`, `help`, and `exit`. Example aliases: `temp` for
  `temperature`, `ram` for `memory`, `disk` for `storage`, `?` for `help`, and
  `quit` for `exit`. Match the entire line; no fuzzy matching or inferred
  intent.
- `help` lists the accepted inputs. Unsupported input gets a clear rejection
  pointing to `help`, with no report or speech, and the prompt remains open.
  `exit`, EOF, and Ctrl+C at the prompt end the session without a traceback.
  Ctrl+C during speech cancels the reply without fallback and returns to the prompt.
- Reuse existing on-demand reporting for the full reports and focused metric
  or local-time replies. Print text first; reuse the existing optional local
  Piper speech path and its controls. No shell evaluation or arbitrary command
  execution, LLM, microphone capture, new dependencies, models, or services.
- **Risk:** Loose matching could dispatch unintended actions; interruption
  during speech could leave resources running if it bypasses existing cleanup.
- [x] Offline acceptance: every query and alias, help, blank and rejected
  input, on-demand readings and local time, unavailable values, text-first
  speech, voice off, mute and busy-lock skips, prompt exit, and return to the
  prompt after interrupted speech. The cancellation test injected
  `KeyboardInterrupt` at the playback boundary and saw `piper`, `pw-play`,
  `piper`, `pw-play` across two replies, with no fallback.
- [ ] Remaining user-only [manual terminal and audible playback checks](../README.md#manual-chat-verification-v02-phase-5).
- [x] Offline extension acceptance: exact local-time launch greeting, optional preferred
  address in spoken summaries, and a persistent default-enabled master switch.
  Verify gating of chat, automatic dispatch, and new speech stages; verify no
  change to one-shot text reports, existing preferences/history, or timer windows.

#### Phase 5 verification record

The initial run stopped on a host-timezone assertion. Corrective attempt 1
stubbed the result of local-time conversion and then stopped on a recursive
playback mock. Corrective attempt 2 restored the original playback function
for the cancellation test while `_run` remained mocked. Production code,
config, and timers were unchanged by the corrections.

**Lesson:** Stub the result after timezone conversion, and save the original callable before patching it if a test needs to delegate to it.

Run from the repository root after corrective attempt 2:

```sh
env -i /usr/sbin/python -I -S -B - <<'PY'
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType


def unexpected(*args, **kwargs):
    raise AssertionError('unmocked metric backend call')


psutil = ModuleType('psutil')
psutil.Error = type('Error', (Exception,), {})
for name in ('cpu_percent', 'sensors_temperatures', 'virtual_memory', 'sensors_battery',
             'disk_usage', 'net_if_stats', 'net_if_addrs'):
    setattr(psutil, name, unexpected)
sys.modules['psutil'] = psutil
sys.path.insert(0, str(Path('src').resolve()))
with TemporaryDirectory(dir=Path('tests').resolve(), prefix='.phase5-suite-') as directory:
    base = Path(directory)
    os.environ.update(HOME=directory, XDG_CONFIG_HOME=str(base / 'config'),
                      XDG_STATE_HOME=str(base / 'state'), TMPDIR=directory, PATH=directory)
    for pattern in ('test_chat.py', 'test_*.py'):
        print(f'=== discovery {pattern} ===', flush=True)
        suite = unittest.TestLoader().discover('tests', pattern=pattern)
        result = unittest.TextTestRunner(verbosity=2, failfast=True).run(suite)
        if not result.wasSuccessful() or not result.testsRun:
            raise SystemExit(1)
PY
```

| Discovery target | Result |
|---|---|
| `test_chat.py` | 9 tests in 0.096s, `OK` |
| `test_*.py` | 83 tests in 5.033s, `OK` |

The runner exited 0. It used project-local scratch paths, a fake metrics
backend, mocked desktop queries, and mocked or fake speech tools. No live
reports, device checks, or playback were run.

#### Phase 5 extension verification

The initial extension run stopped after 23 tests (`NameError`: missing
`ConfigError` import in the new validation test). Corrective attempt 1 added
only that import. **Lesson:** Import the exact exception named in negative-path assertions so the test can reach the behavior it is meant to verify.

Run from the repository root using the `env -i /usr/sbin/python -I -S -B -`
heredoc above, replacing its `for pattern` line and the two lines immediately
below it with:

```python
    focused = ('test_chat.py', 'test_cli_config.py', 'test_schedule.py', 'test_speech_controls.py', 'test_voice.py')
    for patterns in (focused, ('test_*.py',)):
        print(f'=== discovery {", ".join(patterns)} ===', flush=True)
        suite = unittest.TestSuite(unittest.TestLoader().discover('tests', pattern=p) for p in patterns)
```

The runner exited 0: **69 focused tests in 3.722s** and **94 full tests in
5.873s**, both `OK`. The focused suite verified:

- The greeting printed once at fixed local-time boundaries and flushed before
  optional speech. Custom address stayed out of factual report text, invalid
  addresses were rejected, and failed or cancelled speech left chat usable.
- The disabled morning trigger and its preflight skipped without probing,
  reporting, speaking, or writing history. Enable was silent; after the
  slot expired, it stayed skipped, and a later eligible evening slot spoke
  normally through the mock.
- Repeated master controls preserved the fixture's mute and gaming markers,
  announcement history, and config. An open chat refused the next query after
  disable; one-shot manual reports stayed text-only. A separate fixture
  process disabled during fake synthesis without stopping it, and the next
  playback stage did not start. A mocked synthesis failure also did not
  fall back after disable.

No live report, audio, device, config, timer, or persistent state changes were
used for this automated verification.

#### Phase 5 user observations

The user reported that `disable` suppressed speech while manual reports
remained available, `enable` restored spoken responses, and the greeting
correctly said “sir.” This is partial live evidence, not a full manual pass.

The following were not independently reported live: a custom address; the
exact greeting transitions at 12:00 and 18:00; shared state across terminals;
scheduled suppression and no catch-up after re-enabling; preservation of
mute and gaming settings; interactive prompt behavior and cancellation
(including return to the prompt without fallback); and whether the greeting
and reports appeared before speech. The offline results above remain
separate from these outstanding live checks.

### v0.2 Phase 6: Optional JARVIS wake word

**Status: on indefinite hold, not completed.** The built-in microphone performs poorly,
so Phase 6 is not active. No wake listener or model is selected or approved.

- **Former proposal (historical):** Keep wake mode separate from scheduled-only
  mode and disabled by default. Evaluate OpenWakeWord or suitable offline
  alternatives before selecting one. A wake match opens one bounded window for
  one predefined system query, then returns to wake standby; reset after timeout
  or error. Prevent any Jarvis speech (including CLI replies and scheduled
  briefings) from self-triggering wake or command recognition, including
  buffered playback.
- **Risk:** False wakes, speech feedback, and always-on capture cost make this
  unsuitable as the default.
- **Former verification plan (not run):** Check that default and scheduled-only
  modes never start the listener. In opt-in mode, exercise valid wakes,
  unrelated speech, playback from each speech path, and timeout/error recovery;
  confirm at most one allowlisted command per wake.

### v0.2 Phase 7: Performance and reliability

**Status: offline reliability verification recorded; live checks remain open.**
Preserve Piper, chat, the master switch, personality, briefings, configuration,
and timers. The foreground terminal control center below was separately approved.

- **Acceptance:** Scheduled-only mode has near-zero dedicated idle RAM by
  keeping no persistent Jarvis process. Provisional memory targets are
  **<60 MB peak for system checks**, **<500 MB peak for Piper synthesis**, and
  **<150 MB idle for the optional wake listener** (only if Phase 6 is
  resumed). Check for stuck resources and regressions; record any target miss
  rather than claiming success.
- **Risk:** Parent-only memory figures can hide child-process peaks; background
  activity, power settings, and game workload can distort comparisons.
- **Offline evidence:** The [Phase 7 verification record](phase-7-verification.md)
   records 94 passing regressions, scheduled suppression samples, and resource
   samples for mocked system checks and fake speech processes. Ten isolated
   chat sessions also measured startup, idle RSS/CPU, and fixture reply
   latency, and passed normal exit cleanup checks. These support
  fixture reliability only; neither real memory target is closed. The timer
  and oneshot design needs no resident Jarvis process between triggers; idle
  RAM was not measured.
- [ ] Real workload verification, pending separate user-only checks on the
  Ryzen 5 3500U/Vega 8/24 GB target: use matched workloads to measure system
  checks and Piper synthesis, latency, CPU and concurrent parent-plus-child
  memory, scheduled-only idle usage, battery use and gaming impact (e.g. frame
  times). The earlier launcher startup samples and single historical evening
  service run are not a matched baseline. The wake target is not applicable
  while Phase 6 is on hold.
- [ ] Live missed-slot-after-resume reliability check: confirm that resuming
  after the eligible slot window does not play a stale briefing. Deferred from
  Phase 3; not yet live-verified and not a Phase 3 closeout gate.

#### Terminal control center (approved)

- **Acceptance:** `jarvis tui` uses stdlib curses for the JARVIS banner,
  grouped keyboard controls, configured briefing times, and all eight
  on-demand reports with text before optional speech. Escape returns to the
  menu. It supports small/resize layouts, does not poll, and keeps `jarvis chat`
  separate.
- [x] Offline acceptance: 6 focused TUI tests and 100 full regression tests
  passed. Focused selection used
  `unittest.defaultTestLoader.testNamePatterns = ['*.TuiTests.*']` with the
  isolated `phase3_fixture` runner. Full discovery used
  `env -i /usr/sbin/python -I -S -B tests/phase3_fixture.py tests`.
- [x] Live TUI acceptance: the user reported testing the interface and
  confirmed it worked. No per-action log was supplied; this does not close
  the separate live chat or Phase 7 reliability checks.

### v0.2 release status

The [changelog](../CHANGELOG.md) and [GitHub release checklist](v0.2-release.md)
document the release scope. The working tree with package version `0.2.0`
passed 100 isolated regression tests in 6.159 s. Release preparation
identified and untracked 46 generated scratch artifacts while preserving the
local files. The Phase 5 manual
checklist and the Phase 7 live workload and missed-slot checks remain open.
Login greetings and periodic alerts were withdrawn. Recognition, push-to-talk,
and wake word remain on indefinite hold; Gmail and other external integrations
remain postponed. Tagging and publication await separate approval.
