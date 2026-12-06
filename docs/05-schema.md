# Schema

## Models
| Model | Fields | Notes |
|---|---|---|
| Voice mute | `muted` marker | Presence blocks new capture and playback; absence defers to config. |
| Gaming mode | `gaming` marker | Presence blocks automatic speech only; persists across invocations until removed. |
| Master switch | `disabled` marker | Absence enables Jarvis; presence blocks chat and new speech stages. |
| Announcement history | `history.json`: array of `[kind, event_id, admitted_unix_seconds]` | At most 128 entries, reserved under `speech.lock`, written atomically via `history.next`. Dedup covers the same kind and ID for 86400 seconds. Wall clock regressions can prolong suppression. |

## Relationships
- v0.2 state is shared across manual and automatic invocations using the same absolute `$XDG_STATE_HOME/jarvis` or `~/.local/state/jarvis`; it is separate from config selection. No database for this state.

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
- `jarvis [--config PATH] chat` accepts one deterministic allowlisted input per line after
  trimming surrounding whitespace and case folding. `help` lists the exact
  commands and aliases. `exit`, `quit`, and EOF exit 0; Ctrl+C at the prompt
  exits 130. Ctrl+C during speech cancels only that reply, without fallback.
  Disabled chat exits 0 with a diagnostic and no greeting or query. No
   transcript is saved.
- `[ask]` permits only boolean `enabled` (default `false`) and numeric
  `timeout_seconds` (default `30.0`, greater than 0 and at most 300).
  The timeout bounds the HTTP exchange and socket I/O. It assumes foreground
  Linux execution with `SIGALRM` unblocked; an active process alarm is refused.
  See [`ask.py`](../src/jarvis/ask.py).
  Opted-in `/ask <question>` preserves question casing after surrounding
  whitespace is trimmed. The question is limited to 4096 UTF-8 bytes.
  Each request is a stateless `POST` to
  `http://127.0.0.1:8080/v1/chat/completions` with one user message,
  `max_tokens` 256, `stream` false, `cache_prompt` false, and
  `chat_template_kwargs.enable_thinking` false. The option requests a template
  behavior; server support is not established by HTTP success alone. A
  reasoning-only reply produces a diagnostic rather than displaying reasoning.
  Accept at most
  64 KiB of response body, reading one extra byte to detect overflow; errors return to chat. Jarvis saves no transcript;
  upstream service logging is outside its control.
- `/note <exact relative path>` shares `[ask]` opt-in and requires a foreground
  interactive terminal. With memory disabled, its root is `src/jarvis/note_fixtures/`; available
  synthetic fixtures are `Context.md`, `conversation/Example.md`, and
  `journal/Example.md`. A composed message includes the source, question,
  and untrusted note and is limited to 8192 UTF-8 bytes. The exact message is
  previewed as a JSON string; queued input is discarded before one fresh
  uppercase `Y` authorizes submission. Any other key cancels. After confirmation the server renders and tokenizes the message.
  Generation requires at most 3840 prompt tokens to reserve 256 tokens for output. Successful
  text replies are labeled with the application-supplied source path.
  Paths must be exact relative Markdown paths; unsafe links, traversal,
  nonregular or multiply linked files, and unavailable fixtures are rejected.
- `/recall <question>` shares `[ask]` opt-in and the foreground terminal,
  preview, fresh confirmation, source label, and 8192-byte complete-message
  limit. With memory disabled it reads only the three fixtures above via the safe reader; an
  unavailable or unsafe candidate fails the request. Scores count distinct
  casefolded non-stopword whole-token overlaps with note content. A unique
  positive leader is selected; ties and no matches do not submit. Later
  `/ask` requests contain no recall history.
- `[memory]` allows only boolean `enabled` (default `false`), `root`, and
  `recall_paths`. Enabled mode requires a canonical absolute or `~/` root;
  the list defaults to empty and accepts at most 32 unique canonical relative
  Markdown paths. Enabled `/note` can read an exact root-relative path outside
  that list; enabled `/recall` requires 1–32 registered paths. No root access
  occurs during config loading or startup, and `/ask` does not read notes.
  There is no scan, mixing, or fallback. Confined reads reject symlinks,
  nonregular and multiply linked files, unsafe or changed files, and files
  over 8192 bytes. A recall reads at most 128 KiB of candidate contents and
  fails if any candidate is unsafe or oversized. Preview occurs after reading;
  fresh `Y` authorizes sending the snapshot, not the read.
- `jarvis mic-check` performs one explicit capture diagnostic and bypasses
  TOML. Master disable and mute block it. Success reports duration, RMS and
  cleanup (exit 0); unavailable/changed route, timeout or capture error exits
  1; Ctrl+C exits 130. No audio or settings are saved.
- `jarvis voice-check --model PATH [--grammar]` reuses the USB diagnostic capture and
  prints JSON-escaped transcript text, intent, model-load-plus-decode time,
  and process peak RSS. Match exits 0; rejected input exits 2; diagnostic
  failure exits 1; Ctrl+C exits 130. Decoding is unrestricted unless
  `--grammar` is set. An intent is never executed.
- Optional `[voice_input]` requires `python` and `model` paths, relative to
  the config file or absolute. It enables Stage 3 entry points only; `[voice]`
  still controls replies. The shared mute marker blocks both new capture and
  playback. No transcript is saved.

## v0.3 proposal: Planning data

The separate planner database uses local calendar dates (`YYYY-MM-DD`).
Weeks are keyed by their Monday date. An activity date is stored as entered,
not recomputed from its save time or a later time-zone change.

| Record | Fields and invariants |
|---|---|
| Goal | Stable ID, user-authored title, measurement unit, state (`active`, `paused`, `completed`, `cancelled`). The unit is fixed once used by a target or progress entry. Only explicit user actions change goal state. |
| Weekly target | Planning item ID and week start (unique together), positive whole amount in the item's unit. An item may be a personal goal or a standalone subject without a goal state. Edit current or future weeks only; an unset target is not zero. |
| Progress entry | Stable ID, planning item ID, activity date (not in the future), positive whole amount in the item's unit, and void marker. Update the same ID for corrections, including date corrections; void rather than delete. |
| Commitment | Stable ID, title, nullable goal ID, scheduled date, state (`open`, `completed`, `cancelled`). Reopen explicitly; only explicit reschedule changes the scheduled date and retains the prior date in history. New or rescheduled dates are today or later. |
| Commitment move | Stable ID, commitment ID, previous date and new date. Written atomically with an explicit date change; a same-date request adds no move record. |
| Reflection | Week start (unique), private user-authored text. Optional and independent of totals and following-week targets. |

Confirmed commitment deletion removes only that commitment and its move rows
in one transaction. Cancellation preserves both. Neither changes weekly actuals.

Weekly actuals sum non-void progress entries by planning item and activity week, even
if that week had no target or the goal's current state has changed.
Commitments never write progress entries, and changing a target never
changes the actual. For example, log 30 minutes for Tuesday's walk and mark
the walking commitment complete: the total is still 30, even if the
commitment is reopened. Correct that log to 25 and the total is 25, not 55;
void it and the total is 0. No elapsed time or shutdown changes these
records.
