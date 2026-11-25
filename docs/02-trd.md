# TRD

## Stack
- Language/framework: Python 3.11+ with psutil for system metrics and Rich for terminal output. Use stdlib `argparse`, `tomllib`, `logging`, and `unittest` for CLI parsing, configuration, diagnostics, and tests.
- Hosting/runtime: Local Arch Linux CLI, invoked from Fish. Optional speech uses a local British English Piper model with PipeWire playback (`pw-play`), falling back to eSpeak NG (`en-gb`).

## Architecture
Proposed layout:

```text
src/jarvis/
  cli.py
  app.py
  config.py
  collectors.py
  reports.py
  voice.py
tests/
README.md
config.example.toml
pyproject.toml
```

- `cli.py` parses the command and optional configuration path. `config.py` reads the explicit path if supplied; otherwise it uses `$XDG_CONFIG_HOME/jarvis/config.toml`, falling back to `~/.config/jarvis/config.toml` when `XDG_CONFIG_HOME` is unset or empty. A missing file uses defaults; malformed TOML or invalid values produce a clear path-specific error and a nonzero exit before collection or playback.
- `app.py` requests one timestamped snapshot per command. `collectors.py` uses one short CPU usage sample and local readings for CPU temperature, RAM, battery, free space on `/`, uptime, and local network interfaces. A failed or missing reading becomes unknown without discarding other metrics. Interface state is not evidence of internet connectivity; there are no external probes.
- `reports.py` builds reports from the snapshot (including its timestamp) without reading the clock, collecting again, or performing I/O. Unknown data stays distinct from verified data; warning logic does not treat missing data as healthy. No numeric warning thresholds are specified here.
- The CLI displays text before the optional briefing playback. With speech enabled, `voice.py` tries Piper with a configured local British English model and plays the generated audio with `pw-play`. If synthesis or playback is unavailable or fails, try eSpeak NG with `en-gb`. Use argument lists without a shell, pass speech text via stdin, and enforce subprocess timeouts. Report failures without losing the text result. With speech disabled (the default), do not launch any audio subprocess.

Usage: `jarvis [--config PATH] {status,health,briefing}`. Rich prints labeled text sections; warnings and unavailable readings do not rely on color. A printed report exits with code 0 even if readings are missing or speech fails. Config errors name the file and exit with code 2 before dispatch, and missing `psutil` or `rich` exits with code 1. The optional `[voice]` table accepts a boolean `enabled` (default `false`) and a `piper_model` path; relative model paths are based on the config file's directory.

Speech runs only for an enabled `briefing`, after the terminal output is flushed. Piper needs a local ONNX voice model and its matching `.onnx.json` file. Its WAV is stored in a private temporary directory and cleaned up after playback or failure. Each tool has a 60-second timeout. When neither route can play the briefing, the CLI reports the problem on stderr and keeps the text result.

The CPU sample blocks for 0.1 seconds. Temperature uses recognized CPU sensors only; battery charging state comes from Linux power-supply status, not from whether the laptop is plugged in. Uptime comes from `/proc/uptime`. Health flags a sensor-reported high CPU temperature, zero free bytes on `/`, or no active non-loopback interface with an IP address. Without verified evidence for a warning, it says no warnings were detected in the available readings and lists any missing ones separately.

## Constraints
- Target: Arch Linux, Ryzen 5 3500U, Vega 8, 24 GB RAM, Fish, and PipeWire.
- Runtime is offline and on demand: no external probes, polling, cloud services, or automatic downloads of speech models or tools.
- Tests use fixtures and mocks instead of host sensor values, live network, or real playback.

## Decisions and reasons
| Decision | Why | Alternatives rejected |
|---|---|---|
| One timestamped snapshot and pure report generation | Keeps each result tied to one collection and lets tests fix inputs and time. | Per-report collection and polling |
| psutil for metrics; Rich for text | Avoids parsing multiple shell command formats and keeps terminal presentation separate from collection. | Shell pipelines as the primary collector |
| XDG TOML with defaults | Uses a local config convention and keeps setup optional, while making invalid config explicit. | Required config file or remote settings |
| Text first; optional local speech with fallback | Preserves a useful result without audio tools or cloud access. | Mandatory playback and hosted speech |
