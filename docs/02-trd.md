# TRD

## Stack
- Language/framework: Python 3.11+ with psutil for system metrics and Rich for terminal output. Use stdlib `argparse`, `tomllib`, `logging`, and `unittest` for CLI parsing, configuration, diagnostics, and tests.
- Hosting/runtime: Local Arch Linux CLI, invoked from Fish. Optional speech uses a local British English Piper model with PipeWire playback (`pw-play`), falling back to eSpeak NG (`en-gb`).
- The optional terminal control center uses stdlib `curses`, current settings
  and the existing state helpers. It draws shared reports before using the
  manual speech path. `curses.wrapper` restores the terminal on exit.

## Architecture
Proposed layout:

```text
src/jarvis/
  cli.py
  app.py
  config.py
  collectors.py
  reports.py
  voice.py
  speech.py
  schedule.py
  desktop.py
tests/
README.md
config.example.toml
pyproject.toml
setup-local.py
```

- `cli.py` parses the command and optional configuration path. `config.py` reads the explicit path if supplied; otherwise it uses `$XDG_CONFIG_HOME/jarvis/config.toml`, falling back to `~/.config/jarvis/config.toml` when `XDG_CONFIG_HOME` is unset or empty. A missing file uses defaults; malformed TOML or invalid values produce a clear path-specific error and a nonzero exit before collection or playback.
- `app.py` requests one timestamped snapshot per command. `collectors.py` uses one short CPU usage sample and local readings for CPU temperature, RAM, battery, free space on `/`, uptime, and local network interfaces. A failed or missing reading becomes unknown without discarding other metrics. Interface state is not evidence of internet connectivity; there are no external probes.
- `reports.py` builds full text and concise speech from the same snapshot (including its timestamp) without reading the clock, collecting again, or performing I/O. Speech summarizes rather than reading terminal sections aloud. Unknown data stays distinct from verified data; warning logic does not treat missing data as healthy. No numeric warning thresholds are specified here.
- The CLI prints and flushes the full report before calling the shared speech path once for any enabled command. `voice.py` tries Piper with a configured local British English model and plays the generated audio with `pw-play`. If synthesis or playback is unavailable or fails, try eSpeak NG with `en-gb`. Use argument lists without a shell, pass speech text via stdin, and enforce subprocess timeouts. Report failures without losing the text result. With speech disabled (the default), do not launch any audio subprocess.

Usage: `jarvis [--config PATH] {status,health,briefing}`. Rich prints labeled text sections; warnings and unavailable readings do not rely on color. A printed report exits with code 0 even if readings are missing or speech fails. Config errors name the file and exit with code 2 before dispatch, and missing `psutil` or `rich` exits with code 1. The optional `[voice]` table accepts a boolean `enabled` (default `false`) and a `piper_model` path; relative model paths are based on the config file's directory.

`announce KIND EVENT_ID TEXT` admits at most one attempt without collecting
a report. The legacy `--session-json` option is ignored. `mute`/`unmute` and
`gaming on/off` bypass TOML and update their respective markers in the same
XDG state directory. Only automatic speech reads the gaming marker. See the
[state and input contracts](05-schema.md). A held lock skips, never queues.
Admission and history reservation happen under the lock before any tool runs.
A reservation is retained after tool failure or cancellation to avoid repeats.

Piper needs a local ONNX voice model and its matching `.onnx.json` file. Its WAV is stored in a private temporary directory and cleaned up after playback or failure. Each tool has a 60-second timeout. When neither route can speak the summary, the CLI reports the problem on stderr and keeps the text result.

Speech tools run in a separate session, with SIGINT handled in the foreground
parent. On cancellation the parent kills and waits for the owned direct child
and does not fall back. A one-shot command returns 130; chat returns to its
prompt. Tools inherit the lock descriptor so an
abrupt parent death cannot unlock while the child is still running. Closing all
descriptors releases the lock; forced parent death can leave an orphaned tool
or a temporary WAV, unlike Ctrl+C. No PID files or external PID signalling.

For Piper only, prefer executable `bin/piper` under the running virtual
environment's `sys.prefix`, then use normal `PATH` lookup if it is absent or
not executable. The launcher does not activate the virtual environment or
alter `PATH`; `pw-play` and `espeak-ng` still use normal `PATH` lookup.

The CPU sample blocks for 0.1 seconds. Temperature uses recognized CPU sensors only; battery charging state comes from Linux power-supply status, not from whether the laptop is plugged in. Uptime comes from `/proc/uptime`. Health flags a sensor-reported high CPU temperature, zero free bytes on `/`, or no active non-loopback interface with an IP address. Without verified evidence for a warning, it limits the no-warning statement to available readings and calls out missing readings. If all readings are missing, it says warnings could not be checked. Battery percentage is formatted to one decimal place in text and speech.

## Constraints
- Target: Arch Linux, Ryzen 5 3500U, Vega 8, 24 GB RAM, Fish, and PipeWire.
- Runtime is offline and on demand: no external probes, polling, cloud services, or automatic downloads of speech models or tools.
- Tests use fixtures and mocks instead of host sensor values, live network, or real playback.

## Decisions and reasons
| Decision | Why | Alternatives rejected |
|---|---|---|
| One timestamped snapshot and pure report generation | Keeps each result tied to one collection and lets tests fix inputs and time. | Per-report collection and polling |
| psutil for metrics; Rich for text | Avoids parsing multiple shell command formats and keeps terminal presentation separate from collection. | Shell pipelines as the primary collector |
| XDG TOML with defaults | Uses a local config convention and keeps setup optional, while making invalid config explicit. | Required config file or remote settings |
| Text first; optional local speech with fallback | Preserves a useful result without audio tools or cloud access. | Mandatory playback and hosted speech |
| User-created symlink to `bin/jarvis` under the executing Python's `sys.prefix` | Reuses the installed entry point and its venv interpreter from any cwd, without assuming a project-local venv or searching `PATH`. | `PATH` discovery, shell startup wrapper, or a second install |
| Use logind directly for automatic speech | Replaces Phase 2's caller-supplied observation and the Niri experiment. Resolve the current UID's logind `Display` and require its active local seated Wayland/X11 user session and `LockedHint=no`. Unavailable or invalid required evidence fails closed. The session identity must stay the same across rechecks. No compositor, window, fullscreen, or process-name checks. | Caller-supplied flags, compositor binding, or geometry heuristics |
| `flock` plus atomic replacement of bounded local history | The lock covers live audio as well as policy state, the kernel releases it when all holders exit, and interruption cannot expose a partial history write. | PID lockfiles, a daemon, or a database |
| User `OnCalendar` timers plus XDG autostart dispatch to oneshot services | Clock and desktop own the triggers; activation is independent and no Jarvis process waits in the background. XDG autostart is explicit and requires desktop support. | Fish startup, a persistent scheduler, or enabling login globally |
| Separate login age and gaming policy | On-demand `loginctl` queries and login-only `busctl` property reads have a shared two-second boottime budget per check. For login only, both logind session-start clock ages (monotonic and realtime) must be nonnegative and under 60 seconds; using both avoids treating a normal long suspend or wall clock correction alone as a fresh login. Presence of the gaming marker blocks both automatic paths without affecting manual reports. | Login checks based on compositor startup, triggers treated as fresh by default, or treating `gaming off` as an override |
| Same `briefing` history for scheduled triggers | A login near a configured time competes for that daily slot; the existing lock covers the decision, collection, and voice. Eligibility is rechecked before synthesis, playback and fallback. | A second lock or scheduling database |

Run `setup-local.py launcher` with the installed venv's Python. It validates that
the entry point is a regular executable file before creating `~/.local/bin/jarvis`.
`setup-local.py voice-config` separately creates the XDG TOML pointing to the checkout's absolute
local Piper model path. Neither operation replaces existing destinations
(including dangling symlinks). Neither changes runtime config precedence or
modifies Fish, `PATH`, the venv, or the checkout's voice files.

Lock eligibility reflects logind's hint, not an independent lock-screen
detector. Nothing monitors changes after playback starts.
See the [Phase 3 policy decision and evidence](phase-3-verification.md#approved-policy-change).

## v0.2 Phase 5: Interactive `jarvis chat`

For deterministic queries, use exact whole-line lookup after whitespace trimming and case
normalization so each accepted line dispatches one query and no line can chain
queries. `help` uses the same allowlist as dispatch. Load the existing config
once at startup; full and focused metric replies reuse one snapshot per query,
and `time` reads only the local clock. Print and flush the reply before any
speech attempt. The manual speech path supplies the existing shared lock, mute,
Piper playback and eSpeak NG fallback. Help, exit, blank and rejected input do
not collect metrics or start audio. The program saves no transcript. Terminal
input is never evaluated as shell. The separately approved typed `/ask` M1 is
the only exception to the original Phase 5 exclusion of LLM requests.

The chat launch greeting uses the local clock before collecting any metrics.
Use the existing speech path after flushing the greeting. Insert the configured
address once in spoken report summaries; formatting factual report text does
not depend on personality.

The XDG `disabled` marker is independent of mute, gaming, and announcement
history. The master controls bypass TOML and the speech lock so disable can
take effect while another invocation is synthesizing or playing. Re-read the
marker before accepting a chat query and before each new speech stage. This
does not monitor or signal running tools. Enabling removes only the marker;
there is no replay queue, and timer eligibility windows do not change.
This uses the existing stack, without microphone input or new dependencies,
models, or services. See the [roadmap](plan/roadmap.md#v02-phase-5-interactive-jarvis-chat)
and the separate [historical speech assessment](offline-speech-assessment.md).

## Typed `/ask` M1

Explicit opt-in typed requests use a manually managed service at
`127.0.0.1:8080`. Preserve input casing, bound request and response sizes, and
use a configurable HTTP-exchange deadline. The foreground Linux implementation
assumes `SIGALRM` is unblocked and refuses a request if a process alarm is
already active; see [`ask.py`](../src/jarvis/ask.py). Requests are stateless, with no memory; existing
deterministic commands remain unaffected. Typed `/recall` is separately
approved below. ICM is provisional.
See the [M1 record](plan/milestones.md#typed-ask-m1-approved).

## Typed `/note` M2

The approved no-memory exception applies to explicit typed `/note` using
synthetic project-local Markdown fixtures, not a real vault. Require an explicit
canonical relative path, exact safe preview, and fresh keyboard authorization
before using selected content. Enforce the existing combined context budget
and boundary; reject ambiguous paths, traversal, and symlink escapes. Return
source-labeled text only. No actions, persistence, or new dependencies; leave
stateless `/ask` and monitoring unchanged. See the [M2 record](plan/milestones.md#typed-note-m2-approved).

## Typed `/recall` M3 (historical acceptance)

For an explicit typed question without a filename, use the existing safe reader
on only the three packaged synthetic fixtures; do not recursively discover
files. Rank note content by distinct casefolded non-stopword whole-token
matches. Select only a unique positive leader; ask for refinement on a tie
and do not submit on no match. Reuse M2's exact snapshot preview, fresh `Y`,
application-rendered source attribution, and statelessness. At M3 acceptance,
the whole-message limit was 4096 UTF-8 bytes without truncation. M3 excluded
real vaults, writes, indexing, vector databases, new dependencies, and agent
actions. See the [M3 record](plan/milestones.md#typed-recall-m3-approved) for historical
evidence and M4 below for current limits.

## Memory root M4

The approved implementation and synthetic verification scope adds a
disabled-by-default `[memory]` root with at most 32 exact registered recall
paths. Config loading and startup must not access the root. Enabled reads are
read-only and confined; disabled mode retains fixtures, with no mixing or
fallback. Preserve preview, fresh `Y`, source attribution, and stateless
`/ask`. See the [M4 record](plan/milestones.md#memory-root-m4-approved) for path
validation, byte budgets, and the separate real-root authorization gate.

Current `/note` and `/recall` permit 8192 UTF-8 bytes per note and per
composed message without truncation, including when memory is disabled and
synthetic fixtures are used. Enabled memory-root recall also caps aggregate
candidate contents at 128 KiB. Only after a fresh uppercase `Y`, render the
chat template with thinking disabled and tokenize the rendered prompt on the
local server. Abort if the count is unavailable or exceeds 3840 tokens.
Reserve 256 tokens for generation in the 4096-token context. Plain `/ask`
retains its separate 4096 UTF-8 byte limit and does not run this preflight.

M5 stages a synced unnamed inode and publishes via a no-replace hard link
relative to the opened `entries/` directory, then syncs that directory.
Directory components are opened descriptor-relative without following links.
Use a trusted directory that other users cannot move or populate; generated
names are a discovery filter, not proof of authorship. See the
[bounded recall contract](../README.md#remember-m5).

## Natural language monitoring M6

Routing reuses the bounded stateless loopback exchange and its timeout. It
accepts only one exact lowercase label (ignoring surrounding whitespace):
`status`, `health`, `briefing`, `battery`, `temperature`, `memory` (RAM),
`storage`, or `time`. The response is not treated as arguments or displayed
as model text. Only a validated label followed by fresh Enter can dispatch
a text-only report; no memory or state-changing functions are exposed.

## v0.3 proposal: Planning architecture

- Use Python's stdlib `sqlite3` for planner data only. A single local writer
  transaction per action keeps related changes atomic across interruptions
  and concurrent foreground invocations. SQLite provides this without a
  service, ORM, or separately coordinated JSON rewrites. Keep the existing
  v0.2 markers, speech lock, and announcement history unchanged.
- Keep planner state under the private XDG state directory; restrict the
  database and its sidecars to the user. Use short reads and transactions,
  no automatic expiry or catch-up writes, and no polling. Keep planner
  content out of diagnostics and announcement history. Use one foreground
  planning path. The stdlib curses Planning view uses the same transaction
  and validation as the CLI; no database connection is held during input.
- Phase 1 exposes text-only `jarvis plan` actions and stores records in
  `planner/planner.sqlite3` below the existing Jarvis state root. The planner
  owns its private database directory and imports SQLite only for planner actions.
- Derive quantities from explicit dated entries, not from commitment
  transitions or cached counters. This avoids double credit for a logged
  activity that was also planned, and makes backdating and corrections
  predictable. See the [planning schema](05-schema.md#v03-proposal-planning-data).
- Briefing summaries and the afternoon reminder have separate opt-ins, both
  off by default. Reuse the existing Piper path and voice opt-in. For automatic
  speech, reuse fresh unlocked local graphical logind evidence, quiet hours,
  master switch, mute, gaming mode, cooldown, deduplication, the shared
  nonblocking speech lock, and the existing eligibility rechecks. Manual
  briefings keep their manual speech policy. Don't add planner speech on
  rest/empty days, and don't suppress system briefings when planner data is
  empty, unavailable, or disabled.
- If enabled, use one optional systemd user afternoon timer with a bounded
  oneshot and a short eligible slot. Use the existing stale-slot protections
  and a date/slot deduplication key; skip missed, stale, or ineligible slots,
  with no replay on resume, restart, or re-enable. Don't start a daemon or
  change the existing morning/evening timers.

## USB capture diagnostic

Reuse native PipeWire tools: bounded `pw-dump` snapshots resolve the known
source by exact name and check the recorder's incoming links. `pw-cat` is
targeted at that instance's object serial with fallback, move, and reconnect
disabled. Wait at most one second for a recorder and its incoming links,
checking at 50 ms intervals when graph queries permit. Reject unexpected
sources or a changed USB identity immediately. Discard queued startup PCM,
then capture three seconds of raw 16 kHz mono S16LE PCM in memory. Both
operations read the same unbuffered, nonblocking descriptor; capture has a
six-second monotonic deadline. Recheck the route before reaping the recorder. No default-source
changes, audio files, recognizer, or background service. The target's actual
routing is a live gate.

`voice-check` uses the separate Vosk environment and an explicit local model
path. Decode only after USB capture has stopped and the recorder has been
reaped. Compare unconstrained decoder alternatives against the existing chat
aliases; reject multiple utterances, conflicting intents, and unmatched top
transcripts. Optional `--grammar` restricts decoding to those aliases plus
`[unk]` and rejects unknown tokens in any returned alternative. It is not a
guarantee against false matches. No dispatch, speech, or saved transcript.

Stage 3 reuses the restricted decoder in a bounded subprocess under the
configured Vosk interpreter, leaving Piper on the normal application path.
Recording and playback share the existing nonblocking `speech.lock`;
capture releases it after reaping the recorder and before recognition or
confirmation. Only confirmed report intents use the existing report path.
The shared mute marker blocks microphone admission before device lookup and
again under the audio lock. It does not change routing or interrupt an
already-running capture or playback.
