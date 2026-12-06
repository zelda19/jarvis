# JARVIS / Command Center

Design approval prototype · Native terminal frames · All data is invented

Read the frames in order or jump to the relevant view. This is a static
walkthrough, not a running TUI: it has no keyboard handler, imports, or access
to JARVIS, services, devices, planner data, or an Obsidian vault.

## 01 / Flight Deck — recommended

The core anchors the center. Conversation gets the largest working area; the
side rails hold short, read-only summaries. The picture is secondary to the
model label. This is the closest translation of the reference that still leaves
space to think and type.

```text
 JARVIS / COMMAND CENTER                             LOCAL ONLY · SYNTHETIC DEMO
 [0 Home]  1 Core  2 Chat  3 Memory  4 System  5 Plan  6 Voice  7 Activity

┌─ 04 / SYSTEM ───────────┐ ┌─ 01 / AI CORE ──────────────────┐ ┌─ 05 / TODAY ─────────────┐
│ Snapshot 11:18:21       │ │          .---------.           │ │ 09:30  Done · Standup     │
│ CPU           15%       │ │      .--'     +     '--.       │ │ 14:00  Open · Draft notes │
│ RAM    9.4 / 24 GB      │ │      \     [  J  ]     /       │ │ 16:30  Open · Review      │
│ Temp          54°C      │ │      '--.     +     .--'       │ │ No reminder scheduled    │
│ Battery 72.4% · On AC   │ │          '---------'           │ │ Briefing  text available │
│ /           86 GB free  │ │ Local model · Ready as of 11:18 │ │ Morning 08:30 · set only │
│ Uptime        4h 12m     │ │ 127.0.0.1:8080 · /ask enabled  │ │ Evening 18:30 · set only │
└─────────────────────────┘ └────────────────────────────────┘ └───────────────────────────┘
┌─ 03 / MEMORY ───────────┐ ┌─ 02 / CONVERSATION ─────────────┐ ┌─ 07 / SERVICES & ACTIVITY┐
│ Obsidian · Demo only    │ │ YOU  /ask Draft a review agenda │ │ Model   Ready at 11:18    │
│ No vault connected      │ │                                │ │ Piper   Configured       │
│ 3 sample notes          │ │ JARVIS  Local model · No notes  │ │ Timers  Not checked      │
│ Search inside Memory    │ │ 1. Review open decisions.      │ │                          │
│                         │ │ 2. Assign owners and dates.    │ │ 11:18  Snapshot collected│
├─ 06 / VOICE ────────────┤ │                                │ │ 11:17  Local reply shown  │
│ USB mic   Off           │ │ Text only · Nothing saved      │ │                          │
│ Piper     Replies off   │ │                                │ │ Current session only     │
│ Mute      Off           │ │ Read-only preview · 2 to type   │ │                          │
└─────────────────────────┘ └────────────────────────────────┘ └───────────────────────────┘

 ? Commands  ·  R Refresh silently  ·  V Voice input  ·  Q Quit
```

## 02 / Relay — conversation first

A full-height transcript and a single inspector. A small orbit in the
inspector gives the core a permanent place without taking transcript lines.
Best for long exchanges. Only one inspector section is visible at a time;
the dashboard costs a few more keypresses to scan.

```text
 JARVIS / RELAY                                      LOCAL ONLY · SYNTHETIC DEMO
 0 Home  1 Core  [2 Chat]  3 Memory  4 System  5 Plan  6 Voice  7 Activity
┌─ CONVERSATION ─────────────────────────────────────┬─ INSPECTOR / CORE ─────────────┐
│ 11:16  YOU  battery                                │        .--- + ---.             │
│ 11:16  JARVIS  Battery: 72.4% · On AC              │         \  [J]  /              │
│                                                    │          '-----'               │
│ 11:17  YOU  /ask Draft a review agenda              │ Local model · Ready at 11:18  │
│ 11:17  JARVIS  Local model · No notes              │ USB mic off · Piper off        │
│   1. Review open decisions.                        │                                │
│   2. Assign owners and dates.                      │ 3 Memory    3 sample notes    │
│                                                    │ 4 System    Snapshot 11:18    │
│ Text only · Nothing saved                          │ 5 Plan      2 open today      │
├─ INPUT ────────────────────────────────────────────┤ 7 Activity  Current session   │
│ > _                                                │                                │
└────────────────────────────────────────────────────┴────────────────────────────────┘
 Enter Send  ·  Esc Leave input  ·  PgUp Transcript  ·  ? Commands outside input
```

## 03 / Signal Board — status first

A single-column operations log with a fixed core glyph on top. Values and
event times read down the screen. It adapts most easily to narrow splits, but
has the least room for a preview of chat or planning.

```text
 JARVIS / SIGNAL BOARD                       LOCAL ONLY · SYNTHETIC DEMO
 [0 Home]  1 Core  2 Chat  3 Memory  4 System  5 Plan  6 Voice  7 Activity
┌─ [ ( + J + ) ] / AI CORE ───────────────────────────────────────────┐
│ Local model: Ready at 11:18               Manual service · loopback │
└─────────────────────────────────────────────────────────────────────┘
 SNAPSHOT 11:18
  CPU 15%     RAM 9.4/24 GB    TEMP 54°C    BAT 72.4% · On AC
  DISK / 86 GB free           UPTIME 4h 12m
 TODAY       2 open · 1 done     No reminder scheduled
 BRIEFING    Text available     08:30 / 18:30 configured
 MEMORY      Demo only           3 sample notes · No vault connected
 VOICE       USB mic off         Piper replies off · Mute off
 SERVICES    Model ready at 11:18 · Piper configured · Timers not checked

 SESSION     11:18  Snapshot collected
             11:17  Local reply shown

 ? Commands  ·  2 Chat  ·  R Refresh silently  ·  V Voice input  ·  Q Quit
```

## Flight Deck / Compact and detail frames

### Home at 40 columns

```text
 JARVIS / HOME               DEMO
 Local only · Synthetic data
┌─ ( + J + ) / AI CORE ──────────────┐
│ Model Ready at 11:18               │
└────────────────────────────────────┘
   1  AI core
 > 2  Conversation
   3  Memory · Demo only
   4  System · Snapshot 11:18
   5  Plan & briefing
   6  Voice · Mic off
   7  Services & activity

 ↑↓ Select  Enter Open  ? Keys
 R Refresh  V Voice    Q Quit
```

### Memory search / proposed browser, synthetic collection only

```text
 JARVIS / MEMORY             DEMO
 No vault connected · Sample notes

 Search: review_
 2 of 3 sample notes match
 > projects/review.md
   templates/review-agenda.md

 Enter Open note · Esc Leave search
```

Opening a note is read-only. Search and preview never attach notes to chat or
contact the model. The browser is not shipped functionality and does not
replace the current explicit `/note` path. A real-vault browser and any new
handoff from browser to chat are separate approval decisions.

### Voice / simulated confirmation

```text
 JARVIS / VOICE              DEMO
 Capture finished · Mic off

 Transcript: "battery"
 Matched report: Battery

 Enter Run report       Esc Cancel
```

### Chat / model unavailable

```text
 JARVIS / CHAT               DEMO
 System queries still available

 YOU   /ask Draft a review agenda
 JARVIS  Couldn't reach the local
         model. Start it separately,
         then resend /ask. Or type
         help for system queries.

 > _
 Enter Send · Esc Leave input
```

## Flight Deck / Design contract for approval

**Visual system.** Use the terminal's monospace font and line height. Give
ordinary text `#D8E2F0`, secondary text `#A8B8CF`, and headings and the core
`#6495ED` on `#0B1018` where the terminal supports these colors. Use
`#405471` for passive rules, not essential control outlines. Use a one-cell
panel gutter and padding. Keep numbers aligned and names in sentence case;
reserve uppercase for short section headers. Focus uses `>` and reverse
video. States have words, not just hues. Fall back to the terminal's
supported colors and visible reverse video; fall back again to plain
text and ASCII borders when necessary. These are design targets, not
measured results from the user's terminal theme.

**Navigation.** `0` returns Home; `1`–`7` open the same sections at all
sizes. `?` opens an allowlisted quick-command picker and key guide (no shell
execution). It includes the existing reports, Planning, and master, mute,
and gaming controls. Arrow keys select or scroll; `Enter` opens a selection.
`Tab` / `Shift+Tab` move between focusable regions with a visible marker.
On browse screens, `R` refreshes silently, `V` starts explicit voice input
when configured, and `Q` quits. In input fields those keys type literal
characters. `Esc` leaves an input or modal before it backs out of a screen;
drafts and focus survive navigation within the session. `PgUp` / `PgDn` scroll
long text and show position plus more-above/below cues. Preserve the existing
Planning subview keys and named delete confirmation. Keep context keys
visible even when showing a status message.

**Resize rules (columns × rows).** At `96×26` and up, use two 26-column
rails and a fluid center, with full-width navigation and footer. At
`72×22` and up below that threshold, show the main pane plus one 24-column
summary/inspector and move other summaries into their numbered views. From
`40×12`, use one pane with a scrollable Home index and a compact key strip;
below that, show a resize hint plus `?` and `Q` as space allows. Wrap body
text and long paths, scroll rather than silently truncate, and preserve
the focused item, transcript position, and unsent input on resize.
These are proposed thresholds, including when a larger terminal font
reduces the available rows or columns.

**States.** Start with `Not checked` for an unverified service or sensor;
never call it healthy or offline on that basis. Stamp the last successful
snapshot; if refresh fails, keep it, label it as last known, and show
`R Retry`. A pending local request reads `Waiting for local model`; use
`Ctrl+C` to cancel and retain the prompt. Empty memory search says `No
matches` and offers editing or clearing the query. An empty planner says
`Nothing planned today`; display previous unfinished commitments with
their original dates. When muted, show `Muted · Capture and speech blocked`;
typed controls remain available. When capture is unavailable, show the
reason and offer typed queries. Never run an inferred voice report without
confirmation. `Configured` is not `Running`, and a configured briefing time
does not prove a timer is active. No timed task reminders are implied.

**Workload.** No idle redraw loop, media playback, polling, external network
requests, vault indexing, or automatic starts. Use on-demand snapshots and
an in-memory, bounded current-session activity list of metadata only.
Keep the core static by default. If motion is approved, use one short
transition on an explicit action, honor a no-motion setting, and retain a
text state after the transition. Existing data collection, planner,
audio policy, and on-demand model requests stay behind their current
contracts. No changes are authorized by this prototype.
