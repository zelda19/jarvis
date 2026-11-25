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

## Terminal control center

1. `jarvis [--config PATH] tui` validates settings and opens an interactive
   terminal. Arrow keys select, Enter acts, Q exits, and R refreshes.
2. Control toggles use the existing state without editing config. Briefings
   show configured times only. Selecting one of the eight reports renders it
   and then speaks one summary if allowed. Refresh recollects without speaking.
3. Escape returns from a detail view. Q restores the terminal and exits;
   `jarvis chat` remains a separate command.
