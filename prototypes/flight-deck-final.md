# Flight Deck — final visual prototype

Approval only. Static, synthetic terminal frames. No production changes.
This refines [the original Flight Deck reference](jarvis-command-center.md#01--flight-deck--recommended):
keep the orbit and central J, add a second ring and four registration marks,
and leave conversation the largest working area. The original is historical;
the rules below govern this proposal.

## Home · 96 columns or wider

```text
JARVIS / FLIGHT DECK                                                                   DEMO
[0 Home]  1 Core  2 Chat  3 Memory  4 System  5 Planning  6 Voice  7 Activity

4 System ---------------  1 AI Core ---------------------------------  7 Activity ------------
Snapshot 11:18:21                          +                            Current session
                                     .----[ ]----.
CPU  [#....]        15%           --<   (( J ))   >--                  Snapshot collected
RAM  [##...]        39%              '----[ ]----.'                     Model reply received
Batt [####.]      72.4%                    +
Charge         Charging                    Local model
CPU temp           54 C              Availability not checked
Free on /     86.00 GiB
Uptime          4:12:07   2 Conversation / preview ------------------
Local net       Up / IP   Battery: 72.4%; charging state: Charging

                          1. Review open decisions.
                          2. Assign owners and dates.

                          2 Chat for full view




Tab / Shift+Tab Switch view   PgUp/PgDn Scroll
R Refresh   Enter Compose   Esc Back   Q Quit
```

## Chat · 72 columns or wider

```text
JARVIS / FLIGHT DECK                                               DEMO
 0 Home  1 Core [2 Chat] 3 Mem  4 Sys  5 Plan  6 Voice  7 Log

2 Conversation -----------------------------  4 System ---------------
Battery: 72.4%; charging state: Charging      Snapshot 11:18:21

1. Review open decisions.                     CPU  [#....]        15%
2. Assign owners and dates.                   RAM  [##...]        39%
                                              Batt [####.]      72.4%
                                              Charge         Charging
                                              CPU temp           54 C
                                              Free on /     86.00 GiB
                                              Uptime          4:12:07
                                              Local net       Up / IP





Compose / Chat
> /ask Summarize the agenda_
Enter Submit   Esc Leave input   PgUp/PgDn History
```

`History` means transcript scrollback, not command history.

## Home · 40 × 12

```text
JARVIS / FLIGHT DECK              DEMO
[0 Home] 1 Core 2 Chat 3 Mem
 4 Sys   5 Plan 6 Voice 7 Log

1 AI Core ----------------------------
+ (( J )) +  Local model
Availability not checked

4 System / Snapshot 11:18:21
Tab / Shift+Tab Switch view
R Refresh   PgUp/PgDn Scroll
Enter Compose   Esc Back   Q Quit
```

## Layout and state rules

- Reserve the last terminal column. At 96×26 and up, Home uses 24-cell
  left and right rails, two-cell gutters, and a fluid center. At 72×22 and up,
  use a 24-cell System rail and a fluid main pane. At medium width, Home
  uses the inline Core instead of the five-row art. Chat has no Activity rail
  or Core art, regardless of width. System detail has no duplicate rail.
- From 40×12 use a single pane. Home keeps Core, snapshot status and numbered
  destinations; scroll the transcript in Chat and the readings in System.
  Below threshold show a resize hint. Wrap navigation between complete labels.
  Reserve footer space first: two rows when browsing, three when a status or
  draft needs its own row. Show the scroll position or a more-above/below cue
  whenever content is offscreen.
- Use five segments for each percentage: `#` filled, `.` empty, rounded to
  the nearest fifth with ties up. A bar is approximate; the adjacent value is
  authoritative. Preserve one decimal for battery and use familiar report
  units (`%`, `GiB`, `C` in ASCII). Align values to one right edge; do not let
  long status labels push them. Missing readings show `Unavailable` with no
  bar; verified zero shows `[.....]` alongside `0%` (or `0.0%` for battery).
  Keep charge state separate from percentage. `Up / IP` means an active
  local interface with an IP address, not internet access.
- Before collection: `Not checked` and `R Refresh`, no invented values.
  After a failed refresh with existing readings: `Last known 11:18:21` above
  the retained values and `Refresh failed; R retry` in the status row.
  Without a prior snapshot: `Refresh failed` and no bars. Use the existing
  snapshot timestamp, not a ticking age or a second collection.
- The Core mark is decorative and never changes shape. Use explicit request
  notices such as `Waiting for local model` and `Esc Cancel locally`; never
  imply confirmed model availability from configuration or from a system
  snapshot. On a model error, keep the existing error detail reachable and
  point back to typed system queries. Give confirmation prompts and their
  existing keys priority over generic hints.
- Use terminal-default background and body text, bold cyan for headings and Core,
  and amber for actionable failures only where supported. Use brackets and
  reverse video for active navigation; preserve the existing `>` list marker.
  Keep the same information in monochrome. Bars show quantity, never health.
- Use the existing curses renderer and blocking event wait. Redraw on input,
  resize, or existing completion events; no ticking clock, animation, or
  periodic queries. Preserve key dispatch, draft, scroll and confirmation
  behavior. No new dependencies or backend, memory, or speech changes.

## Approval and verification

The design tradeoff is deliberate: Home spends five wide-screen rows on a
distinctive Core, while Chat spends them on reading and composing. The
five-cell meters trade precision for width; the values supply the precision.

This is a static comp, not a verified curses render. Before integration,
inspect 96×26, 72×22 and 40×12 in color and monochrome. Check that a compact
draft and contextual keys remain visible after resizing; test a failed refresh
with and without prior readings, pending and failed model requests,
and verified zero versus unavailable.
