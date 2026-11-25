# Offline speech recognition compatibility assessment

**Status: accepted as research only.** Offline recognition (including the
former Phase 5 push-to-talk proposal) and the Phase 6 wake word are on
indefinite hold, not completed, because the
built-in microphone performs poorly. [Interactive `jarvis chat`](06-plan.md#v02-phase-5-interactive-jarvis-chat)
is typed-only and requires no microphone, recognizer, or new speech model.
The USB microphone observations below do not change that scope. Gmail and
other external integrations remain postponed.

## Stage 1: User-observed source identification

| USB microphone state | User observation |
|---|---|
| Connected | `alsa_input.usb-Generic_AB13X_USB_Audio_20210926172016-00.mono-fallback` appeared at index `19185`. |
| Disconnected | The source disappeared. |
| Reconnected | The identical source name reappeared at index `19965`. |

This identifies the source by name across the reported reconnect; the index
changed and is not a persistent identifier. The observations establish source
visibility only, not capture, audio quality, or recognition.

## Stage 2: Proposed recognizer metadata preflight

**Research only; no recognizer or dependency selected.** The proposed read-only
check is for regular (not free-threaded) CPython 3.14 on Linux x86-64. Use
current publisher or package-index metadata to check the Vosk wheel tags,
Python constraints, and bundled native library requirements. Trace declared
direct and transitive dependencies using release metadata and applicable
environment markers; check Python and platform compatibility for each, and
note native/runtime requirements that wheel tags alone cannot establish.
Keep this separate from capture-backend evaluation.

**Result: unknown.** No current authoritative metadata was verified in this
pass. Vosk wheel eligibility, native library compatibility, and the dependency
chain for this target are all unverified; the upstream links below are leads,
not current findings. No packages or models were downloaded or installed, and
no imports, device probes, capture, or recognition tests were run. Even a
positive metadata result would not prove that Vosk loads or recognizes speech
on the target.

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

## Evidence limits and source leads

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
