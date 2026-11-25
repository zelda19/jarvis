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

## v0.2 Phase 3: Login and scheduled briefings
- An independent graphical login opt-in and two optional local briefing times use short-lived user services, not shell startup or a Jarvis daemon.
- Apply Phase 2 controls, coalesce nearby login and timer attempts, and skip stale triggers. Unknown or unsupported desktop signals mean silent, not all-clear.
- Describe compatibility and policy skips without retaining or printing window titles, session details, or spoken content.
- Check logind/Niri compatibility without enabling a trigger. Exact configured game app IDs or process names may block; a nonmatch, window geometry, or `LockedHint=no` must not count as all-clear.

## Exclusions (out of scope)
- Weather, Gmail, external calendars, tasks or SQLite, general-purpose timers, LLM integration, GUI, Docker, and speech recognition are excluded from the v0.1 MVP.
