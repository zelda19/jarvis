import io
import json
import os
import sys
import unittest
from contextlib import redirect_stdout
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from jarvis import cli, mic, speech, voice_check
from jarvis.config import Settings, load_settings


def result(*phrases):
    return {"alternatives": [{"text": phrase} for phrase in phrases]}


class VoiceCheckTests(unittest.TestCase):
    def test_all_eight_queries_display_without_dispatch(self):
        phrases = {
            "show system status": "status",
            "how healthy is my system": "health",
            "give me a briefing": "briefing",
            "whats my battery percentage": "battery",
            "whats the cpu temperature": "temperature",
            "how much memory am i using": "memory",
            "how much storage is free": "storage",
            "what time is it": "time",
        }
        with TemporaryDirectory(dir=Path(__file__).parent) as model:
            for (phrase, intent), grammar in product(phrases.items(), (False, True)):
                with self.subTest(intent=intent, grammar=grammar):
                    recognizer = Mock()
                    recognizer.AcceptWaveform.return_value = False
                    recognizer.FinalResult.return_value = json.dumps(result(phrase))
                    vosk = SimpleNamespace(SetLogLevel=Mock(), Model=Mock(),
                                           KaldiRecognizer=Mock(return_value=recognizer))
                    with patch.dict(sys.modules, {"vosk": vosk}), patch.object(mic, "is_disabled", return_value=False), \
                            patch.object(mic, "_graph", return_value=[]), patch.object(mic, "_source", return_value=(4, 12)), \
                            patch.object(mic, "_capture", return_value=bytes(96000)) as capture, \
                            patch.object(cli, "_dispatch") as dispatch, redirect_stdout(io.StringIO()) as out:
                        args = ["voice-check", "--model", model]
                        self.assertEqual(cli.main(args + (["--grammar"] if grammar else [])), 0)
                    decoder_args = vosk.KaldiRecognizer.call_args.args
                    self.assertEqual(decoder_args[:2], (vosk.Model.return_value, 16000))
                    if grammar:
                        expected = {alias for alias, value in cli._CHAT_LOOKUP.items() if value in phrases.values()}
                        self.assertEqual(set(json.loads(decoder_args[2])), expected | {"[unk]"})
                    else:
                        self.assertEqual(len(decoder_args), 2)
                    dispatch.assert_not_called()
                    capture.assert_called_once_with((4, 12))
                    self.assertIn(f'Transcript: "{phrase}"', out.getvalue())
                    self.assertIn(f"Matched intent: {intent}", out.getvalue())
                    self.assertIn("Process peak RSS:", out.getvalue())

    def test_reject_silence_unrelated_and_ambiguous(self):
        aliases = {key: value for key, value in cli._CHAT_LOOKUP.items() if value not in {"help", "exit"}}
        for segments, grammar in product((
            [result("")], [result("tell me a story")], [result("status and battery")],
            [result("status", "battery")], [result("status"), result("battery")], [result("quit")],
        ), (False, True)):
            with self.subTest(segments=segments, grammar=grammar):
                self.assertIsNone(voice_check._match(segments, aliases, grammar=grammar)[1])

    def test_grammar_rejects_unknown_tokens_in_top_or_alternate_transcript(self):
        for phrases in (("[unk]", "time"), ("time [unk]",), ("time", "[unk]")):
            with self.subTest(phrases=phrases):
                self.assertIsNone(voice_check._match([result(*phrases)], {"time": "time"}, grammar=True)[1])

    def test_interactive_decoder_uses_configured_runtime_and_reaped_capture(self):
        with TemporaryDirectory(dir=Path(__file__).parent) as directory:
            base = Path(directory).absolute()
            config = base / "config.toml"
            config.write_text('[voice_input]\npython = "venv/bin/python"\nmodel = "model"\n')
            settings = load_settings(config)
            self.assertEqual(settings.vosk_python, base / "venv/bin/python")
            self.assertEqual(settings.vosk_model, base / "model")
            settings.vosk_model.mkdir()
            pcm = bytes(96000)
            events = []

            def capture(prompt):
                events.append("recorder reaped")
                return pcm

            def decode(argv, **kwargs):
                self.assertEqual(events, ["recorder reaped"])
                self.assertEqual(argv[0], str(settings.vosk_python))
                self.assertEqual(argv[-3:-1], [str(settings.vosk_model), "16000"])
                self.assertEqual(set(json.loads(argv[-1])), cli._SYSTEM_LOOKUP.keys())
                self.assertEqual(kwargs["input"], pcm)
                self.assertEqual(kwargs["timeout"], 15)
                return SimpleNamespace(stdout=json.dumps([result("show system status")]))

            with patch.object(mic, "is_disabled", return_value=False), \
                    patch.object(Path, "is_file", return_value=True), patch.object(voice_check.os, "access", return_value=True), \
                    patch.object(voice_check, "_pcm", side_effect=capture), \
                    patch.object(voice_check.subprocess, "run", side_effect=decode):
                self.assertEqual(voice_check.recognize(settings, Mock()), ('Heard: "show system status"', "status"))

    def test_chat_previews_before_confirming_and_never_dispatches_on_cancel(self):
        for confirmed in (False, True):
            with self.subTest(confirmed=confirmed), redirect_stdout(io.StringIO()) as out, \
                    patch("sys.stdin.isatty", return_value=True), patch("builtins.input", side_effect=["/voice", "exit"]), \
                    patch.object(cli, "is_disabled", return_value=False), \
                    patch.object(voice_check, "recognize", return_value=('Heard: "battery"', "battery")), \
                    patch.object(cli, "_dispatch", return_value=0) as dispatch:
                def confirm():
                    self.assertIn('Heard: "battery"', out.getvalue())
                    self.assertIn("Matched: battery", out.getvalue())
                    dispatch.assert_not_called()
                    return confirmed

                with patch.object(cli, "_confirm_voice", side_effect=confirm):
                    self.assertEqual(cli._chat(Settings()), 0)
                self.assertEqual(dispatch.call_count, int(confirmed))
                if confirmed:
                    self.assertEqual(dispatch.call_args.args[0], "battery")

    def test_muted_chat_blocks_voice_keeps_typed_commands_and_restores_audio(self):
        with TemporaryDirectory(dir=Path(__file__).parent) as state, \
                patch.dict(os.environ, {"XDG_STATE_HOME": state}), redirect_stdout(io.StringIO()) as out, \
                patch("sys.stdin.isatty", return_value=True), \
                patch("builtins.input", side_effect=["/voice", "status", "exit"]), \
                patch.object(voice_check, "_pcm") as pcm, patch.object(cli, "_confirm_voice") as confirm, \
                patch.object(cli, "_dispatch", return_value=0) as dispatch, \
                patch.object(speech.voice, "speak") as playback:
            speech.set_muted(True)
            settings = Settings(voice_enabled=True)
            self.assertEqual(cli._chat(settings), 0)
            self.assertIn("Voice input disabled: JARVIS is muted.", out.getvalue().splitlines())
            pcm.assert_not_called()
            confirm.assert_not_called()
            dispatch.assert_called_once_with("status", settings)
            playback.assert_not_called()
            speech.set_muted(False)
            self.assertEqual(speech.speak("report", settings), None)
            playback.assert_called_once()
