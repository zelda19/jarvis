# Plan

One phase at a time. Tick a box only after its verification passes.

## Phase 1: CLI and configuration
- [x] Lay out the Python package and wire up `status`, `health`, and `briefing` with `argparse`.
- [x] Add TOML config loading, the XDG fallback, defaults (voice off), validation, and `config.example.toml`.
- **Verify:** `python -m unittest discover -s tests -p 'test_cli_config.py'`. Use isolated config fixtures and stubbed dispatch to check help, routing, explicit path and XDG fallback, missing-file defaults, and invalid TOML or values producing a clear error and nonzero exit before collection or playback.

## Phase 2: Metrics and reports
- [x] Collect the in-scope metrics in one timestamped snapshot per command, using a short CPU sample and no external probes or background polling.
- [x] Build the status, health, and system-only briefing reports from the snapshot; distinguish unknown from verified readings without assuming numeric warning thresholds.
- **Verify:** `python -m unittest discover -s tests -p 'test_metrics_reports.py'`. Use fake collectors and a fixed clock to check one snapshot per command, metric coverage, greeting/time/warnings, and that a failed collector yields unknown while other readings survive. No live sensors or network are needed.

## Phase 3: Optional local voice
- [x] Keep text first and voice off by default; when enabled for briefing, try a local British Piper model with `pw-play`, then eSpeak NG `en-gb` if needed. Do not download tools or models.
- [x] Use safe subprocess argument lists, stdin for speech text, and timeouts. Keep text visible if synthesis or playback fails.
- **Verify:** `python -m unittest discover -s tests -p 'test_voice.py'`. Mock subprocesses to check no audio process launches when disabled, Piper-to-`pw-play` order, fallback after a missing tool/model, failure, or timeout, and text preservation when both routes fail. Do not play real audio in tests.

## Phase 4: Documentation and verification
- [ ] Write a README with Fish quick-start and usage instructions: setup and `.venv/bin/activate.fish`, commands, an example config in the XDG location or via an explicit path, and offline tests. Explain optional local voice prerequisites, opt-in, fallback, and troubleshooting.
- [ ] Run the offline suite and document a manual audible-playback check for the user.
- **Verify:** `python -m unittest discover -s tests -p 'test_*.py'`. Review the README against the CLI and config. For manual playback, the user runs an enabled briefing with local voice tools and confirms the text appears first and the briefing is audible. This check stays pending until the user supplies evidence.
