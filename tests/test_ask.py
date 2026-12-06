import io
import json
import os
import signal
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import call, patch

from jarvis import ask, cli
from jarvis.config import ConfigError, load_settings


def reply(text, *, finish_reason="stop", **message):
    return json.dumps({"choices": [{"finish_reason": finish_reason, "message": {"content": text, **message}}]}).encode()


class AskTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory(dir=Path(__file__).parent)))
        self.state = root / "state"
        self.config = root / "test.toml"
        self.config.write_text("[ask]\nenabled = true\ntimeout_seconds = 2.5\n")
        self.enterContext(patch.dict(os.environ, {"XDG_STATE_HOME": str(self.state)}))
        self.output = self.enterContext(redirect_stdout(io.StringIO()))
        self.errors = self.enterContext(redirect_stderr(io.StringIO()))
        self.transport = self.enterContext(patch.object(ask, "HTTPConnection", autospec=True))
        self.connection = self.transport.return_value
        self.response_context = self.connection.getresponse.return_value
        self.response = self.response_context.__enter__.return_value
        self.response.status = 200
        self.response.read.return_value = reply("Local reply")
        self.dispatch = self.enterContext(patch.object(cli, "_dispatch", return_value=0))
        self.speech = self.enterContext(patch.object(cli, "_speech"))

    def chat(self, *lines, enabled=True):
        config = self.config if enabled else self.config.with_name("missing.toml")
        with patch("builtins.input", side_effect=(*lines, "quit")):
            self.assertEqual(cli.main(["--config", str(config), "chat"]), 0)

    def test_disabled_by_default_never_connects(self):
        self.chat("/ask MixedCase", " TeMp ", enabled=False)
        self.transport.assert_not_called()
        self.assertIn("/ask is disabled", self.output.getvalue())
        self.dispatch.assert_called_once_with("temperature", load_settings(self.config.with_name("missing.toml")))

    def test_payload_is_case_preserving_and_stateless_and_reply_is_only_text(self):
        previous = signal.getsignal(signal.SIGALRM)
        self.response.read.side_effect = [reply("[bold]status[/bold]\x1b[2J\r\nexit\u202e"), reply("Local reply")]
        self.chat("help", "  /AsK  Is MiXeD  Case OK?  ", "/ask Follow-Up", " RaM ")
        self.assertEqual(self.transport.call_args_list, [call("127.0.0.1", 8080, timeout=2.5)] * 2)
        for request, question in zip(self.connection.request.call_args_list, ("Is MiXeD  Case OK?", "Follow-Up")):
            method, path, payload, headers = request.args
            self.assertEqual((method, path, headers), ("POST", "/v1/chat/completions", {"Content-Type": "application/json"}))
            self.assertEqual(json.loads(payload), {
                "messages": [{"role": "user", "content": question}],
                "max_tokens": 256, "stream": False, "cache_prompt": False,
                "chat_template_kwargs": {"enable_thinking": False},
            })
        self.assertEqual(self.connection.close.call_count, 2)
        self.assertEqual(self.response_context.__exit__.call_count, 2)
        self.assertEqual(signal.getitimer(signal.ITIMER_REAL), (0, 0))
        self.assertIs(signal.getsignal(signal.SIGALRM), previous)
        self.assertIn("/ask <question>", self.output.getvalue())
        self.assertIn("[bold]status[/bold]�[2J�\nexit�\nLocal reply", self.output.getvalue())
        self.dispatch.assert_called_once_with("memory", load_settings(self.config))
        self.speech.assert_not_called()
        self.assertFalse(self.state.exists())

    def test_empty_oversized_and_noncommands_do_not_connect(self):
        self.chat("/ask   ", "/ask " + "é" * 2049, "/asking text", "status now")
        self.transport.assert_not_called()
        self.dispatch.assert_not_called()
        self.assertIn("Usage: /ask <question>", self.output.getvalue())
        self.assertIn("question exceeds 4096 UTF-8 bytes", self.errors.getvalue())
        self.assertEqual(self.output.getvalue().count("Unsupported input"), 2)

    def test_question_and_body_limits(self):
        body = reply("Edge")
        self.response.read.side_effect = [body.ljust(65536), body.ljust(65537)]
        self.chat("/ask " + "é" * 2048, "/ask Bigger response")
        self.assertEqual(self.response.read.call_args_list, [call(65537)] * 2)
        self.assertIn("Edge", self.output.getvalue())
        self.assertIn("reply exceeds 65536 bytes", self.errors.getvalue())

    def test_timeout_connection_failure_and_cancel_return_to_chat(self):
        previous = signal.getsignal(signal.SIGALRM)
        self.connection.getresponse.side_effect = [TimeoutError, ConnectionRefusedError, KeyboardInterrupt]
        self.chat("/ask Slow", "/ask Missing", "/ask Cancel", " DiSk ")
        for message in ("local server timed out", "local server unavailable", "/ask cancelled"):
            self.assertIn(message, self.errors.getvalue())
        self.assertEqual(self.connection.close.call_count, 3)
        self.assertEqual(signal.getitimer(signal.ITIMER_REAL), (0, 0))
        self.assertIs(signal.getsignal(signal.SIGALRM), previous)
        self.dispatch.assert_called_once_with("storage", load_settings(self.config))

    def test_total_deadline_expires_despite_header_and_body_progress(self):
        elapsed = 0.0
        deadline = None
        progress = []
        previous = signal.getsignal(signal.SIGALRM)

        def set_timer(which, duration):
            nonlocal deadline
            self.assertEqual(which, signal.ITIMER_REAL)
            deadline = elapsed + duration if duration else None

        def receive(part):
            nonlocal elapsed
            elapsed += 0.5  # Every chunk arrives well inside the socket timeout.
            progress.append(part)
            if deadline is not None and elapsed >= deadline:
                signal.raise_signal(signal.SIGALRM)

        def headers():
            receive("header")
            receive("header")
            return self.response_context

        def body(limit):
            for _ in range(4):
                receive("body")
            return reply("Should not display")

        self.connection.getresponse.side_effect = headers
        self.response.read.side_effect = body
        with patch.object(signal, "setitimer", side_effect=set_timer) as timer:
            self.chat("/ask Drip response", " DiSk ")
        self.assertEqual(progress, ["header"] * 2 + ["body"] * 3)
        self.assertEqual(timer.call_args_list, [call(signal.ITIMER_REAL, 2.5), call(signal.ITIMER_REAL, 0)])
        self.assertIsNone(deadline)
        self.assertIs(signal.getsignal(signal.SIGALRM), previous)
        self.response_context.__exit__.assert_called_once()
        self.connection.close.assert_called_once()
        self.assertIn("local server timed out", self.errors.getvalue())
        self.assertNotIn("Should not display", self.output.getvalue())
        self.dispatch.assert_called_once_with("storage", load_settings(self.config))

    def test_existing_process_alarm_is_not_replaced(self):
        with patch.object(signal, "getitimer", return_value=(10, 0)), \
                patch.object(signal, "setitimer") as timer, patch.object(signal, "signal") as handler:
            self.chat("/ask Busy")
        timer.assert_not_called()
        handler.assert_not_called()
        self.transport.assert_not_called()
        self.assertIn("process alarm is active", self.errors.getvalue())

    def test_non_success_is_not_followed_and_malformed_reply_is_rejected(self):
        self.response.status = 302
        self.chat("/ask Redirect")
        self.connection.request.assert_called_once()
        self.response.read.assert_not_called()
        self.assertIn("HTTP 302", self.errors.getvalue())
        self.response.status = 200
        self.response.read.side_effect = [b"not JSON", b'{"choices":[]}', reply("")]
        self.chat("/ask Invalid", "/ask Missing content", "/ask Empty")
        self.assertEqual(self.errors.getvalue().count("invalid reply"), 2)
        self.assertIn("local server returned no text", self.errors.getvalue())

    def test_reasoning_is_never_displayed_and_empty_final_content_returns_to_chat(self):
        self.response.read.side_effect = [
            reply("", reasoning_content="PRIVATE EMPTY THOUGHT"),
            reply(None, finish_reason="length", reasoning_content="PRIVATE TRUNCATED THOUGHT"),
            reply("Final answer", finish_reason="length", reasoning_content="PRIVATE COMPLETE THOUGHT"),
        ]
        self.chat("/ask Empty", "/ask Truncated", "/ask Next", " TeMp ")
        errors = self.errors.getvalue()
        output = self.output.getvalue()
        self.assertIn("returned reasoning but no final answer", errors)
        self.assertIn("reached the token limit without a final answer", errors)
        self.assertIn("Final answer", output)
        self.assertNotIn("PRIVATE", output + errors)
        self.dispatch.assert_called_once_with("temperature", load_settings(self.config))
        self.speech.assert_not_called()

    def test_config_validation(self):
        self.assertEqual(load_settings(self.config.with_name("missing.toml")).ask_timeout_seconds, 30.0)
        for content in (
            "ask = true", "[ask]\nendpoint = 'other'", "[ask]\nenabled = 1",
            *("[ask]\ntimeout_seconds = " + value for value in ("true", "'2'", "0", "-1", "inf", "nan", "301")),
        ):
            with self.subTest(content=content):
                self.config.write_text(content)
                with self.assertRaisesRegex(ConfigError, "ask"):
                    load_settings(self.config)
