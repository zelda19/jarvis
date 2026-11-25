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
approved Phase 3 only. Phases 4–7 remain on standby. Candidate dependencies
are not selections or compatibility claims.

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

### v0.2 Phase 3: Login greeting and scheduled briefings

- **Acceptance:** Offer an opt-in login greeting and morning/evening systemd user
  timers for briefings. Honor Phase 2 controls, coalesce nearby login and timer
  triggers, and skip stale catch-up after suspend or missed runs.
- **Risk:** Login, resume, and timer events may bunch up or arrive after their
  intended window.
- **Verify:** Exercise simulated login, scheduled times, overlapping triggers,
  and resume after a missed window; confirm one eligible announcement and no
  stale playback requests.
- [x] Offline verification: corrected the shared test clock and verified
  quiet-hours boundaries and suppression. The [Phase 3 verification record](phase-3-verification.md)
  records 14 focused and 62 full passing tests and both isolated resource samples.
- [x] Desktop compatibility offline verification: logind/Niri positive
  blockers and independent read-only diagnostics; 25 focused and 73 full
  tests passed in the [follow-up](phase-3-verification.md#desktop-compatibility-offline-verification).
- [ ] Live verification: the user identified Niri 26.04; the Phase 3
  logind/Niri check supports positive blockers but cannot establish all-clear.
  Keep hooks and timers disabled and follow the
  [user-only diagnostics](../README.md#read-only-diagnostics-no-activation-or-speech).
  All-clear coverage (including login freshness), graphical login and timer
  wiring, missed/resumed schedules, and safe playback remain pending.

### v0.2 Phase 4: Lightweight system alerts

- **Acceptance:** Offer opt-in alerts for low battery, charging-state changes,
  high CPU temperature, and low free space on `/`. Use configurable thresholds
  where applicable, track recovery so a later recurrence can alert, and apply
  cooldowns and Phase 2 controls. Unknown data must not create an alert or
  falsely clear one. Use short-lived, lightweight checks.
- **Risk:** Noisy readings can cause flapping; missing sensors or battery data
  can look like recovery if unknown is mistaken for normal.
- **Verify:** Use fixture sequences for all four alerts, threshold crossings,
  recovery and recurrence, cooldowns, charging transitions, and unknown or
  intermittent readings. Confirm checks exit without leaving a worker running.

### v0.2 Phase 5: Keyboard push-to-talk

- **Acceptance:** A keyboard shortcut starts one bounded capture, with no idle
  listener. Evaluate Vosk + SoundDevice on Python 3.14/Linux/PipeWire before
  choosing a recognizer and capture path; do not assume compatibility. Allow
  only `status`, `health`, `briefing`, `battery`, `temperature`, `memory`,
  `storage`, and `time`, using existing offline Piper for replies. No LLM,
  cloud, or execution of shell or arbitrary commands from speech. Release the
  microphone and recognizer on success, timeout, unknown input, or error.
- **Risk:** Python or audio-stack incompatibility may block the feature; false
  matches and leaked capture resources can compromise usability and privacy.
- **Verify:** In the approved phase, establish offline compatibility, exercise
  the full allowlist and reject other input, and check resource release on every
  exit path. Confirm no capture while idle.

### v0.2 Phase 6: Optional JARVIS wake word

- **Acceptance:** Keep wake mode separate from scheduled-only mode and disabled
  by default. Evaluate OpenWakeWord or suitable offline alternatives before
  selecting one. A wake match opens one bounded window for one predefined Phase 5
  command, then returns to wake standby; reset after timeout or error. Prevent
  any Jarvis speech (including CLI replies, greetings, and alerts) from
  self-triggering wake or command recognition, including buffered playback.
- **Risk:** False wakes, speech feedback, and always-on capture cost make this
  unsuitable as the default.
- **Verify:** Check that default and scheduled-only modes never start the
  listener. In opt-in mode, exercise valid wakes, unrelated speech, playback
  from each speech path, and timeout/error recovery; confirm at most one
  allowlisted command per wake.

### v0.2 Phase 7: Performance and reliability

- **Acceptance:** Scheduled-only mode has near-zero dedicated idle RAM by
  keeping no persistent Jarvis process. Provisional memory targets are
  **<60 MB peak for system checks**, **<500 MB peak for Piper synthesis**, and
  **<150 MB idle for the optional wake listener**. Check for stuck resources
  and regressions; record any target miss rather than claiming success.
- **Risk:** Parent-only memory figures can hide child-process peaks; background
  activity, power settings, and game workload can distort comparisons.
- **Verify:** After the gates, capture a baseline early, before changing the
  launcher, and measure throughout later phases. On the user's Ryzen 5
  3500U/Vega 8/24 GB machine, use matched workloads to compare CPU use, memory
  including child processes, latency, battery usage, and gaming impact (such as
  frame times). Record conditions, methods, and observed results only; no
  performance results are available in this plan.
