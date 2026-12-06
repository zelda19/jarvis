# Jarvis

Jarvis is an on-demand system reporter for Arch Linux. It takes one local
snapshot per system query, with no background monitoring or internet probes.
Use a standalone report, type queries in `jarvis chat`, or open the keyboard
control center with `jarvis tui`. All three can optionally speak a short
summary offline. Morning and evening briefings are opt-in.

**v0.3.0 (unpublished) · Maintenance mode:** Improvements are driven by daily use.
[Draft release notes](CHANGELOG.md#v030-unreleased) ·
[Accepted verification and measurements](docs/06-plan.md#release-stabilization-complete)

## Install from the checkout in Fish

Use Python 3.11 or newer on Linux. For a fresh checkout, create a project-local
virtual environment and install Jarvis and its two runtime dependencies:

```fish
python -m venv .venv
and ./.venv/bin/python -m pip install .
and ./.venv/bin/jarvis --config config.example.toml status
```

You can run `./.venv/bin/jarvis` directly or set up the optional launcher
below. Monitoring does not require a model, microphone, or voice runtime.

### Optional launcher

From the project root, use the Python in the venv where Jarvis is already
installed. For the verified `~/.venv` installation:

```fish
# Run from the checkout root.
~/.venv/bin/python -I -B setup-local.py launcher
```

For an existing project-local installation, use `./.venv/bin/python` instead.
The helper checks for an executable file at `bin/jarvis` under the executing
Python's prefix and links `~/.local/bin/jarvis` to it. It does not search `PATH`.
No activation, reinstall, downloads, or config or shell changes are needed
for launcher setup. Leave your working voice config unchanged.

If `~/.local/bin` isn't already on your Fish `PATH`, opt in to the persistent
Fish path change yourself:

```fish
fish_add_path "$HOME/.local/bin"
```

Running launcher setup again is safe: the same link is reported as already
linked; any other existing entry, including a dangling symlink, is left alone
and setup exits with an error. Inspect with `ls -ld -- "$HOME/.local/bin/jarvis"`
and, for a symlink, `readlink -- "$HOME/.local/bin/jarvis"`. Keep the existing
entry if you still need it. If you choose to move it aside, use an unused backup
name and a no-clobber move (`mv -nT -- SOURCE BACKUP` on Arch); confirm the
original path is clear before rerunning setup. If you move the venv or checkout,
verify the installed entry point still works and inspect the old link first.

## Commands

| Command | What it shows |
|---|---|
| `jarvis status` | CPU usage and temperature, RAM usage, battery percentage and charging state, free space on `/`, uptime, and local network interface status (not internet connectivity). |
| `jarvis health` | Warnings supported by available readings, with unavailable readings listed separately. |
| `jarvis briefing` | A system-only greeting, local time, warnings, and system readings. |
| `jarvis chat` | A foreground keyboard prompt for the three reports, focused readings, and local time. |
| `jarvis tui` | Foreground controls, configured briefing times, and all eight system reports with optional speech. |
| `jarvis tui --flight-deck` | Fullscreen dashboard with on-demand monitoring, inline model requests, and opt-in memory. |
| `jarvis mic-check` | User-run USB earphone capture diagnostic; no recognition or playback. |
| `jarvis plan` | Personal goals, weekly targets, and dated progress; use `jarvis plan --help` for actions. |
| `jarvis disable` / `jarvis enable` / `jarvis state` | Quietly block or restore chat and new speech; `state` prints `enabled` or `disabled`. |
| `jarvis mute` / `jarvis unmute` | Block or restore microphone capture and configured speech without editing TOML. |
| `jarvis announce KIND EVENT_ID TEXT` | Try one opt-in automatic announcement. Does not collect metrics or start a scheduler. |
| `jarvis gaming {on,off}` | Add or remove a persistent blocker for automatic speech only. |
| `jarvis scheduled {morning,evening} --check` | Check a scheduled briefing without speaking, collecting metrics, or writing state. |
| `jarvis scheduled --desktop-check` | Check logind session eligibility without a trigger, opt-in, speech, or state access. |

## USB microphone diagnostic

From the project root in Fish, connect the USB earphones and run:

```fish
env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/src" python -m jarvis.cli mic-check
```

Speak when prompted. Success reports availability, three seconds of audio,
RMS signal level as a percentage of full scale, and recorder cleanup. RMS is
a signal check, not recognition. Ctrl+C cancels. Try a separate run with the
USB earphones absent and another where you unplug them during capture; neither
should report a recording. The diagnostic never saves audio, uses the system
default microphone, or plays sound. The user-reported Stage 1 live pass and
its limits are in the [speech assessment](docs/offline-speech-assessment.md#stage-1-live-capture-acceptance).

For the Stage 2 voice diagnostic, run from the project root in Fish:

```fish
env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/src" .vosk-smoke.T6TEFO8x/runtime-venv/bin/python -m jarvis.cli voice-check --model .vosk-models/vosk-model-small-en-us-0.15
```

Try `status`, `health`, `briefing`, `battery`, `temperature`, `memory`,
`storage`, and `time` in separate runs. Also try silence, an unrelated
sentence, and a compound request. The diagnostic prints the transcript, the
intent or rejection, processing time including model load, and process peak
RSS. It never runs the recognized request, speaks, or saves audio.
Add `--grammar` to compare against a restricted decoder using the same
report aliases plus `[unk]`. A returned `[unk]` or conflicting intent
rejects the sample. The grammar can still misrecognize unrelated speech.

### Voice input in chat and TUI

Opt in by adding the following to a Jarvis TOML config, using stable paths
to the verified Vosk venv interpreter and extracted model (or symlinks to
them). Keep your existing `[voice]` settings for Piper replies.

```toml
[voice_input]
python = "/absolute/path/to/vosk-venv/bin/python"
model = "/absolute/path/to/vosk-model-small-en-us-0.15"
```

Path values may also be relative to the config file. Do not activate the
Vosk venv to launch chat or TUI; Jarvis starts only the decoder with that
interpreter. Launch `jarvis --config PATH chat`, type `/voice`, and say
`battery` after the prompt. Verify the transcript and matched intent appear
before any report. Press Escape to cancel, then repeat and press Enter to
run it. Launch `jarvis --config PATH tui` and repeat using **V** in the
main menu. With mute on, `/voice` and **V** must show
`Voice input disabled: JARVIS is muted.` without recording. Typed commands
and keyboard-selected reports still work as text only. Unmute to restore
configured voice input and replies. Master disable still prevents recording.
No planner actions are available by voice.

**Known compatibility issue:** The user observed capture timeouts only
while OBS was using the microphone. The cause is unconfirmed. Keep OBS
microphone capture inactive when using voice input. Stage 3 passed its live
acceptance checks with concurrent OBS capture outside the verified scope;
investigation is deferred.

## Personal planning (v0.3)

```fish
jarvis plan goal-add "Find employment" applications
jarvis plan target-set 1 10
jarvis plan log 1 3
jarvis plan show
```

Use the goal or item ID printed on creation, rather than `1` if it differs.
Set a standalone weekly target with `target-add "Rebuild programs" programs 2`;
`target-set ID AMOUNT --week YYYY-MM-DD` adjusts an item for a current or
future week. Weeks start Monday. Record past work with `log ID AMOUNT --date
YYYY-MM-DD`. To fix a log, use `correct ENTRY_ID AMOUNT` (optionally with
`--date`) or `void ENTRY_ID`; neither creates another entry. `show --week
YYYY-MM-DD` shows that week's target, actual, and entry IDs. Use
`goal-edit ID TITLE` to rename a goal or `goal-state ID active|paused|completed|cancelled`
to change its state explicitly.

Enter positive whole numbers and choose a unit such as applications or
minutes. The planner is text-only, works with speech disabled, and saves
locally in `jarvis/planner/planner.sqlite3` under your XDG state directory.

Open `jarvis tui` → **Planning**. **Tab** switches between Today, Weekly,
Goals, and Upcoming. Today includes previous unfinished commitments; Weekly
shows progress bars and dated logs. Use **Up/Down** to select and **Enter**
for actions such as editing a goal, setting a target, or correcting a log.
**Space** completes or reopens a selected commitment. **A** adds a commitment,
standalone target, or goal in the current tab; **L** logs progress for the
selected goal or target. Forms use labels and a goal picker, not database IDs.
A blank scheduled date means today. **Esc** cancels or goes back.
In Today or Upcoming, choose **Enter → Delete commitment…** and confirm the
named item to permanently remove it and its rescheduling history. Use
**Cancel commitment** to keep its history. Neither changes weekly progress.

The same actions are available in `jarvis plan --help`, including
`jarvis plan today` and `jarvis plan commit-add "Revise CV"`. Commitments
don't earn progress automatically and don't carry forward when you return.
Weekly review and spoken reminders are not part of Phase 2.

## Terminal control center

Run `jarvis tui` in an interactive terminal. Use **Up/Down** and **Enter**
to select a system report, toggle master, mute, or gaming mode, or open
briefing settings. Reports display before speaking through the usual local
voice path; voice off, mute, and master disable still silence playback.
Use **Up/Down** to scroll a report and **Esc** to return to the menu.
**R** reloads config and state and refreshes the open report silently.
**Q** exits and restores the terminal. `jarvis chat` remains a separate command.

Briefing times are **configured**, not a check of whether a systemd timer
is active. Smaller terminals use a compact header and wrap report text.
Control toggles share existing CLI state. Nothing is polled, and no timer
or config is changed by the interface.

## Typed chat

Run `jarvis chat` with your usual configuration, or
`jarvis --config config.example.toml chat` from the checkout for silent replies.
Chat starts with one local-time greeting, such as
“Good morning, sir. How may I assist you?” It switches to “Good afternoon” at
noon and “Good evening” at 18:00. The greeting is printed even with voice off.
At `jarvis>`, type `help` (or `?`) to list every accepted input. For example:

| Query | Example exact phrase |
|---|---|
| `status` | `show system status` |
| `health` | `how healthy is my system` |
| `briefing` | `give me a briefing` |
| `battery` | `what's my battery percentage` |
| `temperature` / `temp` | `what's the cpu temperature` |
| `memory` / `ram` | `how much memory am i using` |
| `storage` / `disk` | `how much storage is free` |
| `time` | `what time is it` |

For these deterministic queries, enter one whole line at a time. Case and surrounding whitespace do not
matter; internal spacing and punctuation must match the listed input. Blank
lines are ignored. Unsupported or compound lines get a hint, not a report
or speech. Jarvis does not save a transcript. Unavailable readings stay
unavailable; `time` reads the local clock without collecting metrics.

### Optional typed `/ask`

In chat, `/ask <question>` sends one typed question to a manually managed
local model service at `127.0.0.1:8080`. It is off by default. Opt in with
`[ask] enabled = true`; optional `timeout_seconds` defaults to `30.0` and
must be a number greater than zero and at most 300. It bounds the HTTP exchange
as well as socket I/O. The deadline assumes foreground Linux execution with
`SIGALRM` unblocked; an already active process alarm makes the request fail
without starting it. Jarvis does not start the service or download a model.

The question retains its casing after surrounding whitespace is trimmed.
Each request contains only that question, not chat history. Questions are
limited to 4096 UTF-8 bytes, generation to 256 tokens, and response bodies to
64 KiB. Replies are text-only. Jarvis saves no transcript; the service's
logging is the user's responsibility. Normal deterministic queries remain
separate. Errors return to the chat prompt.
Jarvis requests `enable_thinking = false` in the server's chat template
options; whether the server applies it must be checked separately. If the
server returns reasoning without a final answer, Jarvis reports a diagnostic
instead of displaying that reasoning.

### Local model setup

Install `llama-server` separately and supply a compatible local GGUF. In Fish:

```fish
read -P 'Local GGUF path: ' model
llama-server --model "$model" --host 127.0.0.1 --port 8080 --ctx-size 4096 --parallel 1
```

Qwen3 4B Instruct passed M4 core acceptance. Keep the server on loopback.
In a separate terminal, use a scratch TOML with `[ask]` and `enabled = true`
to try chat or Flight Deck. Add `routing_enabled = true` under `[ask]` only
if you want unmatched typed questions sent to the model. Memory and writing
are separate opt-ins; use synthetic notes for acceptance.

### Manual `/ask` checks

The user confirmed the M1 functional pass; see the [plan record](docs/plan/milestones.md#correction-2-final-answers).
The template comparison and matched performance measurements remain separate.

Use a launcher running this checkout and a manually managed compatible service.
Do not change your existing config or service to run these checks. In Fish
from the checkout, create a new scratch directory and two no-clobber configs:

```fish
set -l ask_scratch (mktemp -d "$PWD/tests/manual-ask.XXXXXX")
if test -n "$ask_scratch"
    printf '[ask]\nenabled = false\n' >? "$ask_scratch/off.toml"
    and printf '[ask]\nenabled = true\ntimeout_seconds = 30.0\n' >? "$ask_scratch/on.toml"
end
```

If creation fails, stop; do not overwrite a file. Keep the scratch directory
for inspection. Use the same Fish session for these steps:

1. Run `jarvis --config "$ask_scratch/off.toml" chat`. Enter `/ask Hello`
   and expect a disabled message, then enter `time` and expect the usual
   deterministic reply. Exit chat.
2. If the service is available, run `jarvis --config "$ask_scratch/on.toml" chat`.
   Enter `/ask Repeat MiXeD Case exactly` and check for a text reply. Send a
   second, unrelated `/ask` question, then `time`; the latter should still
   use the deterministic path. Model output alone cannot prove casing or absence
   of history in the request; those are covered by offline fixtures.
3. When the service is already unavailable, repeat with the enabled config:
   `/ask Hello` should report a connection failure and return to the prompt;
   `time` should still work. Do not stop a running service for this check.

For the template check, first confirm that the manually managed server is build
`b12359-b1b770d90d`. With that server already running, use this Fish-compatible
check. It sends a synthetic prompt twice to `/apply-template` and prints only
whether the returned templates differ, not their contents:

```fish
python3 -c '
import json, urllib.request
try:
    rendered = []
    for enabled in (True, False):
        body = json.dumps({"messages": [{"role": "user", "content": "Synthetic test"}],
                           "chat_template_kwargs": {"enable_thinking": enabled}}).encode()
        request = urllib.request.Request("http://127.0.0.1:8080/apply-template",
                                         data=body, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=10) as response:
            rendered.append(json.load(response)["prompt"])
    if not all(isinstance(item, str) and item for item in rendered):
        print("Inconclusive: missing rendered template")
    elif rendered[0] == rendered[1]:
        print("Inconclusive: templates identical")
    else:
        print("Templates differ")
except Exception:
    print("Inconclusive: endpoint unsupported or request failed")
'
```

Different templates show a change, not that inference will produce a final
answer. Identical templates or an unsupported endpoint are inconclusive. In
the enabled scratch chat, repeat the three earlier identifier, arithmetic, and
`READY` prompts **without** `/no_think` and report the results. The exact
earlier prompt wording is not recorded here; use the same wording from your
session. Do not change the running service for this check.

These instructions do not establish independent template-render proof or
performance results. Avoid sensitive prompts: upstream logging depends on
the service's configuration.

### Synthetic `/note` checks

With memory disabled (the default), `/note` uses packaged synthetic fixtures
under `src/jarvis/note_fixtures/`. It requires `[ask] enabled = true`, a foreground interactive
terminal, and the manually managed local service. Use the no-clobber scratch
config from the `/ask` checks; do not edit your existing config or fixtures.

1. In `jarvis --config "$ask_scratch/on.toml" chat`, enter
   `/note conversation/Example.md`. At `Question:`, ask about the flag.
   Inspect the exact JSON-escaped message preview, including its source and
   question. Press a key other than uppercase `Y` to cancel; no request should
   be sent.
2. Repeat and press a fresh uppercase `Y` only after the preview appears.
   Queued input is discarded. Expect a text reply labeled
   `Source: conversation/Example.md`. Repeat with `journal/Example.md`;
   its preview identifies a different fixture. `Context.md` is also available.
3. Try `/note Example.md` and `/note ../Context.md`; both should be rejected
   without submission. The same filename in different directories is not
   selected by basename. Use only the explicit fixture paths above.
4. In the same session, try a normal `/ask` and a deterministic query such
   as `time`. Check that normal server monitoring remains available using
   your existing method. Report observations without sending sensitive data.

The complete source, question, and note message is limited to 8192 UTF-8
bytes. Each request requires a new confirmation. The user's live acceptance
is recorded in the [M2 plan](docs/plan/milestones.md#m2-live-acceptance).

### Synthetic `/recall` checks

With the same scratch config and foreground chat, `/recall <question>` selects
from the three synthetic fixtures when memory is disabled. It counts distinct casefolded
non-stopword whole-token matches; repeated words do not add weight. A tie
asks for refinement and no match makes no request. The selected note uses
the same exact preview, fresh uppercase `Y`, 8192-byte complete-message limit,
and source-labeled text reply as `/note`.

1. Enter `/recall What did Rin suggest?`; check for
   `Source: conversation/Example.md` and inspect the JSON-escaped preview.
   Cancel with a key other than `Y`; no reply should be sent.
2. Repeat and press a fresh uppercase `Y` after the preview. Check the
   source-labeled reply. Enter `/recall What happened at rehearsal?` and
   check for `Source: journal/Example.md` before confirming.
3. Try `/recall Rin Rin RIN rehearsal` and `/recall flag`; each should ask
   for refinement without a preview or submission. Try `/recall Koala`;
   it should report no matching synthetic note without submission.
4. Send a plain `/ask` question. It remains a separate stateless request,
   without the selected note or previous conversation.

The user confirmed these live checks passed; no additional transcripts or
timings were supplied. Offline fixtures use fake transport.

### Optional memory root (M4)

Memory is disabled by default. When enabled, `/note` reads an exact relative
Markdown path under the configured root, and `/recall` reads only its registered
paths. `/note` is not restricted to the recall list. There is no directory scan,
fixture mixing, or fallback on failure. Startup and plain `/ask` do not read
memory notes. Both note commands still require `[ask] enabled = true` and a
foreground interactive terminal.

The following is a config example, not authorization to access the path:

```toml
[ask]
enabled = true
timeout_seconds = 90  # Live retest only. The default is 30 seconds.

[memory]
enabled = true
root = "~/example-synthetic-notes"
recall_paths = []
```

Replace the empty list with 1–32 explicitly authorized, unique, exact relative
`.md` paths for `/recall`; these names are not verified here. An empty list
allows `/note` but `/recall` reports that paths are required. Paths can contain
spaces and Unicode, but must be canonical: no absolute paths, `.` or `..`
components, backslashes, or leading/trailing whitespace in components.
Symlinks, nonregular files, and multiply linked files are rejected. Each note
and the complete message are limited to 8192 UTF-8 bytes; at most 128 KiB of
candidate contents is read per recall. An unsafe or oversized candidate fails
the request rather than allowing a partial ranking.

After a fresh uppercase `Y`, Jarvis asks the local server to render and tokenize
the confirmed message with thinking disabled. Generation requires a verified count
of at most 3840 prompt tokens, leaving 256 output tokens in the 4096-token context.
Plain `/ask` keeps its separate 4096-byte input limit.

The application reads a note before showing the exact JSON-escaped message.
Fresh uppercase `Y` authorizes **sending that snapshot**, not reading it.
Do not use a real root until separate prior authorization covers every path
to be read, including all recall candidates. After that authorization, the user
can run live `/note`, `/recall`, cancellation, and plain `/ask` checks with a
scratch config; do not change an existing config. The preferred future live
model is Qwen3 4B Instruct 2507 Q4_K_M; Qwen3 1.7B remains a compatibility
target. Neither is hardcoded. The user accepted M4 core functionality with
Qwen3 4B Instruct; see the [live results and known limitations](docs/plan/milestones.md#m4-live-acceptance-and-correction).

### Remember (M5)

Set `write_enabled = true` under `[memory]` in a scratch configuration with
`enabled = true` and a dedicated **synthetic** root containing an existing
`entries/` directory. `/remember <text>` previews a generated filename and the
exact JSON-escaped UTF-8 content (including its final newline). Fresh uppercase
`Y` creates one new file with owner-only permissions; no existing note is
edited. The 8192-byte file limit includes the newline. Saving makes no model
request. Linux atomic publication requires a filesystem supporting `O_TMPFILE`
and accessible `/proc/self/fd`; there is no overwrite fallback.

With this opt-in, `/recall` keeps all registered paths (up to 31) and fills
remaining slots with newest generated names from `entries/`. It inspects at
most 256 names plus one overflow check, never descends into subdirectories,
and rejects oversized directories rather than ranking a partial scan.
Older entries outside the 32-candidate window remain available by exact
`/note` path. The existing 128 KiB aggregate, 8192-byte composed message,
and 3840-token prompt limits still apply. Without the write opt-in, M4
recall remains registered-path only.

**User-operated live acceptance (passed):**

1. Use a scratch root, a precreated `entries/`, and a synthetic existing note
   outside it. With write opt-in off, verify `/remember` cannot write.
2. Enable writing and run `/remember Saffron café rehearsal`. Check the
   destination and the exact preview, cancel with `n`, and verify no file.
3. Repeat and confirm with fresh uppercase `Y`. Check exactly one new file
   contains the previewed text and newline, permissions are owner-only, and
   the existing note is unchanged. Save different text and verify it gets
   a distinct filename.
4. With the local model active and `[ask] enabled = true`, use a unique
   keyword from one entry to verify `/recall` finds it without registration.
   Verify the source and confirm as usual; check that `/ask` and `time` still work.
5. In a separate synthetic root, make `entries/` a symlink and confirm
   `/remember` fails without creating anything at the target.

### Flight Deck

Run `jarvis --config PATH tui --flight-deck` with a scratch config. The
classic `jarvis tui` remains available, including its Planning and Voice
tools. Start with synthetic memory fixtures only.

1. Press `R` on Home to collect one system snapshot. Open System with `4`
   and check the timestamp and readings. Resize across the wide, medium,
   and compact layouts. Use Tab or the numbered shortcuts to switch views.
2. Open Chat with `2`, press Enter to compose, and submit `/ask What is
   2 + 2?`. While it waits, resize or switch views; Esc cancels locally.
   Send again and verify the reply. Server-side generation may outlive
   local cancellation.
3. With routing enabled, submit a paraphrased report question. Inspect the
   matched label, cancel once, then repeat and confirm with Enter. Try an
   exact command such as `time` and verify it bypasses inference.
4. With an authorized synthetic root, open Memory (`3`), press `R` to list
   paths, `F` to filter, and Enter to view. Browsing must not submit a model
   request. In Chat, verify `/note` and `/recall` preview the exact message
   and require a fresh uppercase `Y`. With write opt-in, verify `/remember`
   cancels without writing and creates only one new entry when confirmed.
5. Press `Q` outside input and check that the terminal returns to normal.

For visual acceptance, compare Home and Chat to the
[approved frames](prototypes/flight-deck-final.md) at 96×26, 72×22, and
40×12. Check the bracketed active view and five-cell meters in color and
monochrome, then resize while composing. Verified zero has an empty meter;
unavailable readings have no meter.

### Natural language monitoring (M6)

In a scratch config with memory disabled, set `enabled = true` and
`routing_enabled = true` under `[ask]`. With the local model running,
start `jarvis --config PATH chat` in a foreground terminal. Routing is
off by default. When enabled, unmatched non-slash input goes to the local
model. Matched reports are text-only and require Enter.

Live acceptance:

1. Type `Could you check how much battery charge I have left?`. Expect
   `Matched report: battery` and no report until Enter. Confirm and check
   the battery report. Repeat with Esc and expect no report.
2. Type `Write a note for me` and an unrelated or ambiguous request.
   Expect no supported match and no action. `/unknown` must bypass routing.
3. With the model unavailable, type `battery`, `RAM`, and `time`. Expect
   immediate reports. A paraphrased question should fail without dispatch
   and leave chat usable.
4. With the model restored, verify ordinary `/ask` separately. If you
   repeat memory checks, use synthetic fixtures only.

Enter `exit` or `quit`, press Ctrl+D (EOF), or press Ctrl+C at the prompt to
leave. During speech, Ctrl+C stops the reply without falling back and
returns to `jarvis>` instead. Typed replies use the usual voice setting, mute
marker, and speech lock.

`jarvis disable` blocks new chat sessions and automatic announcements and
scheduled briefings. An open chat checks again before dispatching a query;
manual one-shot reports still print, without speech. Disabling does not stop
audio already playing, but it blocks new synthesis, playback, or fallback
stages when they next check the switch. `jarvis enable` removes only this
blocker: it doesn't change mute, gaming mode, history, config or timers,
play anything, or replay a missed briefing. The default is enabled.

### Manual chat verification (v0.2 Phase 5)

1. In Fish from the checkout, run `jarvis --config config.example.toml chat`.
   Try `?`, `  BaTtErY  `, `what time is it`, a blank line, and `status; health`.
   Expect the local-time greeting once, help, two silent text replies, no reply for the blank line, and one
   rejection with the prompt still open. Check `quit`; in separate sessions
   check Ctrl+D at an empty prompt and Ctrl+C at the prompt (no traceback).
2. With your existing voice setup unmuted, run
   `jarvis --config voice.toml chat`. The greeting should print before it is
   spoken. Type `briefing`: the full report should appear before one concise
   reply using “sir” (or your preferred address) once. Press Ctrl+C while it speaks;
   expect no fallback and a new prompt. Type `time` and confirm it speaks
   normally, then `exit`.
3. To leave your persistent state untouched, run the following in Fish from
   the checkout. Expect `disabled`, a chat refusal without a greeting, a
   silent status report, and then `enabled` with no audio on enable.

   ```fish
   set -l chat_state (mktemp -d "$PWD/tests/manual-chat.XXXXXX")
   test -n "$chat_state"; and begin
       env XDG_STATE_HOME="$chat_state" jarvis disable
       env XDG_STATE_HOME="$chat_state" jarvis state
       env XDG_STATE_HOME="$chat_state" jarvis --config voice.toml chat
       env XDG_STATE_HOME="$chat_state" jarvis --config voice.toml status
       env XDG_STATE_HOME="$chat_state" jarvis enable
       env XDG_STATE_HOME="$chat_state" jarvis state
   end
   ```

   These user-only terminal and audio checks are pending.

## Configuration and optional voice

`--config PATH` goes **before** the command and overrides the XDG config. From
the project root, to use your own voice-enabled `voice.toml` explicitly
(the file and model are not bundled):

```fish
jarvis --config voice.toml briefing
```

For a new local voice configuration, start with `config.example.toml` and
enable `[voice]` with your locally supplied Piper model path. The manual
checks below assume you saved that configuration locally as `voice.toml`.

Third-party runtimes and models are installed separately. See
[third-party attribution and license status](docs/third-party.md).

Without `--config`, Jarvis looks for `$XDG_CONFIG_HOME/jarvis/config.toml`, or
`~/.config/jarvis/config.toml` if `XDG_CONFIG_HOME` is unset or empty. Launcher
setup does not write config. If you already have a working voice config, keep
it; do not run `voice-config`. If you have no XDG config and want to opt in to
voice for commands without `--config`, run this separate setup from the project root:

```fish
~/.venv/bin/python -I -B setup-local.py voice-config
```

This creates the XDG config with `[voice] enabled = true` and the absolute path
to this checkout's `models/voice/jarvis-medium.onnx`. Setup requires the model
and matching `.onnx.json` to exist and rejects a relative `XDG_CONFIG_HOME`.
Rerunning it with an existing config (including a dangling symlink) reports a
collision and leaves the config unchanged. Keep or edit an existing config
yourself; [`config.example.toml`](config.example.toml) is a silent example.

The optional `piper_model` is resolved relative to the TOML file's directory
unless it's absolute.
A missing selected config uses defaults (speech off), even if you passed an
explicit path. Invalid configuration names the file and exits with code 2
before producing a report.

The optional `[personality]` table changes the form of address in the chat
greeting and spoken report summaries. It does not change the text of reports.
The default is `sir`. Use a nonblank, printable single-line string:

```toml
[personality]
address = "Captain Reyes"
```

With `[voice] enabled = true`, `status`, `health`, and `briefing` each print and
flush the full report before speaking once. Status speaks key readings,
health speaks warnings or a qualified no-warning result, and briefing adds a
greeting and the local time. Speech notes missing readings without treating
them as zero or as evidence of good health. Battery percentage uses one
decimal place in text and speech when reported.

For Piper playback, Jarvis prefers executable `bin/piper` in the running
Python's virtual environment, even without activation; otherwise it looks for
`piper` on `PATH`. Playback needs `pw-play` on `PATH`, a working PipeWire session,
and a local British English `.onnx` model with its matching `.onnx.json`.
If the model is missing or Piper synthesis or playback fails or times out,
Jarvis tries `espeak-ng` on `PATH` with `en-gb`. Each tool invocation has a
60-second timeout. Jarvis does not download speech tools or models.

- **No speech:** Check the selected file and `[voice] enabled = true`.
  Run `jarvis unmute` if you previously muted Jarvis. A busy speech lock
  also skips audio instead of queueing it.
- **Different voice:** You may be hearing eSpeak NG. Check the model path
  relative to the selected TOML, its matching `.onnx.json`, and the Piper and
  PipeWire prerequisites.
- **`jarvis: speech unavailable`:** Neither speech route completed. Check
  stderr for the reported causes; the terminal report remains usable and the
  command still exits with code 0.

## Announcement and speech controls

Manual reports and typed replies are not subject to quiet hours, session
checks, cooldown, or deduplication. `jarvis mute` applies to future manual and
automatic speech across invocations, regardless of the selected config.
`jarvis unmute` removes that override, but does not enable voice in TOML.
To stop speech already running in your foreground terminal, press **Ctrl+C**.
Jarvis stops and reaps its own current tool without falling back. A one-shot
command exits 130; `jarvis chat` returns to the prompt.
There is no global shortcut, and mute does not stop an already-running tool.

Automatic speech requires both `[voice] enabled = true` and `[announcements]
enabled = true`. Optionally set `quiet_start` and `quiet_end` together as
quoted `"HH:MM"` local times. Start is inclusive, end exclusive, and a
start later than end crosses midnight. Omitting both means no quiet hours.
Set integer seconds by kind under `[announcements.cooldowns]` (default 60,
range 0–86400; zero only disables cooldown). Supply a stable event ID, not
a new ID on each retry: the same `(kind, event ID)` is skipped for 24 hours.
Up to 128 unexpired attempts are remembered; if full, automatic speech waits
for an entry to expire. An admitted attempt counts even if it cannot play.

Jarvis requires a fresh logind check of your active local graphical session
(Wayland or X11) with `LockedHint=no`. Missing or invalid evidence stays
silent. Jarvis rechecks before synthesis, playback, and fallback; it does
not monitor changes after audio starts. No compositor or fullscreen state is
queried. Use `jarvis gaming on` before gaming or whenever you want to silence
only automatic speech, and `jarvis gaming off` to remove just that blocker.
These commands do not edit TOML, affect manual reports, bypass other checks,
or stop current playback.

Migration: Remove `--session-json` from callers and `game_app_ids` /
`game_process_names` from `[schedule]` at your convenience. The old flag
and valid old lists are accepted but ignored, including old blocker values.

Speech state uses `$XDG_STATE_HOME/jarvis/` (absolute paths only), or
`~/.local/state/jarvis/`. It contains `muted`, `gaming`, `history.json` (and its
temporary staging file), and `speech.lock`. Use the same state location in
all invocations; don't remove the lock file while any Jarvis is running.
The master switch uses a separate `disabled` marker in that directory.
History stores IDs, kinds and timestamps, not spoken text. Blocked
announcements are silent no-ops (exit 0); invalid CLI/config input exits 2.

## Timed briefings (v0.2 Phase 3)

Eligibility uses logind, not Niri. The user reported that the graphical login
greeting did not work and withdrew it from acceptance. Do not install or debug
the login hook. If previously installed, [back up its autostart symlink](#back-up-the-withdrawn-login-autostart-link).

Phase 3 is [closed under the user's revised criteria](docs/phase-3-verification.md#phase-3-closeout).
The 18:30 evening briefing was verified live. The morning timer remains
available and passed automated verification; live verification was waived,
not passed. The live missed-slot-after-resume check remains open in Phase 7.
Do not repeat the earlier diagnostics or change working timer state to retire
the login hook.

### Install without activation

In Fish from the checkout root, with `~/.local/bin/jarvis` already set up:

```fish
set -l project (pwd -P)
env PYTHONDONTWRITEBYTECODE=1 "$HOME/.local/bin/jarvis" scheduled --help
```

If it doesn't recognize `scheduled`, stop: the existing launcher isn't using
this version of the checkout. Don't replace the working voice/launcher setup.
Use an absolute XDG config directory; below, the default is `~/.config`.
The per-user manager needs to use the same XDG config and state paths as your
terminal; see the context comparison below before activation.

```fish
set -l cfg "$HOME/.config"
if set -q XDG_CONFIG_HOME[1]; and test -n "$XDG_CONFIG_HOME"
    set cfg "$XDG_CONFIG_HOME"
end
set -l units "$cfg/systemd/user"
mkdir -p "$units"
for file in jarvis-briefing@.timer jarvis-briefing@.service
    ln -sT -- "$project/integrations/$file" "$units/$file"; or break
end
```

Run these blocks in the same Fish session. `ln` leaves existing destinations
alone; stop on a collision and inspect it. The links require the checkout to
stay in place. No timer is enabled by installing these files.

### Configure briefing times

```fish
nano "$cfg/jarvis/config.toml"
```

Keep the existing `[voice]` table and Piper model. Merge into any existing
tables (do not create duplicate TOML tables). Automatic speech requires
`enabled = true` under **both** `[voice]` and `[announcements]`. Use the desired
subset of these keys; omission means off for that trigger:

```toml
[schedule]
morning = "08:00"
evening = "18:30"
```

Each configured time must match its systemd drop-in. For example these
commands create the two drop-ins without overwriting existing files (`>?` is
Fish's no-clobber output redirection). Use your own local `HH:MM` values and
run only the pair(s) you enabled in TOML:

```fish
set -l morning_dir "$units/jarvis-briefing@morning.timer.d"
mkdir -p "$morning_dir"; and printf '[Timer]\nOnCalendar=*-*-* 08:00:00\n' >? "$morning_dir/schedule.conf"
set -l evening_dir "$units/jarvis-briefing@evening.timer.d"
mkdir -p "$evening_dir"; and printf '[Timer]\nOnCalendar=*-*-* 18:30:00\n' >? "$evening_dir/schedule.conf"
```

For a change to an existing schedule, edit both TOML and the relevant drop-in,
then `systemctl --user daemon-reload` and restart only the already-enabled
instance (`systemctl --user restart jarvis-briefing@morning.timer`, or
`jarvis-briefing@evening.timer`). Times use the machine's local time zone.
The first 60 seconds from the intended minute are eligible; a timer resumed
later is skipped, and services recheck the window and fresh session before
starting audio. A resume still inside the minute is not distinguishable from
an on-time start by the calendar timer. Repeated local times use the same slot
ID for that date. No persistence catch-up, wake request, or resident Jarvis
process is configured.

Both timers share the `briefing` cooldown and existing speech lock and mute state.

### Read-only diagnostics (no activation or speech)

**Diagnostic reference:** The user already reported that the scratch-config
diagnostics matched expectations. Do not repeat them for current acceptance or
disable active timers to run this block.
From the repo in a graphical Fish terminal, use the launcher pointing at
this checkout. The following uses a new project-local scratch directory,
no-clobber TOML, and isolated speech state. Run the block only if `mktemp`
succeeds. No live config or state changes, metrics, or playback:

```fish
set -l scratch (mktemp -d "$PWD/tests/.phase3-manual.XXXXXX")
set -l run env -u NIRI_SOCKET PYTHONDONTWRITEBYTECODE=1 XDG_STATE_HOME="$scratch/state" "$HOME/.local/bin/jarvis"
$run --config "$scratch/probe.toml" scheduled --desktop-check
printf '[voice]\nenabled = true\n[announcements]\nenabled = true\n[schedule]\nmorning = "%s"\n' (date +%H:%M) >? "$scratch/probe.toml"
$run --config "$scratch/probe.toml" scheduled morning --check
if $run gaming on; and $run gaming on
    $run --config "$scratch/probe.toml" scheduled morning --check
    $run --config "$scratch/probe.toml" announce phase3 manual-test 'This should stay silent.'
end
$run mute
$run gaming off
$run gaming off
$run --config "$scratch/probe.toml" scheduled morning --check
$run unmute
$run --config "$scratch/probe.toml" scheduled morning --check
```

Expect `session-eligible` if logind reports the required unlocked session.
Within the configured minute, the morning preflight should go from clear
to `gaming`, then `muted` after gaming goes off, then clear again after
unmute. If the minute rolls over, start with a new scratch directory.
The `announce` test should be silent. If logind reports `locked`,
`session-unavailable`, or `session-stale`, `gaming off` cannot clear it.
A clear preflight doesn't check lock contention, history, or audio.

If you want to verify the manual distinction audibly, bracket
`$run briefing` (using your existing config) with `$run gaming on` and
`$run gaming off`. The report and configured voice should still work.
The scratch state does not inherit your normal mute marker; skip this
optional audio test if you need silence.

Report only fixed result codes and whether the optional audio check passed.
A terminal check isn't evidence about the installed oneshot. See the
[verification record](docs/phase-3-verification.md#approved-policy-change).

### Opt-in activation, inspection, and disabling

The commands below are for user-only timer setup and maintenance, not the
login-hook backup. The activation and disabling commands **change** the user
manager; do not rerun setup for working timers.

```fish
systemctl --user daemon-reload
systemctl --user enable --now jarvis-briefing@morning.timer
systemctl --user enable --now jarvis-briefing@evening.timer
```

```fish
systemctl --user list-timers --all 'jarvis-briefing@*.timer'
systemctl --user status jarvis-briefing@morning.timer jarvis-briefing@evening.timer --no-pager
journalctl --user --no-pager -n 30 -u jarvis-briefing@morning.service -u jarvis-briefing@evening.service
```

An inactive oneshot after completion is normal. Scheduled suppression reports
fixed reason codes, not window titles, session IDs, settings values, or
spoken content. Do not manually start an actual service as an eligibility
test. For timer maintenance only, to disable one or both scheduled briefings:

```fish
systemctl --user disable --now jarvis-briefing@morning.timer
systemctl --user disable --now jarvis-briefing@evening.timer
systemctl --user stop jarvis-briefing@morning.service jarvis-briefing@evening.service
nano "$cfg/jarvis/config.toml"
```

Remove only the corresponding time keys from TOML; leave the manual voice
config in place.

### Back up the withdrawn login autostart link

Run this in Fish only if you installed the project symlink using the earlier
instructions. It moves just that symlink, not its target, to a name that does
not end in `.desktop`. It does not edit runtime config, change systemd units
or timer state, or start or stop a service. Use the same XDG config location
and checkout path as when you installed the link. Run from that checkout root.

```fish
begin
    set -l cfg "$HOME/.config"
    if set -q XDG_CONFIG_HOME[1]; and string match -q '/*' -- "$XDG_CONFIG_HOME"
        set cfg "$XDG_CONFIG_HOME"
    end
    set -l target (pwd -P)/integrations/jarvis-login.desktop
    set -l from "$cfg/autostart/jarvis-login.desktop"
    set -l to "$cfg/autostart/jarvis-login.desktop.disabled"
    set -l actual (command readlink -z -- "$from" | string split0)
    if not test -L "$from"; or not test "$actual" = "$target"
        echo 'No change: source is not the expected project symlink.'
    else if test -e "$to"; or test -L "$to"
        echo 'No change: destination already exists.'
    else if command mv -nT -- "$from" "$to"; and not test -L "$from"; and not test -e "$from"
        echo "Moved link to $to"
    else
        echo 'Move not confirmed; stop without replacing either path.'
    end
end
```

If the backup name is taken, choose another unused name that does not end in
`.desktop`. To undo the move only if you intentionally want to restore the
hook, swap the `from` and `to` paths (using your actual backup name) and keep
the same target and no-overwrite guards. No login retest is required.

## Offline verification

From the project root with the dependencies already available:

```fish
env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -m unittest discover -s tests -p 'test_*.py' -v
```

The suite uses project-local launcher/config fixtures and mocks for metrics and
speech; it does not play audio. For the dependency-free, no-metrics-import run
and the startup measurements, see the [Phase 1 verification record](docs/phase-1-verification.md).

### Manual speech controls (v0.2 Phase 2)

In Fish from the checkout, with your existing audio setup, use a scratch
state directory so your usual mute preference is untouched:

```fish
set -l speech_state (mktemp -d "$PWD/tests/manual-speech.XXXXXX")
test -n "$speech_state"; or return 1
env XDG_STATE_HOME="$speech_state" jarvis mute
env XDG_STATE_HOME="$speech_state" jarvis --config voice.toml status
env XDG_STATE_HOME="$speech_state" jarvis unmute
env XDG_STATE_HOME="$speech_state" jarvis --config voice.toml announce briefing smoke "This must not play."
env XDG_STATE_HOME="$speech_state" jarvis --config voice.toml briefing
```

Check the muted status prints the full report silently. After unmuting, rerun
`announce` without an observation; it stays silent even with automatic
speech enabled in a separate test config. Check the restored briefing prints
first and uses the original voice. Rerun briefing and press Ctrl+C while it
speaks: playback should stop without fallback, then the next briefing should
be able to speak. Use the [offline fixtures](docs/phase-2-verification.md) for
controlled gaming/fullscreen/lock/unknown, clock, and concurrency checks;
never substitute a fake clear observation on a real desktop. Manual audio
checks are pending.

### Manual fresh-shell verification (v0.2 Phase 1)

After launcher setup, open a **new Fish terminal with no venv active**.
Do not start it from an activated shell.
Run the following outside the checkout. If `VIRTUAL_ENV` is set, `type -t jarvis`
isn't `file`, or `command -s jarvis` doesn't show `$HOME/.local/bin/jarvis`,
stop before running reports. Use `type -a jarvis` to identify a shadowing Fish
function/alias or another executable on `PATH`; don't overwrite either.
Replace `/absolute/path/to/jarvis` below with your checkout's absolute path.

```fish
cd "$HOME"
set -q VIRTUAL_ENV; and echo "A venv is active; stop here."
type -t jarvis
command -s jarvis
type -a jarvis
readlink -- "$HOME/.local/bin/jarvis"
```

For the verified installation, the link target should be `$HOME/.venv/bin/jarvis`.

```fish
set -l project /absolute/path/to/jarvis
for report in status health briefing
    jarvis $report
    jarvis --config "$project/config.example.toml" $report
end
```

Confirm both invocations print a full report for each command. With the
voice-enabled XDG config and working local audio, the first prints before one
audible summary; the explicit example stays silent, proving the override.
With no XDG config, both should be silent; that checks the defaults but not
a distinguishable override. The user confirmed the fresh-shell checks,
including the explicit override; see the [Phase 1 record](docs/plan/roadmap.md#v02-phase-1-simpler-cli-launcher).

### Original v0.1 manual check

For a manual check of the original explicit configs, run these from
the project root with the existing environment active:

```fish
for report in status health briefing
    jarvis --config voice.toml $report
    jarvis --config config.example.toml $report
end
```

With `voice.toml`, confirm the full terminal report appears before one short,
command-specific summary is heard. With `config.example.toml`, confirm the
full report appears with no speech. See the
[Phase 4 verification record](docs/plan/roadmap.md#phase-4-verification-record)
for the evidence already recorded.

---

## Project documentation

| File | Purpose |
|---|---|
| `docs/01-prd.md` | What and why |
| `docs/02-trd.md` | How: stack and architecture |
| `docs/03-design.md` | Screens, components, visual rules |
| `docs/04-appflow.md` | User journeys and navigation |
| `docs/05-schema.md` | Data models and API contracts |
| [Plan index](docs/06-plan.md) | Current release gate, completed work, and historical records |
