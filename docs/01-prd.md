# PRD

## Problem
Checking basic laptop health means consulting several tools. Jarvis v0.1 gives a local-first, on-demand view of system status without cloud services or background monitoring.

## Users
The primary user is the operator of an Arch Linux laptop with a Ryzen 5 3500U, Vega 8 graphics, 24 GB RAM, Fish, and PipeWire.

## MVP features
- `status`: CPU usage and temperature, RAM usage, battery percentage and charging state, free space on `/`, uptime, and local network status.
- `health`: System warnings based on the same metrics, with unavailable readings distinguished from verified results.
- `briefing`: A system-only greeting, local time, and system warnings.
- Optional local voice: `status`, `health`, and `briefing` print their full reports; with `voice.enabled` on, each also speaks a concise summary from the same snapshot.

## Acceptance criteria
- [ ] `status`, `health`, and `briefing` each take one on-demand snapshot, with no background polling or external network probes.
- [ ] Status displays every in-scope metric when available. An unavailable or failed reading is marked unknown, not treated as a verified value or as evidence that the system is healthy.
- [ ] Health presents warnings supported by verified readings and calls out missing evidence. A no-warning summary is limited to available evidence; no readings does not mean the system is healthy. Numeric warning thresholds are not settled v0.1 requirements.
- [ ] Briefing includes a greeting, local time, and system warnings.
- [ ] All three commands print and flush the full report before speaking one natural, command-specific summary through the shared local voice path. Speech does not read headings or formatting or repeat warnings or metrics. It stays silent when disabled, and voice failure does not change the successful text result.
- [ ] Text and speech distinguish unavailable readings from verified zero. Whenever battery percentage is reported, it has one decimal place.

## v0.2 Phase 1: Launcher
- On Fish, users can explicitly put `jarvis` on their path using the virtual environment where Jarvis is already installed, whether inside or outside the checkout. All three commands work outside the checkout without activation or a config argument.
- Persistent voice setup is a separate opt-in using the existing local Piper model. Existing launchers and configs are not replaced; explicit `--config` still wins and missing configuration still defaults to voice off.

## v0.2 Phase 2: Announcement and speech controls
- One on-demand automatic entry point requires explicit opt-in and reliable, fresh evidence that the local session is not gaming, fullscreen, or locked. Unknown means silent.
- Automatic speech observes configurable local quiet hours and per-kind cooldowns and suppresses duplicate event IDs with bounded state. Manual reports keep full text and their configured voice; automatic policy does not apply to them.
- All speech shares a nonblocking inter-process lock across synthesis, playback, and fallback. The user can mute/unmute future speech without editing config and cancel foreground speech with Ctrl+C.
- No new dependencies, background worker, desktop probing, scheduling, global listener, or microphone.

## v0.2 Phase 3: Scheduled briefings
- Two optional local briefing times (morning and evening) use short-lived systemd user services, not shell startup or a Jarvis daemon.
- The user withdrew the graphical login greeting after reporting that it did not work. It is outside Phase 3 acceptance, not a pass, and will not be debugged as part of this phase. The existing implementation is unchanged.
- Automatic speech (`announce` and `scheduled`) requires a fresh logind observation of the active local graphical user session with an explicit unlocked hint. Missing, stale, or invalid required evidence stays silent.
- Do not query the compositor or block on fullscreen state. `jarvis gaming on/off` adds/removes a persistent automatic-only blocker; `off` does not bypass any other gate. Manual reports and configured speech are unaffected by gaming mode.
- Preserve opt-in, quiet hours, mute, cooldowns, deduplication, the shared speech lock and eligibility rechecks. Coalesce nearby triggers and skip stale triggers.
- Describe compatibility and policy skips without retaining or printing window titles, session details, or spoken content.
- Allow a read-only logind check without opting in or enabling a trigger.

## v0.2 Phase 5: Interactive `jarvis chat`
- Provide a foreground terminal prompt for a fixed set of local system queries: `status`, `health`, `briefing`, `battery`, `temperature`, `memory`, `storage`, and `time`. Deterministic dispatch accepts only those queries, `help`, `exit`, and fixed aliases. `help` lists accepted inputs; reject unsupported input clearly without dispatch. The separately approved typed `/ask` path is described below.
- Show and flush replies as text first, with existing opt-in local speech. Leave cleanly on `exit`, EOF, or Ctrl+C at the prompt. Ctrl+C during speech cancels that reply without fallback and returns to the prompt.
- Each enabled chat prints and flushes one greeting before optional speech: “Good morning/afternoon/evening, sir. How may I assist you?” Use local time with boundaries at 12:00 and 18:00. The preferred address defaults to `sir`; use it once in a spoken report summary without altering factual report text.
- The default-enabled `enable`/`disable`/`state` master switch persists independently of configuration and other state. Disabled chat does not greet or dispatch; automatic announcements and scheduled briefings skip; manual reports remain text-only. Recheck open chat and each new speech stage. Disabling does not stop running playback, and enabling neither speaks nor replays missed announcements.
- The original Phase 5 scope excludes saved transcripts, shell evaluation, LLMs, microphone input, and new dependencies, models, or services. Separately approved typed `/ask`, `/note`, and `/recall` requests are exceptions; deterministic commands remain unchanged. See the [Phase 5 roadmap](plan/roadmap.md#v02-phase-5-interactive-jarvis-chat) and [M4 record](plan/milestones.md#memory-root-m4-approved).

## Typed `/ask` M1
- An explicit opt-in typed `/ask` request uses a manually managed local service at `127.0.0.1:8080`. Preserve the request's casing; bound request and response sizes and use a configurable timeout.
- Requests are stateless, with no memory. Existing deterministic commands remain unaffected. Typed `/recall` is separately approved below; ICM is provisional.

## Typed `/note` M2
- M2 approved an exception to the no-memory exclusion for explicit typed `/note` using synthetic project-local Markdown fixtures. Require an explicit canonical relative path, an exact safe preview, and fresh keyboard authorization before using the selected content. M4 separately approves an optional root below.
- Return a source-labeled text response. Enforce the existing combined context budget and boundary; reject ambiguous paths, traversal, and symlink escapes. No actions, persistence, or new dependencies. Stateless `/ask` and monitoring remain unchanged.

## Typed `/recall` M3
- An explicit typed question selects at most one of the three packaged synthetic fixtures without a filename. Use deterministic distinct casefolded non-stopword whole-token matches against note content; ties ask for refinement and no match makes no submission.
- Reuse the exact snapshot preview, fresh keyboard authorization, source-labeled text, statelessness, and 4096-byte UTF-8 combined message limit without truncation. No real vault, writes, index, vector database, dependencies, or agent actions.

## Memory root M4

M4 is read-only; [M5](plan/milestones.md#m5-persistent-markdown-remember-complete)
adds separately opted-in, explicitly confirmed creation of new entries only.
- Approve implementation and synthetic verification only for a disabled-by-default optional memory root. Explicit `/note` and on-demand `/recall` use a read-only root when enabled; recall uses at most 32 exact registered relative Markdown paths. Disabled mode retains synthetic fixtures. No scanning, mixing, or fallback.
- Allow up to 8192 bytes per note and per composed memory message. After keyboard confirmation, require an exact rendered prompt count that leaves 256 output tokens in the 4096-token context.
- Preserve the existing preview, fresh keyboard authorization, source label, and stateless `/ask`. Enforce the [M4 boundaries and budgets](plan/milestones.md#memory-root-m4-approved). Real-root inspection requires separate narrow authorization.

## Natural language monitoring M6

Opt-in foreground chat can classify unmatched non-slash input into one
read-only monitoring intent using the local model. Validate against the
fixed allowlist and confirm before dispatch. Exact legacy commands and
explicit slash commands keep their existing behavior.

## Terminal control center
- `jarvis tui` is a foreground keyboard interface for existing master, mute,
  and gaming controls, configured briefing times, and all eight on-demand
  system reports. Reports display before optional speech; Escape returns
  to the menu. `jarvis chat` remains separate. No polling, timer changes, or services.

## Exclusions (out of scope)
- Weather, Gmail, external calendars, tasks or SQLite, general-purpose timers, LLM integration, GUI, Docker, and speech recognition are excluded from the v0.1 MVP.
- Gmail and other external integrations remain postponed.

## v0.3 proposal: Personal planning

Phases 1 and 2 are approved. Phases 3–4 remain proposals. Existing system reports,
chat, controls, and briefing behavior remain intact.

1. **Goals and weekly targets.** Users write their own personal goals and set
   editable, measurable weekly targets (quantity and unit). Goals are paused,
   completed, or cancelled only by the user, never by reaching a target or
   being away. No monthly milestone is required. Quick-log actual work,
   including activity done offline, with its activity date. Only explicit
   progress entries count toward weekly totals. Correct or void the same entry
   instead of logging a duplicate. Past activity and targets remain available
   after shutdown or a long absence; future target edits do not rewrite them.
2. **Daily commitments and Planning TUI.** Quick-add an optional dated
   commitment for today or a future day, with or without a goal link. On open,
   show weekly totals, today's commitments, and previous unfinished commitments
   with their original scheduled dates unless explicitly rescheduled. Users can
    complete, edit, reopen, cancel, or explicitly reschedule commitments.
    A separate, confirmed Planning TUI action can permanently delete a commitment
    and its rescheduling history without affecting goals or weekly progress.
   Completing or reopening one never changes progress totals. Unfinished items
   do not carry forward automatically. Rest, unplanned days, and shutdown gaps
   incur no penalty or required catch-up.
3. **Weekly review.** Show the selected week's actual totals against its
   targets. Offer a private, optional reflection and a separate explicit
   adjustment to the following week's targets, without rewriting the week
   under review.
4. **Optional briefing integration.** Opt in to short planning summaries in
   existing briefings and, separately, to a timed afternoon reminder. Planner
   speech is off by default and stays silent on rest or empty days; regular
   system briefings keep their existing behavior.

Planning stays local and offline: no LLM, external APIs, new dependencies,
polling, scores, or streaks. See the [proposed phases](plan/roadmap.md#v03--proposed-personal-planning).

## USB speech input: standalone diagnostics

The user approved a foreground USB-only capture diagnostic, not recognition.
Show availability, duration, signal level, and cleanup. Missing or changed
USB source, invalid routing, timeout, and cancellation must abort without
saving audio or choosing a fallback. Stage 2 adds a standalone offline Vosk
diagnostic for the eight existing report intents. Show the transcript, matched
intent, and resource measurements without executing requests. Stage 3 adds
opt-in, explicit voice input in chat and the main TUI; show the transcript
and allowlisted report, then require keyboard confirmation. Mute blocks new
microphone captures and speech but leaves typed commands and text reports
available. Master disable still blocks voice input. No planner voice actions.
