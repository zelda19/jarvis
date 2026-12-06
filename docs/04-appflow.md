# App flow

## Entry points
- TBD

## Journeys
1. TBD (step -> step -> outcome)

## Navigation
TBD

## Error paths
- TBD (empty state, invalid input, failure, offline)

## Typed chat

1. `jarvis [--config PATH] chat` validates config and checks the master
   switch. If enabled, print and optionally speak the greeting before `jarvis>`.
   If disabled, show how to re-enable chat and exit.
2. Enter a listed query to get text and, if enabled and not muted or busy,
   one spoken summary. Help lists inputs; a blank line just reopens the
   prompt. An unsupported line points to help and does not start a report
   or speech.
3. After a reply, failed speech, or Ctrl+C during speech, the prompt returns.
   `exit`, `quit`, EOF, or Ctrl+C at the prompt leave the session.
4. If another invocation disables Jarvis, the open chat exits before dispatching
   the next input. Enabling does not reopen a session.
5. Optional voice input starts with `/voice` in chat or V in the main TUI.
   Wait for the USB prompt, speak one report request, and check the transcript
   and matched intent. Enter runs it; Escape cancels. A rejected match or
   unavailable or muted capture returns without running a report. While muted,
   typed and keyboard-selected reports remain available as text.
6. With `[ask] enabled = true`, enter `/ask <question>` for one stateless
   local model request. A text reply or error returns to the prompt. Without
   opt-in, `/ask` reports that it is disabled and makes no request. Other
   typed commands retain their deterministic dispatch.
7. In a foreground interactive terminal, enter `/note` and an exact relative
   synthetic fixture path, then answer `Question:`. Inspect the exact
   JSON-escaped message preview. Previously queued input is discarded;
   a fresh uppercase `Y` authorizes this request once. Any other key cancels.
   A successful text response carries the selected source label.
8. With memory disabled, enter `/recall <question>` to select among the three synthetic notes.
   A unique match follows the same preview and fresh confirmation flow as
   `/note`. A tie or no match returns without submission. A later `/ask`
   remains a separate stateless request.
   With memory enabled, `/note` reads an exact root-relative path and `/recall`
   reads only registered paths; there is no fixture fallback. Reading precedes
   preview and confirmation. After confirmation, Jarvis checks the rendered
   prompt token count before requesting a reply. Startup and plain `/ask` do not read memory notes.

## Terminal control center

1. `jarvis [--config PATH] tui` validates settings and opens an interactive
   terminal. Arrow keys select, Enter acts, Q exits, and R refreshes.
2. Control toggles use the existing state without editing config. Briefings
   show configured times only. Selecting one of the eight reports renders it
   and then speaks one summary if allowed. Refresh recollects without speaking.
3. Escape returns from a detail view. Q restores the terminal and exits;
   `jarvis chat` remains a separate command.

## v0.3 proposal: Planning journeys

1. **Set and log.** Use `jarvis plan` to create a goal, choose a unit and a weekly target, then
   quick-log an amount for an activity date (default today). To record
   offline work later, choose the date it happened. To fix a log, open the
   original entry and update or void it.
2. **Plan or leave the day open.** Choose Planning in `jarvis tui`, or run
   `jarvis plan today`. In the TUI, use Tab for Today (including prior
   unfinished work), Weekly, Goals, or Upcoming. A adds an item for the tab;
   L logs progress for a selected goal or target. Enter opens row actions,
   Space completes or reopens a commitment, and Escape cancels the current
   form without saving. To move a commitment, explicitly pick its new date; merely
    opening Planning or returning after a gap does not move it. Leave a rest
    day unplanned without having to enter anything.
    To permanently remove one commitment, select **Delete commitment…** and
    confirm the named item. Use **Cancel commitment** to keep its history.
3. **Review.** Pick a week and inspect its targets and actuals. Optionally save
   a private reflection. Confirm any proposed change for the following week
   separately; if that week is already past, review remains available but
   the historical target is not rewritten.
4. **Hear a summary only if wanted.** Opt in to planning content in existing
   briefings or independently enable a timed afternoon reminder. The reminder
   is only for today's open commitments. Earlier unfinished items alone do
   not trigger planner speech. A skipped slot is not replayed.

Invalid dates or amounts leave saved records unchanged. A planner storage
error is shown without reporting a successful save; optional planner
enrichment failing does not interrupt a system briefing.
