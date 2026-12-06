# Plan

One phase at a time. Tick a box only after its verification passes.

## Current: maintenance mode

Prioritize issues and improvements observed in daily use. No new feature
milestone is active. Tagging and publication require separate approval.

## Release stabilization (complete)

- [x] The user accepted the stabilization results. See the
  [draft release notes](../CHANGELOG.md#v030-unreleased).

Stabilization evidence: 187 isolated regressions passed, including a
regression test for compact Home refresh errors. Markdown links and
`git diff --check` passed. The example config
keeps speech, announcements, model requests, intent routing, real-root
memory, and memory writes off by default. An offline scratch wheel included
the Flight Deck modules and preserved all three fixture files byte-for-byte;
the packaged CLI exposed `tui --flight-deck`. The README Fish install steps
also passed in a fresh scratch venv: `pip install .`, `status` with the example
config, and optional launcher setup with an isolated home.

| Measurement | Result |
|---|---|
| Installed Flight Deck startup | 96.9 ms median to first full 96×26 frame; 95.6–98.3 ms across seven launches. |
| Flight Deck idle CPU | No CPU ticks recorded over five seconds at 100 ticks/sec; below sample resolution, not proof of zero CPU. |
| Flight Deck resident memory | 25.96 MiB idle RSS; JARVIS process only, excludes model server. |
| Local inference | Qwen3 4B Instruct 2507 Q4_K_M on the already-running loopback server; four short, stateless requests through `ask()` took 5.786, 5.290, 6.645, and 6.505 s end to end. Subsequent median: 6.505 s. No notes supplied; not a cold model-load or token-throughput measurement. |

Review fixes: share report vocabulary without importing CLI internals,
enforce request expiry even with buffered input, and preserve the source
label when a long reply fills the scrollback. The static Flight Deck
prototype remains the linked visual reference; local scratch artifacts
are not release inputs. Existing v0.2 manual and reliability checks retain
their recorded status.

**Lesson:** Check deadlines before draining buffered input, and reserve
space for source attribution when trimming model replies. Reserve the compact
Home snapshot row before allocating space to a wrapped error notice.

## Completed

- [M1–M6: typed AI, memory, and intent routing](plan/milestones.md)
- [Flight Deck integration](#flight-deck-integration-complete)
- [Flight Deck visual refinement](#flight-deck-visual-refinement-complete)

## Historical and paused work

- [v0.1–v0.3 and USB speech roadmap](plan/roadmap.md): includes open manual
  and reliability checks, withdrawn work, and indefinite holds. This release
  review does not close or resume those items.
- [v0.2 release status](plan/roadmap.md#v02-release-status)
- [Deferred architecture improvements](#deferred-architecture-improvements-not-approved-for-implementation)

## Deferred architecture improvements (not approved for implementation)

- **Memory request workflow:** Preview, authorization sequencing, and
  submission checks are spread across the CLI, note, and ask modules. After
  user-confirmed M4 live acceptance, propose a minimal module that owns the
  exact previewed snapshot and its submission workflow. Keep keyboard
  confirmation in the terminal adapter. Preserve existing permissions,
  runtime behavior, and the 166-test regression baseline.
## Flight Deck visual refinement (complete)

- [x] User reported visual live acceptance passed for the
  [approved final terminal frames](../prototypes/flight-deck-final.md).
  Earlier offline verification captured 96×26, 72×22, and 40×12 frames in
  `xterm-256color` and monochrome `vt100`.

## Flight Deck integration (complete)

**Complete.** The user reported Flight Deck live acceptance passed.

- [x] Integrate and verify the resulting dashboard.

1. **Dashboard:** Extend the existing `curses.wrapper` TUI, using the
   [Flight Deck frames](../prototypes/jarvis-command-center.md#01--flight-deck--recommended)
   as the visual reference. Keep the static core, large conversation pane,
   and read-only summary rails. Reuse the existing collector and report
   builder: collect once on explicit refresh and render panels from that
   snapshot. Timestamp it and retain last-known readings on failure. Keep
   existing Planning and Voice views; do not add periodic probes.
2. **Navigation:** Keep numbered views `0`–`7`, Tab/Shift+Tab focus, arrows,
   Page Up/Down, Esc, and context-specific shortcuts. Use three panes from
   96×26, two from 72×22, one from 40×12, and a resize hint below. Preserve
   drafts, focus, scroll, and confirmation state on resize; shortcuts are
   literal text while composing. Keep ASCII and non-color fallbacks.
3. **Chat and memory:** Keep Rich CLI output and the curses renderer separate.
   Share only command lookup, intent validation, and the workflow that owns
   the exact memory snapshot; keyboard input and preview drawing stay in
   the terminal adapters. Retain the stateless M1 exchange and keep the
   bounded transcript in RAM only. Exact commands bypass inference; M6
   uses the existing strict report allowlist and fresh Enter before a
   text-only report. Memory browsing is explicit and read-only: show
   packaged fixtures or separately authorized registered paths and bounded
   M5 entries. Filter visible filenames only. No recursive scan, indexing,
   root reads at startup, automatic attachment, or model request on browse.
   Keep M2–M4 budgets and source labels. `/note` and `/recall` require fresh
   uppercase `Y` after exact preview, before token preflight or submission.
   `/remember` keeps the separate write opt-in, exact preview, fresh `Y`,
   and atomic create-only publication. Never edit an existing note.
4. **Responsive inference:** Start with one short-lived local Python worker
   process per confirmed submission (or opted-in classification), not a
   thread: the existing model deadline uses main-thread `SIGALRM`. Give
   the worker only the bounded request, not a root or vault config.
   Prototype a blocking wait on terminal and worker events; handle curses
   buffered keys and resize wakeups without an idle polling loop. Show
   waiting, confirmation, completion, cancellation, timeout, and error as
   text. Cancel or quit by closing the request and reaping the worker; do
   not claim cancellation stops server-side generation. Discard stale
   results, recheck master disable before submission and dispatch, and
   keep deterministic reports usable while inference is pending.
5. **Verification:** Add fake-screen and synthetic-root cases, plus a
   pseudo-terminal check for resize, keys, and worker completion during
   a stalled request. Check exact preview, queued-key rejection, stale
   results, no-op cancellation, disabled modes, and no reads/writes on
   unauthorized paths. Rerun the full suite, then stop for user acceptance.

**Checkpoint 1 passed offline:** A pseudo-terminal accepted input, resized,
cancelled a stalled synthetic worker, accepted a later reply, and restored
terminal settings on exit. The worker pipe also passed a large Unicode reply
test. The integrated dashboard is now available as `jarvis tui --flight-deck`;
the default TUI remains unchanged. The PTY exercises the actual request
lifecycle with a 4 KiB pipe and tests cancellation and deadline expiry
before the worker reads. See the [live checklist](../README.md#flight-deck).
Offline integration verification: 25 focused tests and 180 isolated
regressions passed.

**Lesson:** Check for keys already buffered by curses before waiting on the
terminal file descriptor, and explicitly wake the wait on window resize.
A bounded payload can still exceed the pipe capacity: start its deadline
before spawning and send bytes only when the pipe is writable.
