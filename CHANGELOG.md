# Changelog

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
