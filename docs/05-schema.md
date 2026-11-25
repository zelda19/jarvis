# Schema

## Models
| Model | Fields | Notes |
|---|---|---|
| Speech mute | `muted` marker | Presence silences future attempts; absence defers to config. |
| Gaming mode | `gaming` marker | Presence blocks automatic speech only; persists across invocations until removed. |
| Master switch | `disabled` marker | Absence enables Jarvis; presence blocks chat and new speech stages. |
| Announcement history | `history.json`: array of `[kind, event_id, admitted_unix_seconds]` | At most 128 entries, reserved under `speech.lock`, written atomically via `history.next`. Dedup covers the same kind and ID for 86400 seconds. Wall clock regressions can prolong suppression. |

## Relationships
- State is shared across manual and automatic invocations using the same absolute `$XDG_STATE_HOME/jarvis` or `~/.local/state/jarvis`; it is separate from config selection. No database.

## API contracts
- `jarvis announce KIND EVENT_ID TEXT [--session-json JSON]`: lowercase kind
  `[a-z][a-z0-9_-]{0,31}`, event ID `[A-Za-z0-9_.:-]{1,128}`, and nonblank
  text up to 512 characters. `--session-json` remains accepted for CLI
  compatibility but is ignored; required logind evidence is checked directly.
- `jarvis gaming {on,off}` idempotently creates/removes the private `gaming`
  marker without loading TOML. `off` removes only this blocker. Success exits
  0; speech state error exits 1. Neither command stops current playback.
- `jarvis disable` and `jarvis enable` create or remove only `disabled`,
  respectively. They are silent and idempotent. `jarvis state` prints
  `enabled` or `disabled` and is read-only. All three bypass config and exit
  0 on success, 1 on a state error. The `scheduled` dispatch suppression code
  is `jarvis-disabled`; the read-only `--desktop-check` remains available.
- `[personality].address` is an optional nonblank printable single-line string,
  default `sir`. Leading and trailing spaces are trimmed; the table allows
  only `address`.
- Bad CLI input or config exits 2. Policy skips exit 0. Speech failures report
  a diagnostic without changing the normal exit; one-shot foreground
  cancellation exits 130.
- `[schedule]` accepts `login_greeting` (boolean, default false), `morning`
  and `evening` (optional distinct quoted `HH:MM` times). A timer instance's
  `OnCalendar` must match the configured time. Deprecated `game_app_ids` and
  `game_process_names` remain accepted with their original validation but
  have no effect.
- `jarvis scheduled {login,morning,evening} [--check]` has no external
  session input. Both automatic entry points require the current user's
  active local seated logind user session (Wayland/X11) and a valid
  `LockedHint=no`, freshly queried within a two-second boottime budget.
  Login also needs logind session creation timestamps on the monotonic and
  realtime clocks, both with age in `[0, 60)` seconds. No compositor or
  fullscreen evidence is requested.
  Skips log fixed reason codes and exit 0 except invalid config (2);
  `--check` never acquires the lock or writes state.
- `jarvis scheduled --desktop-check` takes no trigger and evaluates the adapter
  using valid config even when scheduling and announcements are disabled. It
  returns `session-eligible` or a fixed logind failure code and exits 0
  (invalid config: 2, foreground cancellation: 130). No login freshness,
  metrics, playback, or speech state access.
- The `briefing` history entries use `slot:YYYYMMDD:morning` or
  `slot:YYYYMMDD:evening` for timer and nearby login attempts, or
  `login:<boot-id>:<login-monotonic-ns>` for standalone login. These opaque
  deduplication keys are state only, never printed by the scheduled runner.
- `jarvis [--config PATH] chat` accepts one allowlisted input per line after
  trimming surrounding whitespace and case folding. `help` lists the exact
  commands and aliases. `exit`, `quit`, and EOF exit 0; Ctrl+C at the prompt
  exits 130. Ctrl+C during speech cancels only that reply, without fallback.
  Disabled chat exits 0 with a diagnostic and no greeting or query. No
  transcript is saved.
