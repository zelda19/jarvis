# Typed AI and memory milestones

[Back to plan](../06-plan.md)

## Typed `/ask` M1 (approved)

**M1 functional acceptance complete.** The user confirmed the functional pass
and the reviewer reported no blockers, including correction 2. Matched performance
measurements and earlier open manual and reliability checks remain open.

- [x] Add explicit opt-in typed `/ask` using a manually managed local service at
  `127.0.0.1:8080`. Preserve input casing, bound request and response sizes,
  and use a configurable timeout. Keep requests stateless, with no memory, and
  leave deterministic commands unaffected.
- **Verify:** Check the opt-in boundary, casing, size bounds, timeout,
  statelessness, and unchanged deterministic commands. See the
  [manual checks](../../README.md#manual-ask-checks).
- Typed `/recall` M3 is separately approved above. ICM is provisional.

### `/ask` M1 offline verification

The coder described the focused command as follows; the heredoc formatting
below is reconstructed from that description, not an exact command transcript:

```sh
env -i /usr/sbin/python -I -S -B - <<'PY'
import sys, unittest
sys.path.insert(0, 'tests')
import phase3_fixture
unittest.defaultTestLoader.testNamePatterns = ['*.AskTests.*', '*.ChatTests.*', '*.CliConfigTests.*']
sys.argv[1:] = ['tests']
raise SystemExit(phase3_fixture.main())
PY
```

```text
Ran 32 tests in 0.615s
OK
```

The coder also reported `env -i /usr/sbin/python -I -S -B tests/phase3_fixture.py tests`
with:

```text
Ran 139 tests in 9.309s
OK
```

The coder reported `git diff --check` exited 0. The `/ask` fixtures mock the
local transport and cover disabled requests, casing and one-message payloads,
limits, errors, and deterministic dispatch. These results are not a live
service pass.

#### Timeout correction

Independent review initially found that socket inactivity timeouts did not
bound a progressing response. The corrected [`ask.py`](../../src/jarvis/ask.py)
adds an HTTP-exchange deadline. It assumes foreground Linux execution with
`SIGALRM` unblocked and refuses an active process alarm. The reviewer concluded
that the earlier P2 is resolved, with no blockers for the foreground main-thread
Linux CLI. The follow-up was read-only and did not independently rerun tests.
This review preceded correction 2.

**Lesson:** A socket inactivity timeout cannot bound a slow but progressing response; bound the entire HTTP exchange.

The coder reported rerunning the focused command described above:

```text
Ran 34 tests in 0.737s
OK
```

The coder reported rerunning `env -i /usr/sbin/python -I -S -B tests/phase3_fixture.py tests`:

```text
Ran 141 tests in 9.307s
OK
```

The coder also reported `git diff --check` exited 0 after the correction.

#### Correction 2: final answers

The user confirmed disabled, monitoring, and inference checks. Initially an
identifier request produced no visible identifier after 256 tokens in 15.60 s.
With `/no_think`, identifier, arithmetic, and `READY` prompts worked. These
observations do not establish the cause.

[`ask.py`](../../src/jarvis/ask.py) now sends
`chat_template_kwargs.enable_thinking = false` without changing the prompt or
budgets, and reports reasoning-only replies without displaying reasoning.
The user confirmed successful inference, disabled configuration, the exact
identifier without `/no_think`, server failure handling and recovery in the
same session, and monitoring. This is a user-confirmed M1 functional pass,
not independent proof of rendered template behavior. Server build
`b12359-b1b770d90d` and the template comparison remain unconfirmed; see the
[manual checks](../../README.md#manual-ask-checks). The reviewer reported no
blockers for M1 including correction 2, without an independent test rerun or
performance or template-differential evidence.

Matched latency, CPU, and RSS measurements remain pending. The earlier failed
15.60-second attempt is not a performance benchmark.

**Lesson:** HTTP success alone isn't proof a template option took effect.

The coder reported rerunning the focused heredoc described above:

```text
Ran 35 tests in 0.766s
OK
```

The coder reported this full command in Bash:

```bash
env -i /usr/sbin/python -I -S -B tests/phase3_fixture.py tests |& tail -n 9; exit "${PIPESTATUS[0]}"
```

```text
Ran 142 tests in 8.868s
OK
```

The 35 focused and 142 full results are historical; they were not rerun for
the user-confirmed functional pass.

## Typed `/note` M2 (approved)

**M2 complete.** The user confirmed live acceptance below. Packaging
verification, post-change regressions, and the metadata review verdict are
recorded separately.

- [x] Add explicit typed `/note` for synthetic project-local Markdown fixtures
  only, not a real vault. Require an explicit canonical relative path, exact
  safe preview, and fresh keyboard authorization before using selected content.
  Return source-labeled text; enforce the existing combined context budget and
  boundary, and reject ambiguous paths, traversal, and symlink escapes. No
  actions, persistence, or new dependencies. Keep stateless `/ask` and
  monitoring unchanged.
- **Verify:** Check the preview and fresh authorization, path and boundary
  rejection, combined context budget, source labeling, and unchanged `/ask`
  and monitoring. User-reported live acceptance is recorded below.
- The separately approved typed `/recall` phase is below.

### `/note` M2 offline verification

The coder reported the focused M1 heredoc below the M1 heading, with
`testNamePatterns` replaced by
`['*.NoteTests.*', '*.AskTests.*', '*.ChatTests.*', '*.CliConfigTests.*']`:

```text
Ran 42 tests in 1.229s
OK
```

The coder reported running the following in Bash:

```bash
env -i /usr/sbin/python -I -S -B tests/phase3_fixture.py tests |& tail -n 9; exit "${PIPESTATUS[0]}"
```

```text
Ran 149 tests in 9.259s
OK
```

The coder reported `git diff --check` exited 0. Fixtures cover exact paths,
unsafe links, size and display safety, preview, authorization, and cancellation.
These offline results alone do not establish a live pass or completed review.
See the [manual checks](../../README.md#synthetic-note-checks).

### M2 packaging verification

- [x] Verify the wheel fixture inventory and contents. The user reported a
  manual build of `jarvis-0.2.0-py3-none-any.whl`, full inventory `PASS`, and
  byte-for-byte matches for all three approved fixture paths. The exact build
  and comparison commands were not supplied; this does not verify an installed
  launcher.

The coder verified the explicit metadata paths and reran the focused command
described above after the packaging change:

```text
Ran 42 tests in 0.978s
OK
```

The coder reran the full isolated command shown above:

```text
Ran 149 tests in 8.685s
OK
```

One guarded scratch build using `setuptools.build_meta.build_wheel` exited 1
during `egg_info` on `PKG-INFO` with
`RuntimeError: build blocked: permission change`. No wheel archive, inventory,
or byte comparisons were produced. No install or retry was performed. The
exact build command was not supplied.

The reviewer concluded that the exact declaration is resolved at source level
and found no other confirmed source blocker. The reviewer did not independently
rerun tests. That review preceded the user-reported wheel verification above.

**Lesson:** Passing source tests does not verify bundled data.

### M2 live acceptance

The user reported that `conversation/Example.md` returned blue and
`journal/Example.md` returned red with the correct paths; cancellation
produced no reply; basename and traversal requests were rejected; and plain
`/ask`, `time`, and `status` worked.

## Typed `/recall` M3 (approved)

**M3 complete.** The user confirmed all live checks passed; no additional
transcripts or timings were supplied.

- [x] Accept explicit typed `/recall <natural-language question>` without a
  filename. Read only the three packaged synthetic fixtures via the existing
  safe reader; do not recursively discover files.
- Select deterministically using unique casefolded non-stopword whole-token
  overlap with note content. Rank by the number of distinct matches. A unique
  positive leader selects one note; tied leaders ask the user to refine the
  question, and no match makes no submission.
- Reuse M2's 4096 UTF-8 byte limit for the entire message without truncation,
  exact snapshot preview, fresh `Y` authorization, application-rendered source
  attribution, and statelessness. No vault, writes, index, vector database,
  dependencies, or agent actions.
- **File plan:** `src/jarvis/cli.py` handles the explicit command and
  confirmation flow; `src/jarvis/note.py` handles allowlisted selection using
  the safe reader; `tests/` covers selection and submission with fake transport;
  update the affected README and project docs to reflect verified behavior.
- **Verify:** With synthetic fixtures and fake transport, distinguish rehearsal
  from Rin, reject a generic tie and no hits without submission, and cover
  cancellation and over-budget input. Run focused and full suites before
  user-only live acceptance.

### M3 offline verification

The coder reported rerunning the M2 focused heredoc and observed:

```text
Ran 48 tests in 1.330s
OK
```

The coder reported running in Bash:

```bash
env -i /usr/sbin/python -I -S -B tests/phase3_fixture.py tests |& tail -n 9; exit "${PIPESTATUS[0]}"
```

```text
Ran 155 tests in 13.775s
OK
```

The coder reported `git diff --check` passed. The `/recall` fixtures use fake
transport and cover Rin and rehearsal, repeated terms, ties and unrelated
queries, cancellation, source attribution, and a stateless subsequent `/ask`.
The reviewer found no confirmed implementation defects and identified missing
README recall guidance as a P2 while the documentation update was underway.
The guidance is now present; no follow-up review or independent test rerun is
claimed. The user subsequently confirmed all M3 live checks passed. See the
[manual checks](../../README.md#synthetic-recall-checks).

## Memory root M4 (approved)

**Closed under revised core acceptance.** The user confirmed live acceptance
with Qwen3 4B Instruct. Future real-root access still requires separate narrow
authorization, including the candidate paths for recall.

- [x] Add `[memory] enabled` and `root`, disabled by default. Enabling
  requires an explicit root. Config loading and startup perform no filesystem
  access to it. Disabled mode retains synthetic fixtures; enabled mode uses the
  authorized root only, without mixing or fallback.
- Use read-only explicit `/note` with an exact relative Markdown path or
  on-demand `/recall` without a filename. Configure an allowlist of at most
  32 exact relative Markdown paths for recall; do not scan directories.
- Allow 8192 UTF-8 bytes per file and for the entire composed memory message.
  After keyboard confirmation, verify the rendered prompt fits within 3840 tokens
  and reserve 256 output tokens in the 4096-token context. Plain `/ask` retains
  its 4096-byte cap.
  Limit candidate contents to 128 KiB per recall. Fail closed on an invalid or
  oversized candidate, without partial ranking or truncation.
- Preserve spaces and Unicode safely. Reject absolute and noncanonical paths,
  symlinks, hardlinks, and special files, including in root components. Use
  descriptor-relative reads; follow no links and make no writes or indexes.
- Keep the immutable exact preview, fresh `Y`, application-supplied source
  label, and plain `/ask` isolation.
- **Verify:** Use synthetic fixtures only for configuration, budgets,
  confinement, and preservation tests. A real-root check requires separate
  narrow authorization with the recall candidate list; live checks are user-only.
  For future live acceptance, the user prefers Qwen3 4B Instruct 2507 Q4_K_M;
   retain Qwen3 1.7B compatibility as a target. Do not hardcode either model.

### M4 live acceptance and correction

**User-confirmed core acceptance with Qwen3 4B Instruct.** Explicit retrieval,
automatic recall, source attribution, cancellation, path rejection, plain
`/ask`, and monitoring commands passed.

Known limitations accepted by the user:

- Keyword recall does not match synonyms such as “old” and “age.”
- The original 4468-byte profile passed the former 4096-byte barrier but
  returned `local server timed out`. The server step is unknown. Retrieval
  succeeded after the user shortened the profile; the original larger note
  has no successful live verification.
- Model replies occasionally use the wrong perspective or include unnecessary
  information.

### M4 offline verification

The coder reported the focused M2 heredoc with `testNamePatterns` set to
`['*.MemoryTests.*', '*.NoteTests.*', '*.AskTests.*', '*.ChatTests.*', '*.CliConfigTests.*']`:

```text
Ran 55 tests in 1.866s
OK
```

The coder reported running in Bash:

```bash
env -i /usr/sbin/python -I -S -B tests/phase3_fixture.py tests |& tail -n 9; exit "${PIPESTATUS[0]}"
```

```text
Ran 162 tests in 10.280s
OK
```

The coder reported `git diff --check` passed. The synthetic tests cover
configuration, confinement, budgets, and preservation. The independent
read-only review found no confirmed code or configuration blockers; it did
not independently rerun tests or provide live evidence. Live acceptance is
based on the user report above, not this offline run. See the
[memory-root instructions](../../README.md#optional-memory-root-m4).

## M5: Persistent Markdown `/remember` (complete)

- [x] User confirmed live acceptance: confirmed creation, cancellation,
  automatic recall without registration after restarting JARVIS, and
  unchanged ordinary `/ask` and monitoring commands.

Create-only supersedes appending: atomic replacement cannot protect against
an external editor saving between a final check and replacement. See the
[M5 interface and acceptance checklist](../../README.md#remember-m5).

Offline verification passed: 16 focused M4/M5 tests and 171 full isolated
regressions (`env -i /usr/sbin/python -I -S -B tests/phase3_fixture.py tests`).
Only synthetic roots and fake model transport were used.

**Lesson:** Compare the JSON-escaped preview and persisted UTF-8 bytes
separately so Unicode escaping is not mistaken for a content change.

## M6: Natural language intent routing (complete)

- [x] User reported live acceptance passed: eight natural-language report
  routes, cancellation and rejection, legacy commands, and existing explicit
  model and memory workflows.
- Opt-in foreground typed routing classifies unmatched non-slash input
  through the existing loopback model. Exact aliases and explicit commands
  take precedence. Preview a single validated report intent and require
  Enter before running the existing report text-only.
- Unknown or malformed output, cancellation, and transport failure run no
  report. The routing path cannot dispatch shell, state changes, or memory
  commands. Existing explicit commands and confirmations remain unchanged.

Offline verification: five focused routing tests and 176 full isolated
regressions passed. See the [live checklist](../../README.md#natural-language-monitoring-m6).
