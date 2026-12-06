# Changelog

## v0.3.0 (unreleased)

Package version: `0.3.0`. Stabilization is accepted; no tag or release has been published.

### Highlights

- `jarvis tui --flight-deck` adds an event-driven dashboard with on-demand
  metrics, compact layouts, inline conversation, and cancellable local model
  requests. The classic TUI remains the default.
- Opt-in local AI adds `/ask`, source-labeled `/note` and `/recall`, and
  create-only Markdown entries via `/remember`. Memory sends and writes
  require an exact preview and fresh keyboard confirmation.
- Opt-in natural-language routing validates a fixed set of read-only reports
  and asks for confirmation. Exact report commands still run without a model.
- The working tree also includes personal planning and opt-in foreground USB
  speech controls. See the [historical roadmap](docs/plan/roadmap.md) for their
  individual verification status.

### Verification and known limits

- **187 isolated regressions passed.** Flight Deck passed user-operated
  functional and visual acceptance. See the [stabilization record](docs/06-plan.md#release-stabilization-complete)
  for installation checks and measurement details.
- Flight Deck reached its first full frame in **96.9 ms median** across seven
  installed launches and used **25.96 MiB idle RSS**, excluding the model
  server. No CPU ticks were recorded in a five-second idle sample.
- Short, note-free requests to a running Qwen3 4B Instruct 2507 Q4_K_M server
  took **5.786 s** on the first request and **6.505 s median** across three
  repeats. This is not a cold-load or token-throughput benchmark.
- Recall uses keyword matching, not synonyms. The original 4,468-byte
  profile timed out; retrieval succeeded only after it was shortened.
  Model responses may use the wrong perspective or include extra detail.
  Local cancellation does not guarantee the server stops generating.
- Historical manual checks, including missed briefings after resume, retain
  their [recorded status](docs/plan/roadmap.md#v02-phase-7-performance-and-reliability).

## v0.2

### Added

- A `jarvis` launcher that works from Fish without activating the existing
  virtual environment or passing a config path.
- Speech controls: master enable/disable, mute, automatic-only gaming mode,
  quiet hours, cooldowns, deduplication, and a shared speech lock.
- Opt-in systemd user timers for morning and evening briefings. Automatic
  playback requires an active, local, unlocked graphical session.
- `jarvis chat`: typed queries for eight reports, a local-time greeting,
  and a configurable form of address, defaulting to “sir.”
- `jarvis tui`: direct access to the eight reports, controls, and configured
  briefing times. Reports display before optional Piper speech.

### Verification and limits

- Latest recorded offline run: **100 tests passed**, including six focused
  TUI tests. The user also confirmed the TUI worked live.
- The evening briefing passed live. The morning timer passed automated
  verification; the user waived its live check.
- Live reliability checks remain open, including performance on the target
  laptop and missed briefings after resume. Live chat checks are partial.
- Login greetings and automatic system alerts are outside release scope.
  No microphone mode or external integration is included.
