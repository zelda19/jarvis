"""Local recognition diagnostic: report an intent but never dispatch it."""

import json
import os
import resource
import subprocess
import sys
import time
from pathlib import Path

from . import mic
from .voice_decode import decode


def _normalize(text):
    return " ".join(text.casefold().replace("'", "").replace("’", "").split())


def _match(segments, aliases, *, grammar=False):
    lookup = {}
    for phrase, intent in aliases.items():
        lookup.setdefault(_normalize(phrase), set()).add(intent)
    utterances = [[text for alt in result.get("alternatives", [])
                   if (text := alt["text"].strip())] for result in segments]
    utterances = [texts for texts in utterances if texts]
    transcript = " ".join(texts[0] for texts in utterances)
    if len(utterances) != 1:
        return transcript, None
    if grammar and any("[unk]" in text.casefold().split() for text in utterances[0]):
        return transcript, None
    top = lookup.get(_normalize(transcript), set())
    possible = set().union(*(lookup.get(_normalize(text), set()) for text in utterances[0]))
    return transcript, next(iter(top)) if len(top) == 1 and top == possible else None


def _pcm(prompt=None):
    source = mic._source(mic._graph())
    if prompt is None:
        print("USB microphone available. Waiting for the USB connection…", flush=True)
        pcm = mic._capture(source)
    else:
        prompt("Waiting for the USB microphone…")
        pcm = mic._capture(source, prompt=prompt)
    if pcm[:4] == b"RIFF" and pcm[8:12] == b"WAVE":
        raise mic.CaptureError("expected raw PCM, received a WAV stream")
    return pcm


def recognize(settings, prompt):
    """Return an escaped preview and a report intent, without dispatching."""
    from .cli import _SYSTEM_LOOKUP

    python, model = settings.vosk_python, settings.vosk_model
    try:
        mic.require_input()
        if python is None or model is None:
            raise mic.CaptureError("configure [voice_input] to use the microphone")
        if not python.is_file() or not os.access(python, os.X_OK) or not model.is_dir():
            raise mic.CaptureError("configured Vosk interpreter or model is unavailable")
        pcm = _pcm(prompt)
        mic.require_input()
        prompt("Recognizing speech…")
        worker = Path(__file__).with_name("voice_decode.py").absolute()
        result = subprocess.run(
            [str(python), "-I", "-B", str(worker), str(model), str(mic._RATE), json.dumps(list(_SYSTEM_LOOKUP))],
            input=pcm, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=15, check=True,
        )
        transcript, intent = _match(json.loads(result.stdout), _SYSTEM_LOOKUP, grammar=True)
        return "Heard: " + json.dumps(transcript, ensure_ascii=True), intent
    except KeyboardInterrupt:
        return "Voice input cancelled", None
    except mic.CaptureError as exc:
        return str(exc), None
    except (OSError, subprocess.SubprocessError, ValueError, AttributeError, KeyError, TypeError):
        return "Voice input unavailable (capture or decoder failed)", None


def run(model, aliases, *, grammar=False):
    try:
        mic.require_input()
        if not model.is_dir():
            raise mic.CaptureError("local Vosk model directory not found")
        import vosk

        pcm = _pcm()
        started = time.perf_counter()
        segments = decode(model.absolute(), mic._RATE, pcm, list(aliases) if grammar else None)
        transcript, intent = _match(segments, aliases, grammar=grammar)
        latency = (time.perf_counter() - started) * 1000
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        print(f"Transcript: {json.dumps(transcript, ensure_ascii=True)}")
        print(f"Matched intent: {intent or 'none (rejected)'}")
        print(f"Recognition (including model load): {latency:.1f} ms | Process peak RSS: {rss} KiB")
        return 0 if intent else 2
    except KeyboardInterrupt:
        print("jarvis: voice check cancelled", file=sys.stderr)
        return 130
    except (mic.CaptureError, ImportError, OSError, RuntimeError, subprocess.SubprocessError,
            KeyError, TypeError, ValueError) as exc:
        print(f"jarvis: voice check: {exc}", file=sys.stderr)
        return 1
