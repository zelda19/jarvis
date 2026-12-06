# v0.2 Phase 3 verification

## Initial offline run — failed

From the JARVIS checkout root, command actually run:

```sh
python -I -S -B tests/phase3_fixture.py tests && python -I -S -B tests/phase3_fixture.py measure
```

The runner isolates HOME, XDG paths, PATH and temporary files under `tests/`,
inserts a stub metrics module that raises on unmocked calls, and runs existing
and new regressions. The earlier speech tests start only fixture-owned
Python fake tools; process cancellation targets only fixture children.
The integration checks inspect shipped text files, not a systemd manager.

Observed **62 tests in 5.077 s; 1 failure; exit 1**. The failing test,
`test_check_is_read_only_and_mute_and_quiet_still_apply`, expected
`quiet-hours` but received `muted`. The test patches `jarvis.schedule.datetime`
but `policy_reason()` uses `jarvis.speech.datetime` for quiet hours. The next
correction should pin the latter clock in that fixture, then verify in a
separately authorized attempt. No correction or retry was performed.

The initial invocation did not reach the focused tests or resource measurements.

## Approved correction — offline pass

The schedule fixture now gives `jarvis.schedule.datetime` and
`jarvis.speech.datetime` the same controlled local clock. The regression checks
preflight just before 08:00, `quiet-hours` at the inclusive 08:00 start in
both preflight and trigger mode before desktop observation, and clear login
preflight at the exclusive 08:01 end. It also checks `muted` outside quiet
hours and confirms no preflight state, history, report, or audio. The full
suite also covers quiet hours that cross midnight. Production policy is unchanged.

Run once from the project root, stopping on failure:

```sh
python -I -S -B tests/phase3_fixture.py focused && python -I -S -B tests/phase3_fixture.py tests && python -I -S -B tests/phase3_fixture.py measure
```

Observed exit 0: **14 focused tests in 0.056 s (OK)**, then **62 full tests in
5.152 s (OK)**, then the resource samples below. Before execution, the runner,
tests, and staged launcher and audio helpers were inspected: filesystem writes
and cleanup were limited to fresh project-local fixtures; no real launcher or
config was changed, and no real collectors, audio tools, or session manager ran.

**Lesson:** In a time-dependent integration fixture, drive every module's wall
clock from the same mock and assert the boundary and its exact suppression reason.

## Isolated resource measurements

Python 3.14.10 (`/usr/sbin/python`), seven alternating runs per case with voice,
announcements, and login greeting opted in, using the shipped unsupported
provider. Each CLI child exited 0 with `scheduled: suppressed: session-unsupported`;
the runner verified no speech state was created. Linux `wait4` reports CPU and
peak RSS for the CLI child only; wall and CPU include interpreter startup.

| Case | Runs | Median wall | Median user + system CPU | Max peak RSS |
|---|---:|---:|---:|---:|
| `login-check` | 7 | 94.285 ms | 92.482 ms | 20,476 KiB |
| `login-trigger` | 7 | 95.072 ms | 94.018 ms | 20,476 KiB |

These samples do not establish a performance difference or quantify the cost
of a real desktop probe, report collection, synthesis, playback, the user
manager, or idle, gaming, or battery impact.

## Superseded desktop compatibility experiment

The user reports Niri 26.04 (`8ed0da4`), logind Wayland with active yes and
state active, `LockedHint=no`, and `NIRI_SOCKET` present. Their focused-window
IPC includes `app_id`, `pid`, `layout`, and `focus_timestamp`, but no explicit
fullscreen. This is user-supplied evidence, not a live test of Jarvis or a
user-service context. No live desktop, process list, device, user manager,
activation hook, or audio was queried by the implementer. User-only
[acceptance steps](../README.md#read-only-diagnostics-no-activation-or-speech)
keep the login hook and timers disabled.

The adapter does not trust environment session IDs. It requires the current
UID's logind display session to be a local active, seated Wayland user
session. It uses only the inherited socket path, rejects a peer outside
that session scope even if the UID matches, and never scans sockets or
imports the user-manager environment. This conservatively rejects Niri or a
game process if launched in a separate user-manager cgroup: scope membership
and actual service context on the target remain unverified. Focus timestamps
describe the last focus change, not when the IPC observation was taken;
long-lived focus is normal. Jarvis requests a fresh response on demand and
rejects an expired query or a changed session. Process matching depends on
the IPC PID and current same-user/session `comm`; it is not proof of the
window's process lifetime or that only known games are running.

### Fullscreen decision

- Niri's reported `FocusedWindow` cannot distinguish fullscreen from a tiled
  or maximized window of the same size. Neither layout geometry, output
  geometry, nor `focus_timestamp` is fullscreen evidence.
- Wayland's
  [`ext_foreign_toplevel_list_v1`](https://wayland.app/protocols/ext-foreign-toplevel-list-v1)
  enumerates toplevels and exposes metadata but no fullscreen state enum.
  The separate
  [`zwlr_foreign_toplevel_manager_v1`](https://wayland.app/protocols/wlr-foreign-toplevel-management-unstable-v1)
  can report the explicit `fullscreen` state enum (value `3`, since v2). A usable
  adapter would need the compositor to advertise that version (or an
  equivalent explicit-state protocol), bind the connection to the same
  active session, verify initial enumeration and completed state updates,
  and establish coverage for the relevant visible windows, including across
  outputs/workspaces and the target's XWayland setup if applicable. A
  positively reported fullscreen window can block; missing state, incomplete
  enumeration, or an ambiguous mapping cannot clear. The user's IPC result
  does not tell us whether that foreign-toplevel protocol is advertised or
  whether its coverage is adequate. No such client or dependency was added.
- Client-owned `xdg_toplevel.configure` state is not a session-wide observer.
  A compositor-version change, rules, daemon or helper is not needed for this
  patch. No negative fullscreen result is issued until reliable explicit
  state and coverage are verified; `LockedHint=no` and game nonmatches also
  cannot establish safety. No login timestamp is trusted by this adapter.

### Future manual blocker proposal (not implemented)

If separately approved, `jarvis gaming on` could create a private
`gaming` marker in the existing XDG speech-state directory; `jarvis gaming off`
could remove only that marker idempotently. With the marker present,
automatic paths (`announce` and `scheduled`) would skip before collection and
recheck before synthesis/playback/fallback. It would persist until explicitly
removed, remain separate from `mute` and manual reports, and share existing
speech state safety rules. `off` would remove the extra blocker only: it would
not set a desktop flag to false, override unknown/other blockers or schedule
policy, or interrupt an already-playing utterance. Neither command nor marker
is implemented here.

### Desktop compatibility offline verification

Run once from the project root, stopping on the first failed command:

```sh
git diff --check && python -I -S -B tests/phase3_fixture.py focused && python -I -S -B tests/phase3_fixture.py tests
```

Exit 0: **25 focused tests in 0.116 s**, then **73 full tests in 5.267 s**.
The runner and test side effects were inspected first. The new tests mock
logind, sockets, and the desktop clock and use a project-local fake `/proc`
tree. Existing regressions use project-local temporary state, mock metrics
and audio, and run only the staged fixture launchers and fake Python speech
tools. They exercise wrong peer/scope, malformed or stale replies, changed
session, exact positive matches, check-only output and the unchanged
disabled fast path. They do not verify real protocol advertisement,
session binding on the target, or playback. No resource measurements were
rerun.

## Approved policy change

Phase 3 now uses bounded logind checks for both automatic paths. The earlier
Niri/foreign-toplevel evaluation is historical: neither unknown fullscreen
nor an unavailable compositor can suppress speech. `LockedHint=no` is
required for the lock gate only; it is a compositor/session-maintained hint,
not a separate verification of what the lock screen is showing.

Login additionally checks logind's monotonic and realtime session creation
stamps against the corresponding clocks. Both must be present, not in the
future, and younger than 60 seconds. This avoids admitting ordinary stale
sessions after suspend or a wall-clock adjustment alone. It measures logind
session creation, not graphical readiness. Fresh checks and session identity
comparison reduce races; there is no continued monitoring during playback.

`gaming on/off` now implements the proposed automatic-only marker.
The deprecated caller-supplied JSON and valid game matching lists are
accepted for compatibility but ignored. The `--desktop-check` syntax
is unchanged; it reports logind only. Without the gaming marker there is
no automatic protection against interruptions while gaming or fullscreen.
No hooks, timers, live system, device, or playback were used for the offline
verification. At that stage, user acceptance was still pending; see the
[scratch Fish walkthrough](../README.md#read-only-diagnostics-no-activation-or-speech).

### Current offline verification

Ran once from the project root:

```sh
git diff --check && python -I -S -B tests/phase3_fixture.py focused && python -I -S -B tests/phase3_fixture.py tests
```

Exit 0: **34 focused tests in 0.230 s**, then **74 full tests in 4.882 s**.
The runner blocks unmocked logind calls, isolates fixture files under `tests/`,
and stubs metrics; automatic subprocess regressions inject a fake session
and launch only fixture-owned Python speech tools. Cases cover eligibility
without a compositor, required logind evidence, separate login freshness,
both automatic gaming blockers, unaffected manual voice, rechecks, quiet
hours, mute, cooldown, deduplication, and concurrent speech locking. No
live checks or new measurements were performed.

## Live evening briefing

The user heard the automatic evening briefing at 18:30 in the original JARVIS
voice, without manual intervention. For that run, the user-supplied systemd
journal reports a start at 18:30:00 and a finish at 18:30:09, with 7.240 seconds
of CPU time, 9.098 seconds of wall-clock time, and 187.7 MiB peak memory.

This is one real systemd user service run, distinct from the isolated
resource measurements above. It verifies the evening briefing only.

## Graphical login greeting withdrawn

The user reported that the graphical login greeting did not work and explicitly
withdrew it from Phase 3 acceptance. This is not a pass; no debugging or repeat
check is planned. Earlier login fixtures and diagnostics above are historical
evidence, not proof of a working graphical login greeting. The implementation,
systemd units, runtime configuration, and timer state were not changed. The
user can [back up the installer-created autostart symlink](../README.md#back-up-the-withdrawn-login-autostart-link)
without changing any of those.

## Phase 3 closeout

The user approved closing Phase 3 under revised criteria. The 18:30 evening
briefing is confirmed live by the user-observed original JARVIS voice and the
systemd journal above. The morning timer remains available and its automated
verification passed. The user waived live verification because they rarely
use it in the morning; no live pass is claimed. The graphical login greeting
remains withdrawn, not passed.

The live missed-slot-after-resume reliability check remains open under
[Phase 7](plan/roadmap.md#v02-phase-7-performance-and-reliability). It has not passed
live verification and is not a Phase 3 gate. Phase 4 was later withdrawn, not
completed. [Phase 5 interactive `jarvis chat`](plan/roadmap.md#v02-phase-5-interactive-jarvis-chat)
is the next development milestone, as a proposal only.

## Changed paths

- Desktop follow-up: `src/jarvis/desktop.py`, `tests/test_desktop.py`, plus
  the CLI/config/schedule, focused runner/tests, example and docs listed below.
- `src/jarvis/{cli,config,schedule,speech}.py`, `config.example.toml`
- `integrations/jarvis-briefing@.service`, `integrations/jarvis-briefing@.timer`,
  `integrations/jarvis-login.service`, `integrations/jarvis-login.desktop`
- `tests/test_cli_config.py`, `tests/test_schedule.py`, `tests/phase3_fixture.py`
- `README.md`, `docs/{01-prd,02-trd,05-schema,06-plan,phase-3-verification}.md`
