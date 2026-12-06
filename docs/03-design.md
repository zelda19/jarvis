# Design

(Write "Not applicable" for non-UI projects.)

## Screens
- TBD

## Components
- TBD

## Visual rules
- Colors / typography / spacing: TBD

## Accessibility
- TBD (contrast, keyboard use, labels)

## Typed chat

The foreground `jarvis>` prompt is keyboard-driven. It opens with one
local-time greeting in plain text, followed by optional speech. A startup hint points to
`help` and `exit`. Full reports keep their usual sections; a focused reply uses
one labeled text line, with unavailable values labeled explicitly. Help and
rejection messages are plain text. Every reply is usable without audio or color.
If Jarvis is disabled, show how to re-enable it instead of a greeting or prompt.
When voice input is configured, `/voice` in chat and V in the main TUI
open a foreground capture with transcript and intent preview. Enter confirms
and Escape cancels. The planning view and typed/menu controls are unchanged.
When muted, either shortcut displays `Voice input disabled: JARVIS is muted.`
instead of recording.
When opted in, help lists `/ask <question>`. Its reply is text-only; disabled
requests and failures show a message without leaving chat.
For `/note`, display the source and exact message as a JSON-escaped string
before requesting a fresh uppercase `Y`. Other keys cancel. The reply is text-only
and labeled with the application-supplied source path.
`/recall` uses the same preview, confirmation, and source label. A tie asks
for refinement; no match reports that no note matched.
With memory enabled, the same preview identifies the selected memory path.
Confirmation authorizes sending the already-read snapshot, not reading it.

## Terminal control center

Use the JARVIS ASCII banner and cyan accents on a dark terminal. Green marks
enabled controls and red marks disabled controls; every state also has a text
label. Group the menu into System reports, Controls, and Briefing settings.
A leading `>` and reverse video mark the selection. Compact terminals use
a short header and scrollable views; report text wraps and resizes on demand.

## Flight Deck

The [approved final prototype](../prototypes/flight-deck-final.md) sets the
visual rules. Wide Home pairs the static ASCII Core and conversation preview
with System and Activity rails. Chat omits the Core and Activity to leave
space for scrollback and composing. Medium layouts use one System rail;
compact layouts use one pane. Bracketed, reverse-video navigation and ASCII
meters remain readable without color. The numeric value is authoritative.

Refresh is explicit. An unavailable metric has no meter; a measured zero
does. A failed refresh keeps the prior readings labeled **Last known** and
offers `R` to retry. Without a prior snapshot, it shows a failure without
inventing readings.

**Lesson:** Reserve footer rows before drawing the content so compact
drafts and confirmation keys remain visible on resize.

## v0.3: Planning TUI

- Planning opens on **Today** and keeps earlier unfinished items accessible
  with their original dates. **Weekly** shows actuals, targets, progress bars
  and dated logs, **Goals** shows personal goals, and **Upcoming** lists
  future commitments. Tab switches views; arrows select rows.
- Enter opens a contextual menu; Space completes or reopens commitments.
  The commitment delete prompt names the selected row and defaults to keeping it.
  Labeled forms and goal pickers hide database IDs. Goals and weekly targets
  can be created and edited without leaving Planning. Logging remains a
  separate action from completing a commitment.
- Keep the JARVIS banner where it fits, cyan selection accents, readable
  dates and status labels, and a footer relevant to the selected row.
- Weekly review shows the selected week's dated totals and targets, with an
  optional private reflection and a separately labeled following-week target
  edit. Empty states are neutral: “Nothing planned today” is not a warning.
- Reuse keyboard navigation, visible selection, and compact scrolling from
  the control center. Use text labels, not color or speech alone. Opening
  Planning is silent; optional briefing output uses short counts, never
  commitment titles or reflection text.
