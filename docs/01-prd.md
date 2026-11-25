# PRD

## Problem
Checking basic laptop health means consulting several tools. Jarvis v0.1 gives a local-first, on-demand view of system status without cloud services or background monitoring.

## Users
The primary user is the operator of an Arch Linux laptop with a Ryzen 5 3500U, Vega 8 graphics, 24 GB RAM, Fish, and PipeWire.

## MVP features
- `status`: CPU usage and temperature, RAM usage, battery percentage and charging state, free space on `/`, uptime, and local network status.
- `health`: System warnings based on the same metrics, with unavailable readings distinguished from verified results.
- `briefing`: A system-only greeting, local time, and system warnings. Text is the default; local speech is optional.

## Acceptance criteria
- [ ] `status`, `health`, and `briefing` each take one on-demand snapshot, with no background polling or external network probes.
- [ ] Status displays every in-scope metric when available. An unavailable or failed reading is marked unknown, not treated as a verified value or as evidence that the system is healthy.
- [ ] Health presents warnings supported by verified readings and calls out missing evidence. Numeric warning thresholds are not settled v0.1 requirements.
- [ ] Briefing includes a greeting, local time, and system warnings. It remains usable as text when speech is disabled or unavailable.

## Exclusions (out of scope)
- Weather, Gmail, calendar, tasks or SQLite, timers, LLM integration, GUI, Docker, and speech recognition.
