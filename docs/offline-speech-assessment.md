# Offline speech recognition compatibility assessment

**Status: Stage 1 closed; Stage 2 metadata-only preflight approved.**
Recognizer selection, installation, model downloads, and integration remain
unapproved. Chat and TUI are still keyboard-only. Wake word remains out of
scope, and Gmail and other external integrations remain postponed.

## Stage 1: User-observed source identification

| USB microphone state | User observation |
|---|---|
| Connected | `alsa_input.usb-Generic_AB13X_USB_Audio_20210926172016-00.mono-fallback` appeared at index `19185`. |
| Disconnected | The source disappeared. |
| Reconnected | The identical source name reappeared at index `19965`. |

This identifies the source by name across the reported reconnect; the index
changed and is not a persistent identifier. The observations establish source
visibility only, not capture, audio quality, or recognition.

### Stage 1 live capture acceptance

The user reported three successful 3-second captures at 47.39%, 50.68%,
and 56.43% RMS. Ctrl+C cancelled capture; an absent USB microphone was
rejected; reconnection restored capture; and mid-recording unplug aborted
without reporting success. The user confirmed normal recorder cleanup.
Independent live process/descriptor checks after cancellation, timeout, or
unplug were not reported. This is capture evidence, not recognition evidence.

## Stage 2: Recognizer metadata preflight

**Approved for metadata only; no recognizer or dependency selected.** The
read-only check targets regular CPython 3.14.10 on Linux x86-64. Use
current publisher or package-index metadata to check the Vosk wheel tags,
Python constraints, and bundled native library requirements. Trace declared
direct and transitive dependencies using release metadata and applicable
environment markers; check Python and platform compatibility for each, and
note native/runtime requirements that wheel tags alone cannot establish.
Keep this separate from capture-backend evaluation.

**Result: unknown.** The coding agent cannot launch the background research
workflow, so no current authoritative metadata was verified. Vosk wheel eligibility, native library compatibility, and the dependency
chain for this target are all unverified; the upstream links below are leads,
not current findings. No packages or models were downloaded or installed, and
no imports, device probes, or recognition tests were run for Stage 2. Even a
positive metadata result would not prove that Vosk loads or recognizes speech
on the target.

### Stage 2 follow-up: dependency metadata (2026-11-26)

**Metadata verified; runtime unverified.** The Vosk 0.3.45 wheel, CFFI
2.1.1 `cp314` wheel, and model size are user-supplied inputs; their artifacts
and size were not researched again. This check used regular CPython 3.14.10
on Linux x86-64 with no extras selected.

[Vosk 0.3.45 release metadata][vosk-json] says `Requires-Python: >=3` and
lists five unconditional dependencies: `cffi>=1.0`, `requests`, `tqdm`,
`srt`, and `websockets`. [CFFI 2.1.1 metadata][cffi-json] says `>=3.10`
and `pycparser; implementation_name != "PyPy"`, which applies on CPython.
Requests requires `charset_normalizer>=2,<4`, `idna>=2.5,<4`,
`urllib3>=1.26,<3`, and `certifi>=2023.5.7`; its other requirements are
extra-only. `tqdm`'s `colorama` marker is Windows-only and its other
requirements are extra-only. `idna` and `urllib3` likewise add no base
requirements (urllib3's `backports-zstd` also requires Python `<3.14`).
The remaining rows have no declared runtime dependencies.

| PyPI release checked | Python floor | Non-yanked distribution for this target |
|---|---|---|
| [requests 2.34.2](https://pypi.org/pypi/requests/json) | `>=3.10` | `py3-none-any` wheel and sdist |
| [tqdm 4.70.1](https://pypi.org/pypi/tqdm/json) | `>=3.8` | `py3-none-any` wheel and sdist |
| [srt 3.5.3](https://pypi.org/pypi/srt/json) | `>=2.7` | `srt-3.5.3.tar.gz` only |
| [websockets 17.4](https://pypi.org/pypi/websockets/json) | `>=3.11` | `cp314-cp314` manylinux x86-64, `py3-none-any`, and sdist |
| [pycparser 3.12](https://pypi.org/pypi/pycparser/json) | `>=3.11` | `py3-none-any` wheel and sdist |
| [charset-normalizer 3.5.3](https://pypi.org/pypi/charset-normalizer/json) | `>=3.7` | `cp314-cp314` and `cp37-abi3` manylinux x86-64, `py3-none-any`, and sdist |
| [idna 3.20](https://pypi.org/pypi/idna/json) | `>=3.9` | `py3-none-any` wheel and sdist |
| [urllib3 2.8.0](https://pypi.org/pypi/urllib3/json) | `>=3.10` | `py3-none-any` wheel and sdist |
| [certifi 2026.11.20](https://pypi.org/pypi/certifi/json) | `>=3.7` | `py3-none-any` wheel and sdist |

**Verification proof:** Read-only `curl -q --fail --silent --show-error
--max-time 15` requests to the linked JSON endpoints, filtered with `jq`,
returned `info.requires_python`, `info.requires_dist`, and (except for the
two supplied wheels) `urls[].{filename,requires_python,yanked}`. The listed
files all gave `yanked: false`; their Python constraints admit 3.14.10. The
[srt Simple API](https://pypi.org/simple/srt/) returned **30 files, zero
`.whl` filenames** with `Accept: application/vnd.pypi.simple.v1+json`.
The [tagged srt setup](https://github.com/cdown/srt/blob/3.5.3/setup.py)
declares Python modules/scripts and no native extensions or runtime
requirements, and its [tagged tree](https://api.github.com/repos/cdown/srt/git/trees/3.5.3)
has `setup.py` and no `pyproject.toml`. For such a source layout, [pip's
default backend](https://pip.pypa.io/en/stable/reference/build-system/#fallback-behaviour)
uses `setuptools>=40.8.0`; [Setuptools 84.2.1](https://pypi.org/pypi/setuptools/json)
lists a non-yanked `py3-none-any` wheel and sdist and `Requires-Python:
>=3.10`. That is a build-tool candidate, not a Vosk runtime dependency or
proof that the srt sdist builds on 3.14.10.

**Residual risks:** Tagged Vosk source at `cf2560c9` calls CFFI's
[`dlopen` for `libvosk.so` during import][vosk-loader], and
[`SetLogLevel` invokes `vosk_set_log_level`][vosk-log]. Tags and metadata
do not establish whether the installed `_cffi_backend` loads, what ELF
dependencies or symbol versions the shipped `libvosk.so` requires, or
whether the host provides them (e.g. glibc and C/C++ runtime symbols).
Native accelerator wheels for websockets and charset-normalizer are also
not runtime-verified; the index offers universal alternatives. Neither
dependency resolution nor the srt build, Vosk's native call, or recognition
has been run. No package/model files were fetched or installed, and no
audio, device probes, or Piper checks were performed.

### Isolated native smoke check

First obtain separate approval to prepare a **complete project-local
wheelhouse**, including a reviewed offline build or otherwise approved
local wheel for `srt==3.5.3`. PyPI cannot supply that wheel. Review
provenance and hashes before use. If any wheel is missing, stop rather than
using an index or building during the smoke check. Run the following in POSIX
`sh` from the checkout root with networking unavailable. Replace the first
two paths with the approved absolute interpreter and project-local wheelhouse
paths. No activation, project installation, model, audio, or Piper call:

```sh
set -eu
python314=/absolute/path/to/approved/python3.14
wheelhouse="$PWD/approved-vosk-wheelhouse"
scratch=$(mktemp -d "$PWD/.vosk-smoke.XXXXXXXX")
mkdir "$scratch/home" "$scratch/tmp"
clean() {
    env -i HOME="$scratch/home" TMPDIR="$scratch/tmp" PIP_CONFIG_FILE=/dev/null "$@"
}
clean "$python314" -I -B -m venv "$scratch/venv"
grep -Fx 'include-system-site-packages = false' "$scratch/venv/pyvenv.cfg"
py="$scratch/venv/bin/python"
clean "$py" -I -B -c 'import sys, sysconfig; assert sys.implementation.name == "cpython" and sys.version_info[:3] == (3, 14, 10) and sys.platform == "linux" and not sysconfig.get_config_var("Py_GIL_DISABLED"); print(sys.version)'
clean "$py" -I -B -m pip --disable-pip-version-check --no-cache-dir install \
    --no-index --find-links "$wheelhouse" --only-binary=:all: \
    vosk==0.3.45 cffi==2.1.1 requests==2.34.2 tqdm==4.70.1 srt==3.5.3 \
    websockets==17.4 pycparser==3.12 charset-normalizer==3.5.3 \
    idna==3.20 urllib3==2.8.0 certifi==2026.11.20
clean "$py" -I -B -m pip --disable-pip-version-check check
clean "$py" -I -B -c 'import _cffi_backend, vosk; vosk.SetLogLevel(-1); print("Vosk native logging call OK")'
```

Report the interpreter version, `pip check` output, and native-call output
or the first exact failure. Both `No broken requirements found.` and the
final success line are expected for a pass; neither establishes recognition
or audio compatibility. Do not instantiate `Model` or try a download,
fallback, or retry on failure.

**Verified 2026-11-26:** Under separate approval, `/usr/sbin/python` created
two project-local venvs with system site packages disabled. The runtime used
regular CPython 3.14.10 on Linux x86-64 and pip 26.2.2. After verifying the
PyPI artifact hashes and reviewing the `srt` sdist, the build venv built
`srt-3.5.3-py3-none-any.whl` offline using setuptools 84.2.1. The independent
runtime venv installed all eleven pinned wheels with `--no-index` and
`--require-hashes`, then reported `No broken requirements found.` and
`Vosk native logging call OK` after importing `_cffi_backend`, importing
`vosk`, and calling `vosk.SetLogLevel(-1)`.

`du -sk` measured 43,580 KiB for the runtime venv, 8,080 KiB for the wheelhouse,
and 21,620 KiB for the build venv. No model, recognition, audio, or Piper checks
were run; this does not select a recognizer or approve integration.

**Lesson:** Metadata review does not replace a built artifact; verify the
`srt` wheel before starting the offline runtime install.

The separately approved model was downloaded from the official
`https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip`.
Archive size: 41,205,931 bytes; SHA-256:
`30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498`.
The extracted model occupied 69,300 KiB (`du -sk`). Vosk rejected three seconds
of synthetic silence in one measurement: 845.8 ms including model load and
204,648 KiB process peak RSS. This was not a microphone or spoken accuracy
test. The [live command](../README.md#usb-microphone-diagnostic) is user-run.

Stage 2 subsequently passed all 11 user-run restricted-grammar trials.
See the [plan's live timing and rejection record](plan/roadmap.md#usb-speech-input-stage-2-compatibility-preflight).

[vosk-json]: https://pypi.org/pypi/vosk/0.3.45/json
[cffi-json]: https://pypi.org/pypi/cffi/2.1.1/json
[vosk-loader]: https://github.com/alphacep/vosk-api/blob/cf2560c9f8a49d3d366b433fdabd78c518231bec/python/vosk/__init__.py#L21-L36
[vosk-log]: https://github.com/alphacep/vosk-api/blob/cf2560c9f8a49d3d366b433fdabd78c518231bec/python/vosk/__init__.py#L226-L227

### Guardrails for any later capture proposal

Require separate approval for one explicit, bounded foreground invocation,
with no shortcut, listener, or background worker. Resolve the exact Stage 1
source name at start and bind to that source instance, not a saved index or
the system default. If the source cannot be bound unambiguously, fail without
capturing. If it disappears or the binding is lost midstream, abort and
discard that attempt rather than reconnecting, switching sources, or falling
back—even if the same name reappears. Preserve current defaults and working
features, including typed chat, reports, playback, and scheduled briefings.

## Historical findings

- **Vosk:** Its historical model catalog listed the small generic US English
  model `vosk-model-small-en-us-0.15` as **40M**. The catalog's general
  estimate for small models was **about 300 MB of runtime memory**. These
  are indicative catalog figures, not measured or guaranteed disk or RAM
  requirements on the target.
- **Capture paths:** Native PipeWire capture (for example, `pw-record`) is
  a separate option from recognition and could avoid adding Python capture
  bindings. The SoundDevice route instead involves Python `sounddevice`,
  native PortAudio, and CFFI. Even if PipeWire is already in use, that does
  not establish which backend or device PortAudio would reach, or whether
  the Python packages and native libraries would work together.
- **Alternatives:** PocketSphinx and `whisper.cpp` remain leads, not selected
  replacements. Neither accuracy on the built-in microphone nor latency or
  resource use on the target was established.

## Historical evidence limits and source leads

No current package, wheel, release, or model metadata was fetched for this
record. Nothing was installed or downloaded, and no device or capture tests
were performed. Recognizer, capture path, and end-to-end compatibility with
Python 3.14 on the target Arch Linux/PipeWire laptop remain unproven.

These upstream references are leads for a future, separately approved
assessment, not evidence of current support:

- Vosk: [model catalog](https://alphacephei.com/vosk/models),
  [Python package metadata](https://pypi.org/project/vosk/).
- Capture: [PipeWire documentation](https://docs.pipewire.org/),
  [SoundDevice documentation](https://python-sounddevice.readthedocs.io/),
  [PortAudio](https://www.portaudio.com/), [CFFI](https://cffi.readthedocs.io/).
- Alternatives: [PocketSphinx](https://github.com/cmusphinx/pocketsphinx),
  [`whisper.cpp`](https://github.com/ggml-org/whisper.cpp).
