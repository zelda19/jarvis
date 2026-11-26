"""Vosk decoding shared by the diagnostic and the isolated decoder process."""

import json
import sys


def decode(model, rate, pcm, phrases=None):
    import vosk

    vosk.SetLogLevel(-1)
    local_model = vosk.Model(model_path=str(model))
    grammar = (json.dumps([*phrases, "[unk]"]),) if phrases is not None else ()
    recognizer = vosk.KaldiRecognizer(local_model, rate, *grammar)
    recognizer.SetMaxAlternatives(3)
    segments = []
    for offset in range(0, len(pcm), 4000):
        if recognizer.AcceptWaveform(bytes(pcm[offset:offset + 4000])):
            segments.append(json.loads(recognizer.Result()))
    segments.append(json.loads(recognizer.FinalResult()))
    return segments


if __name__ == "__main__":
    model, rate, phrases = sys.argv[1:]
    print(json.dumps(decode(model, int(rate), sys.stdin.buffer.read(), json.loads(phrases))))
