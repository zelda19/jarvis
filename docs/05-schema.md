# Schema

## Models
| Model | Fields | Notes |
|---|---|---|
| Speech mute | `muted` marker | Presence silences future attempts; absence defers to config. |
| Announcement history | `history.json`: array of `[kind, event_id, admitted_unix_seconds]` | At most 128 entries, reserved under `speech.lock`, written atomically via `history.next`. Dedup covers the same kind and ID for 86400 seconds. Wall clock regressions can prolong suppression. |

## Relationships
- State is shared across manual and automatic invocations using the same absolute `$XDG_STATE_HOME/jarvis` or `~/.local/state/jarvis`; it is separate from config selection. No database.

## API contracts
- `jarvis announce KIND EVENT_ID TEXT [--session-json JSON]`: lowercase kind
  `[a-z][a-z0-9_-]{0,31}`, event ID `[A-Za-z0-9_.:-]{1,128}`, and nonblank
  text up to 512 characters. The observation contains exactly `observed_ns`
  (integer `CLOCK_BOOTTIME` nanoseconds), `gaming`, `fullscreen`, and `locked`.
  Missing evidence or a flag other than boolean false blocks speech, as does
  an observation from the future or at least five seconds old. The caller is
  responsible for measuring these facts in the current active local session.
- Bad CLI input or config exits 2. Policy skips (including invalid
  observations) exit 0. Speech failures report a diagnostic without changing
  the normal exit; foreground cancellation exits 130.
- `[schedule]` accepts `login_greeting` (boolean, default false), `morning`
  and `evening` (optional distinct quoted `HH:MM` times). A timer instance's
  `OnCalendar` must match the configured time. `game_app_ids` and
  `game_process_names` default to empty arrays. Each holds up to 64 nonblank
  printable strings (max 255 and 15 UTF-8 bytes per item, respectively).
  Matches are exact and case-sensitive; process names are Linux `comm`,
  not paths or command lines. A match is a blocker, never an allowlist.
- `jarvis scheduled {login,morning,evening} [--check]` has no external
  session input. The internal provider must identify the active local
  graphical session and return complete booleans for gaming/fullscreen/lock,
  observed less than five seconds ago in `CLOCK_BOOTTIME`. Login also needs an
  authoritative same-clock login timestamp with age below 60 seconds. The
  shipped logind/Niri adapter returns only blocker or unavailable codes.
  Skips log fixed reason codes and exit 0 except invalid config (2);
  `--check` never acquires the lock or writes state.
- `jarvis scheduled --desktop-check` takes no trigger and evaluates the adapter
  using valid config even when scheduling and announcements are disabled. It
  returns a fixed compatibility code and exits 0 (invalid config: 2,
  foreground cancellation: 130). No metrics, playback, or speech state access.
- The `briefing` history entries use `slot:YYYYMMDD:morning` or
  `slot:YYYYMMDD:evening` for timer and nearby login attempts, or
  `login:<boot-id>:<login-boottime-ns>` for standalone login. These opaque
  deduplication keys are state only, never printed by the scheduled runner.
