# JARVIS

![Version](https://img.shields.io/badge/version-0.3.0--unreleased-blue)
![Status](https://img.shields.io/badge/status-maintenance-yellow)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![License](https://img.shields.io/badge/license-none-lightgrey)

An offline terminal assistant for Linux. JARVIS combines on-demand system
monitoring, a curses dashboard, and optional local AI. No background monitor
or cloud account is required.

![JARVIS Flight Deck dashboard](assets/ui.png)

**Version:** v0.3.0 (unreleased) · **Status:** Maintenance mode

[Release notes and benchmarks](CHANGELOG.md#v030-unreleased)

## What it does

- **System reports:** Check CPU, RAM, battery, disk space, and local network
  status. Missing readings are shown as unavailable, not zero.
- **Flight Deck:** Browse metrics and chat in a keyboard-driven dashboard.
  Model requests run outside the renderer so the terminal stays responsive.
- **Local AI and memory:** Ask questions through a loopback model server.
  Recall Markdown notes by keyword or create new entries after reviewing
  the exact content and confirming.
- **Other tools:** Personal planning, optional speech output, USB voice
  commands in classic chat/TUI, and opt-in scheduled briefings.

## Run it

From the checkout root on Linux with Python 3.11 or later:

```fish
python -m venv .venv
and ./.venv/bin/python -m pip install .
and ./.venv/bin/jarvis --config config.example.toml status
```

| Command | Use |
|---|---|
| `./.venv/bin/jarvis tui --flight-deck` | Open Flight Deck. Press `R` for a snapshot, `2` for Chat, and `Q` to quit outside input. |
| `./.venv/bin/jarvis tui` | Open the classic control center. |
| `./.venv/bin/jarvis chat` | Type commands like `battery`, `health`, or `time`. |
| `./.venv/bin/jarvis plan --help` | List personal planning commands. |

Monitoring works without a model or microphone. To try local AI, start
`llama-server` separately with your own compatible GGUF model:

```fish
llama-server --model /path/to/model.gguf --host 127.0.0.1 --port 8080 --ctx-size 4096 --parallel 1
```

In a local copy of [the example config](config.example.toml), set
`enabled = true` under `[ask]`. Launch `jarvis --config PATH tui --flight-deck`,
open Chat, and try `/ask Explain what RAM does.` Memory and natural-language
report routing are separate opt-ins. Models and personal files are not bundled.

## Architecture

The Rich CLI and curses TUI share on-demand collectors and report builders.
Flight Deck waits for keyboard, resize, and worker events instead of polling.
The local model runs separately; Markdown requests preserve note attribution
and require confirmation before sending content or writing a new entry.

The local regression suite passed 187 tests during release stabilization.
See the [changelog](CHANGELOG.md#verification-and-known-limits) for benchmark
context and limitations, including keyword-only recall and text-only AI
replies in Flight Deck.

## License and attribution

JARVIS does not yet have a project license. Its Python dependencies,
[psutil](https://github.com/giampaolo/psutil) (BSD-3-Clause) and
[Rich](https://github.com/Textualize/rich) (MIT), carry their own licenses.
Optional runtimes and models are obtained separately under their own terms.