"""One-shot, USB-only PipeWire capture diagnostic."""

import json
import math
import os
import select
import signal
import struct
import subprocess
import sys
import time
from uuid import uuid4

from .speech import audio_lock, is_disabled, is_muted


USB_SOURCE = "alsa_input.usb-Generic_AB13X_USB_Audio_20210926172016-00.mono-fallback"
_RATE = 16_000
_SECONDS = 3
_CAPTURE_TIMEOUT = 6
_GRAPH_TIMEOUT = 2
_CONNECT_TIMEOUT = 1
_CONNECT_INTERVAL = 0.05


class CaptureError(RuntimeError):
    pass


def require_input():
    if is_disabled():
        raise CaptureError("JARVIS is disabled")
    if is_muted():
        raise CaptureError("Voice input disabled: JARVIS is muted.")


def _graph(timeout=_GRAPH_TIMEOUT):
    result = subprocess.run(["pw-dump"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, timeout=timeout, check=True)
    try:
        nodes = json.loads(result.stdout)
    except (ValueError, UnicodeError) as exc:
        raise CaptureError("invalid PipeWire graph") from exc
    if not isinstance(nodes, list) or any(not isinstance(node, dict) for node in nodes):
        raise CaptureError("invalid PipeWire graph")
    return nodes


def _objects(graph, kind):
    return (obj for obj in graph if obj.get("type") == f"PipeWire:Interface:{kind}")


def _props(node):
    return node.get("info", {}).get("props", {})


def _source(graph):
    nodes = [node for node in _objects(graph, "Node")
             if _props(node).get("node.name") == USB_SOURCE
             and _props(node).get("media.class") == "Audio/Source"]
    if len(nodes) != 1:
        raise CaptureError("USB microphone unavailable or ambiguous")
    node = nodes[0]
    serial = _props(node).get("object.serial")
    if type(serial) is not int or serial <= 0:
        raise CaptureError("USB microphone has no usable PipeWire serial")
    return node["id"], serial


def _verify_route(graph, source, stream, *, connecting=False):
    if _source(graph) != source:
        raise CaptureError("USB microphone disconnected or changed")
    nodes = [node["id"] for node in _objects(graph, "Node") if _props(node).get("node.name") == stream]
    if not nodes and connecting:
        return False
    if len(nodes) != 1:
        raise CaptureError("capture stream disappeared")
    incoming = {link["info"]["output-node-id"] for link in _objects(graph, "Link")
                if link["info"]["input-node-id"] == nodes[0]}
    if not incoming and connecting:
        return False
    if incoming != {source[0]}:
        raise CaptureError("capture route is not exclusively the USB microphone")
    return True


def _await_route(child, source, stream):
    deadline = time.monotonic() + _CONNECT_TIMEOUT
    while (remaining := deadline - (started := time.monotonic())) > 0:
        if child.poll() is not None:
            raise CaptureError("capture process exited before linking")
        try:
            graph = _graph(timeout=remaining)
        except subprocess.TimeoutExpired:
            break
        linked = _verify_route(graph, source, stream, connecting=True)
        now = time.monotonic()
        if linked and now < deadline:
            return
        time.sleep(max(0, min(started + _CONNECT_INTERVAL, deadline) - now))
    raise CaptureError("USB connection timed out before recording")


def _discard_pending(pipe):
    # Never count PCM already queued while the stream's route was unknown.
    fd = pipe.fileno()
    deadline = time.monotonic() + _CONNECT_INTERVAL
    while time.monotonic() < deadline:
        try:
            block = os.read(fd, 4096)
        except BlockingIOError:
            return
        if not block:
            raise CaptureError("capture stopped early; USB microphone may have disconnected")
    raise CaptureError("could not discard buffered startup audio")


def _read_pcm(pipe):
    fd = pipe.fileno()
    deadline = time.monotonic() + _CAPTURE_TIMEOUT
    length = 2 * _RATE * _SECONDS
    data = bytearray()
    while len(data) < length:
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not select.select([fd], [], [], remaining)[0]:
            raise CaptureError(f"capture timed out; received {len(data)}/{length} PCM bytes")
        try:
            block = os.read(fd, length - len(data))
        except BlockingIOError:
            continue
        if not block:
            raise CaptureError("capture stopped early; USB microphone may have disconnected")
        data.extend(block)
    return data


def _capture(source, *, prompt=None):
    with audio_lock() as fd:
        if fd is None:
            raise CaptureError("JARVIS audio is busy")
        require_input()
        return _record(source, fd, prompt)


def _record(source, lock_fd, prompt):
    stream = f"jarvis-mic-check-{uuid4().hex}"
    props = json.dumps({"node.name": stream, "node.dont-fallback": True,
                        "node.dont-reconnect": True, "node.dont-move": True})
    command = ["pw-cat", "--record", "--raw", "--target", str(source[1]), "--properties", props,
               "--rate", str(_RATE), "--channels", "1", "--format", "s16", "-"]
    capturing = cancelled = False

    def cancel(_signum, _frame):
        nonlocal cancelled
        already_cancelled = cancelled
        cancelled = True
        if capturing and not already_cancelled:
            raise KeyboardInterrupt

    # Defer Ctrl+C during spawn and reap so the recorder is always owned.
    previous = signal.signal(signal.SIGINT, cancel)
    try:
        with subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, bufsize=0, start_new_session=True,
                              pass_fds=(lock_fd,)) as child:
            try:
                capturing = True
                if cancelled:
                    raise KeyboardInterrupt
                _await_route(child, source, stream)
                os.set_blocking(child.stdout.fileno(), False)
                _discard_pending(child.stdout)
                if prompt is None:
                    print(f"Speak now ({_SECONDS} seconds); Ctrl+C cancels.", flush=True)
                else:
                    prompt(f"Speak now ({_SECONDS} seconds). Ctrl+C cancels.")
                data = _read_pcm(child.stdout)
                _verify_route(_graph(), source, stream)
                if child.poll() is not None:
                    raise CaptureError("capture process exited before verification")
                return data
            finally:
                capturing = False
                try:
                    child.kill()
                except ProcessLookupError:
                    pass
                child.wait()
    finally:
        signal.signal(signal.SIGINT, previous)
        if cancelled:
            raise KeyboardInterrupt


def run():
    try:
        require_input()
        source = _source(_graph())
        print("USB microphone available. Waiting for the USB connection…", flush=True)
        data = _capture(source)
        if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
            raise CaptureError("expected raw PCM, received a WAV stream")
        squares = sum(sample * sample for (sample,) in struct.iter_unpack("<h", data))
        rms = math.sqrt(squares / (len(data) // 2)) / 32768
        print(f"Recorded: {len(data) / (2 * _RATE):.2f} seconds | RMS signal: {100 * rms:.2f}%")
        print("Cleanup: recorder reaped; no audio file saved.")
        return 0
    except KeyboardInterrupt:
        print("jarvis: microphone check cancelled", file=sys.stderr)
        return 130
    except CaptureError as exc:
        print(f"jarvis: microphone check: {exc}", file=sys.stderr)
    except (OSError, subprocess.SubprocessError, AttributeError, KeyError, TypeError):
        print("jarvis: microphone check: PipeWire unavailable or invalid graph", file=sys.stderr)
    return 1
