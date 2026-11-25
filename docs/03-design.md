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

## Terminal control center

Use the JARVIS ASCII banner and cyan accents on a dark terminal. Green marks
enabled controls and red marks disabled controls; every state also has a text
label. Group the menu into System reports, Controls, and Briefing settings.
A leading `>` and reverse video mark the selection. Compact terminals use
a short header and scrollable views; report text wraps and resizes on demand.
