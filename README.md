# Jarvis

Jarvis is an on-demand system reporter for Arch Linux. It takes one local
snapshot per command, with no background monitoring or internet probes.
All three commands print a full report and can optionally speak a short summary offline.

## Install the launcher in Fish

From the project root, use the Python in the venv where Jarvis is already
installed. For the verified `~/.venv` installation:

```fish
cd /home/ame/Projects/jarvis
~/.venv/bin/python -I -B setup-local.py launcher
```

For an existing project-local installation, use `./.venv/bin/python` instead.
The helper checks for an executable file at `bin/jarvis` under the executing
Python's prefix and links `~/.local/bin/jarvis` to it. It does not search `PATH`.
No activation, reinstall, downloads, or config or shell changes are needed
for launcher setup. Leave your working voice config unchanged.

If `~/.local/bin` isn't already on your Fish `PATH`, opt in to the persistent
Fish path change yourself:

```fish
fish_add_path "$HOME/.local/bin"
```

Running launcher setup again is safe: the same link is reported as already
linked; any other existing entry, including a dangling symlink, is left alone
and setup exits with an error. Inspect with `ls -ld -- "$HOME/.local/bin/jarvis"`
and, for a symlink, `readlink -- "$HOME/.local/bin/jarvis"`. Keep the existing
entry if you still need it. If you choose to move it aside, use an unused backup
name and a no-clobber move (`mv -nT -- SOURCE BACKUP` on Arch); confirm the
original path is clear before rerunning setup. If you move the venv or checkout,
verify the installed entry point still works and inspect the old link first.

## Commands

| Command | What it shows |
|---|---|
| `jarvis status` | CPU usage and temperature, RAM usage, battery percentage and charging state, free space on `/`, uptime, and local network interface status (not internet connectivity). |
| `jarvis health` | Warnings supported by available readings, with unavailable readings listed separately. |
| `jarvis briefing` | A system-only greeting, local time, warnings, and system readings. |
| `jarvis mute` / `jarvis unmute` | Silence future speech or restore configured speech without editing TOML. |
| `jarvis announce KIND EVENT_ID TEXT [--session-json JSON]` | Try one opt-in automatic announcement. Does not collect metrics or start a scheduler. |
| `jarvis scheduled {login,morning,evening} --check` | Check a Phase 3 trigger without speaking, collecting metrics, or writing state. |
| `jarvis scheduled --desktop-check` | Check logind/Niri compatibility without a trigger, opt-in, speech, or state access. |

## Configuration and optional voice

`--config PATH` goes **before** the command and overrides the XDG config. From
the project root, to use the existing voice-enabled `voice.toml` explicitly:

```fish
jarvis --config voice.toml briefing
```

Without `--config`, Jarvis looks for `$XDG_CONFIG_HOME/jarvis/config.toml`, or
`~/.config/jarvis/config.toml` if `XDG_CONFIG_HOME` is unset or empty. Launcher
setup does not write config. If you already have a working voice config, keep
it; do not run `voice-config`. If you have no XDG config and want to opt in to
voice for commands without `--config`, run this separate setup from the project root:

```fish
~/.venv/bin/python -I -B setup-local.py voice-config
```

This creates the XDG config with `[voice] enabled = true` and the absolute path
to this checkout's `models/voice/jarvis-medium.onnx`. Setup requires the model
and matching `.onnx.json` to exist and rejects a relative `XDG_CONFIG_HOME`.
Rerunning it with an existing config (including a dangling symlink) reports a
collision and leaves the config unchanged. Keep or edit an existing config
yourself; [`config.example.toml`](config.example.toml) is a silent example.

The optional `piper_model` is resolved relative to the TOML file's directory
unless it's absolute. The existing `voice.toml` still uses a relative path.
A missing selected config uses defaults (speech off), even if you passed an
explicit path. Invalid configuration names the file and exits with code 2
before producing a report.

With `[voice] enabled = true`, `status`, `health`, and `briefing` each print and
flush the full report before speaking once. Status speaks key readings,
health speaks warnings or a qualified no-warning result, and briefing adds a
greeting and the local time. Speech notes missing readings without treating
them as zero or as evidence of good health. Battery percentage uses one
decimal place in text and speech when reported.

For Piper playback, Jarvis prefers executable `bin/piper` in the running
Python's virtual environment, even without activation; otherwise it looks for
`piper` on `PATH`. Playback needs `pw-play` on `PATH`, a working PipeWire session,
and a local British English `.onnx` model with its matching `.onnx.json`.
If the model is missing or Piper synthesis or playback fails or times out,
Jarvis tries `espeak-ng` on `PATH` with `en-gb`. Each tool invocation has a
60-second timeout. Jarvis does not download speech tools or models.

- **No speech:** Check the selected file and `[voice] enabled = true`.
  Run `jarvis unmute` if you previously muted Jarvis. A busy speech lock
  also skips audio instead of queueing it.
- **Different voice:** You may be hearing eSpeak NG. Check the model path
  relative to the selected TOML, its matching `.onnx.json`, and the Piper and
  PipeWire prerequisites.
- **`jarvis: speech unavailable`:** Neither speech route completed. Check
  stderr for the reported causes; the terminal report remains usable and the
  command still exits with code 0.

## Announcement and speech controls

Manual reports always print in full and are not subject to quiet hours, session
checks, cooldown, or deduplication. `jarvis mute` applies to future manual and
automatic speech across invocations, regardless of the selected config.
`jarvis unmute` removes that override, but does not enable voice in TOML.
To stop speech already running in your foreground terminal, press **Ctrl+C**.
Jarvis stops and reaps its own current tool, does not fall back, and exits 130.
There is no global shortcut, and mute does not stop an already-running tool.

Automatic speech requires both `[voice] enabled = true` and `[announcements]
enabled = true`. Optionally set `quiet_start` and `quiet_end` together as
quoted `"HH:MM"` local times. Start is inclusive, end exclusive, and a
start later than end crosses midnight. Omitting both means no quiet hours.
Set integer seconds by kind under `[announcements.cooldowns]` (default 60,
range 0–86400; zero only disables cooldown). Supply a stable event ID, not
a new ID on each retry: the same `(kind, event ID)` is skipped for 24 hours.
Up to 128 unexpired attempts are remembered; if full, automatic speech waits
for an entry to expire. An admitted attempt counts even if it cannot play.

`--session-json` accepts an observation from a **trusted local caller** that
can verify the active session. Supply exactly `observed_ns` (Linux
`CLOCK_BOOTTIME` in nanoseconds, sampled with the flags on the same boot)
and the boolean flags `gaming`, `fullscreen`, and `locked`. All three must
be explicitly `false`, with observation age under five seconds. Omit the
observation if any answer is unknown; missing, malformed, stale, future or
busy observations all stay silent. Jarvis checks again before playback and
fallback; changes after audio starts are not monitored. There is no built-in
desktop provider: running `announce` without a trusted observation is silent
on every desktop. Do not pass guessed `false` flags in a real integration.

Speech state uses `$XDG_STATE_HOME/jarvis/` (absolute paths only), or
`~/.local/state/jarvis/`. It contains `muted`, `history.json` (and its
temporary staging file), and `speech.lock`. Use the same state location in
all invocations; don't remove the lock file while any Jarvis is running.
History stores IDs, kinds and timestamps, not spoken text. Blocked
announcements are silent no-ops (exit 0); invalid CLI/config input exits 2.

## Graphical login and timed briefings (v0.2 Phase 3)

**Keep login hooks and timers disabled.** The Phase 3 desktop check can
identify an active local logind Wayland session and use a session-bound Niri
connection to identify a focused game. It cannot establish all-clear on the
reported Niri version. Scheduled attempts therefore stay silent. Manual
commands and voice configuration are unchanged.

### Install without activation

In Fish, with the working `~/.local/bin/jarvis` launcher already set up:

```fish
set -l project /home/ame/Projects/jarvis
env PYTHONDONTWRITEBYTECODE=1 "$HOME/.local/bin/jarvis" scheduled --help
```

If it doesn't recognize `scheduled`, stop: the existing launcher isn't using
this version of the checkout. Don't replace the working voice/launcher setup.
Use an absolute XDG config directory; below, the default is `~/.config`.
The per-user manager needs to use the same XDG config and state paths as your
terminal; see the context comparison below before activation.

```fish
set -l cfg "$HOME/.config"
if set -q XDG_CONFIG_HOME[1]; and test -n "$XDG_CONFIG_HOME"
    set cfg "$XDG_CONFIG_HOME"
end
set -l units "$cfg/systemd/user"
mkdir -p "$units"
for file in jarvis-briefing@.timer jarvis-briefing@.service jarvis-login.service
    ln -sT -- "$project/integrations/$file" "$units/$file"; or break
end
```

Run these blocks in the same Fish session. `ln` leaves existing destinations
alone; stop on a collision and inspect it. The links require the checkout to
stay in place. No login entry or timer is enabled by installing these files.

### Configure login and times independently

```fish
nano "$cfg/jarvis/config.toml"
```

Keep the existing `[voice]` table and Piper model. Merge into any existing
tables (do not create duplicate TOML tables). Automatic speech requires
`enabled = true` under **both** `[voice]` and `[announcements]`. Use the desired
subset of these keys; omission means off for that trigger:

```toml
[schedule]
login_greeting = false
morning = "08:00"
evening = "18:30"
```

Change `login_greeting` to `true` only if you want the independent welcome
message. To use login only, omit both times. To use timers only, leave login
false. Each configured time must match its systemd drop-in. For example these
commands create the two drop-ins without overwriting existing files (`>?` is
Fish's no-clobber output redirection). Use your own local `HH:MM` values and
run only the pair(s) you enabled in TOML:

```fish
set -l morning_dir "$units/jarvis-briefing@morning.timer.d"
mkdir -p "$morning_dir"; and printf '[Timer]\nOnCalendar=*-*-* 08:00:00\n' >? "$morning_dir/schedule.conf"
set -l evening_dir "$units/jarvis-briefing@evening.timer.d"
mkdir -p "$evening_dir"; and printf '[Timer]\nOnCalendar=*-*-* 18:30:00\n' >? "$evening_dir/schedule.conf"
```

For a change to an existing schedule, edit both TOML and the relevant drop-in,
then `systemctl --user daemon-reload` and restart only the already-enabled
instance (`systemctl --user restart jarvis-briefing@morning.timer`, or
`jarvis-briefing@evening.timer`). Times use the machine's local time zone.
The first 60 seconds from the intended minute are eligible; a timer resumed
later is skipped, and services recheck the window and fresh session before
starting audio. A resume still inside the minute is not distinguishable from
an on-time start by the calendar timer. Repeated local times use the same slot
ID for that date. No persistence catch-up, wake request, or resident Jarvis
process is configured.

Login within five minutes either side of a configured time uses the same
daily slot ID as that briefing (including across midnight; closest slot wins).
The first admitted attempt wins, even if playback fails. Login outside these
windows is deduplicated per fresh graphical session. All three triggers share
the `briefing` cooldown and existing speech lock and mute state.

### Read-only diagnostics (no activation or speech)

**User-only acceptance:** Keep both timer instances and the login autostart
hook disabled throughout. From the graphical Fish terminal, with the existing
launcher pointing at this checkout, run:

```fish
env PYTHONDONTWRITEBYTECODE=1 "$HOME/.local/bin/jarvis" scheduled --desktop-check
for trigger in login morning evening
    env PYTHONDONTWRITEBYTECODE=1 "$HOME/.local/bin/jarvis" scheduled $trigger --check
end
```

`--check` evaluates a trigger and can exit before desktop observation (e.g.
`login-disabled`, `slot-disabled`, `quiet-hours`, or `outside-slot-window`).
`--desktop-check` evaluates desktop compatibility independently of enablement
and timing. Neither command speaks, collects metrics, or writes state.
Report only the fixed result codes:

| Desktop result | Meaning |
|---|---|
| `locked` | The active local session reported `LockedHint=yes`. |
| `gaming` | The focused window matched an exact configured app ID or Linux process `comm` name. |
| `fullscreen-unavailable` | The window was identified, but no authoritative fullscreen observation or session all-clear is available. This is expected for an ordinary window **and** for fullscreen unless another blocker takes precedence. |
| `niri-socket-unavailable` | `NIRI_SOCKET` is missing or not an absolute path. |
| `niri-session-unbound` | The connected peer could not be tied to the active logind session scope, e.g. if Niri is in a user-manager service rather than the session scope. |
| `niri-focus-unavailable` | No usable focused window or the requested process-name evidence could not be bound. |
| `session-unavailable`, `session-changed`, `session-stale` | Query failed, evidence was missing/invalid, the session changed, or the check expired. |

For game coverage, use a scratch TOML selected with `--config`; don't change
the working voice config. Set a known local `game_app_ids` entry under
`[schedule]`, leave `game_process_names` omitted, and arrange for the game
to have focus at sample time (e.g. start the check with a short `sleep` and
switch to the game). Then repeat using only the known `game_process_names`
entry. Matching is exact and case-sensitive; Linux `comm` is limited to 15
UTF-8 bytes here and is not the command line or executable path. Report
whether each produced `gaming`, not the identifier. A nonmatch never clears
gaming. With a plain window, then with a non-game explicitly fullscreen,
expect `fullscreen-unavailable` if the session and window bind. If safe to
test a lock locally, arrange for the read-only check to run after locking and
check the fixed result after unlocking; `LockedHint=no` cannot establish
unlocked.

A terminal check is not evidence of the installed oneshot's environment or
identity. Leave hooks and timers disabled; do not import the environment, run a
transient unit, or spoof flags for these checks. No raw window titles,
environment, or session details are needed. See the
[verification record](docs/phase-3-verification.md) for coverage and the
proposed manual blocker.

### Opt-in activation, inspection, and disabling

The commands below are deferred until coverage and separate activation are
approved. They **change** the user manager and are not part of the read-only
checks:

```fish
systemctl --user daemon-reload
systemctl --user enable --now jarvis-briefing@morning.timer
systemctl --user enable --now jarvis-briefing@evening.timer
```

For login opt-in only, with `login_greeting = true` and a desktop implementing
XDG autostart, install the entry separately. It takes effect at the next
graphical login, not when Fish starts. It does not run when installed:

```fish
systemctl --user daemon-reload
mkdir -p "$cfg/autostart"
ln -sT -- "$project/integrations/jarvis-login.desktop" "$cfg/autostart/jarvis-login.desktop"
```

```fish
systemctl --user list-timers --all 'jarvis-briefing@*.timer'
systemctl --user status jarvis-briefing@morning.timer jarvis-briefing@evening.timer jarvis-login.service --no-pager
journalctl --user --no-pager -n 30 -u jarvis-briefing@morning.service -u jarvis-briefing@evening.service -u jarvis-login.service
```

An inactive oneshot after completion is normal. Scheduled suppression reports
fixed reason codes, not window titles, session IDs, settings values, or
spoken content. Do not manually start an actual service as an eligibility
test. To disable all Phase 3 triggers (or select the relevant lines):

```fish
systemctl --user disable --now jarvis-briefing@morning.timer
systemctl --user disable --now jarvis-briefing@evening.timer
systemctl --user stop jarvis-briefing@morning.service jarvis-briefing@evening.service jarvis-login.service
mv -nT -- "$cfg/autostart/jarvis-login.desktop" "$cfg/autostart/jarvis-login.desktop.disabled"
nano "$cfg/jarvis/config.toml"
```

Set `login_greeting = false` and remove the relevant time keys from TOML; leave
the manual voice config in place. The move backs up only a login link you
installed; if the backup name exists, choose a new name and verify the
original `.desktop` path is gone. No package or shell startup change is needed.

## Offline verification

From the project root with the dependencies already available:

```fish
env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -m unittest discover -s tests -p 'test_*.py' -v
```

The suite uses project-local launcher/config fixtures and mocks for metrics and
speech; it does not play audio. For the dependency-free, no-metrics-import run
and the startup measurements, see the [Phase 1 verification record](docs/phase-1-verification.md).

### Manual speech controls (v0.2 Phase 2)

In Fish from the checkout, with your existing audio setup, use a scratch
state directory so your usual mute preference is untouched:

```fish
set -l speech_state (mktemp -d "$PWD/tests/manual-speech.XXXXXX")
test -n "$speech_state"; or return 1
env XDG_STATE_HOME="$speech_state" jarvis mute
env XDG_STATE_HOME="$speech_state" jarvis --config voice.toml status
env XDG_STATE_HOME="$speech_state" jarvis unmute
env XDG_STATE_HOME="$speech_state" jarvis --config voice.toml announce briefing smoke "This must not play."
env XDG_STATE_HOME="$speech_state" jarvis --config voice.toml briefing
```

Check the muted status prints the full report silently. After unmuting, rerun
`announce` without an observation; it stays silent even with automatic
speech enabled in a separate test config. Check the restored briefing prints
first and uses the original voice. Rerun briefing and press Ctrl+C while it
speaks: playback should stop without fallback, then the next briefing should
be able to speak. Use the [offline fixtures](docs/phase-2-verification.md) for
controlled gaming/fullscreen/lock/unknown, clock, and concurrency checks;
never substitute a fake clear observation on a real desktop. Manual audio
checks are pending.

### Manual fresh-shell verification (v0.2 Phase 1)

After launcher setup, open a **new Fish terminal with no venv active**.
Do not start it from an activated shell.
Run the following outside the checkout. If `VIRTUAL_ENV` is set, `type -t jarvis`
isn't `file`, or `command -s jarvis` doesn't show `$HOME/.local/bin/jarvis`,
stop before running reports. Use `type -a jarvis` to identify a shadowing Fish
function/alias or another executable on `PATH`; don't overwrite either.
Use your checkout's absolute path if different.

```fish
cd "$HOME"
set -q VIRTUAL_ENV; and echo "A venv is active; stop here."
type -t jarvis
command -s jarvis
type -a jarvis
readlink -- "$HOME/.local/bin/jarvis"
```

For the verified installation, the link target should be `$HOME/.venv/bin/jarvis`.

```fish
set -l project /home/ame/Projects/jarvis
for report in status health briefing
    jarvis $report
    jarvis --config "$project/config.example.toml" $report
end
```

Confirm both invocations print a full report for each command. With the
voice-enabled XDG config and working local audio, the first prints before one
audible summary; the explicit example stays silent, proving the override.
With no XDG config, both should be silent; that checks the defaults but not
a distinguishable override. The user confirmed the fresh-shell checks,
including the explicit override; see the [Phase 1 record](docs/06-plan.md#v02-phase-1-simpler-cli-launcher).

### Original v0.1 manual check

For a manual check of the original explicit configs, run these from
the project root with the existing environment active:

```fish
for report in status health briefing
    jarvis --config voice.toml $report
    jarvis --config config.example.toml $report
end
```

With `voice.toml`, confirm the full terminal report appears before one short,
command-specific summary is heard. With `config.example.toml`, confirm the
full report appears with no speech. See the
[Phase 4 verification record](docs/06-plan.md#phase-4-verification-record)
for the evidence already recorded.

---

# Project Template

Reusable docs structure for new projects. Existing repos keep their own conventions.

## Start a new project

1. Click **Use this template → Create a new repository**
   (or: `gh repo create my-app --template zelda19/project-template --private --clone`).
2. Describe the project to your agent.
3. Ask it to interview you and fill the relevant docs (prompt below).
4. Review the docs yourself before approving implementation.
5. Implement one verified phase at a time, in a fresh session per phase.

## Reusable prompt

```
Read AGENTS.md and docs/. Ask me about missing requirements, then propose
updates to the relevant documents. Mark unknowns explicitly. Wait for
approval before implementing.
```

## Docs

| File | Purpose |
|---|---|
| `docs/01-prd.md` | What and why |
| `docs/02-trd.md` | How: stack and architecture |
| `docs/03-design.md` | Screens, components, visual rules |
| `docs/04-appflow.md` | User journeys and navigation |
| `docs/05-schema.md` | Data models and API contracts |
| `docs/06-plan.md` | Phased checklist with verification |

Keep sections short. Write `Not applicable` instead of inventing content (e.g. no database needed).
Update docs alongside code, since stale docs mislead the agent.
