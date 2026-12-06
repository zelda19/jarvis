import unittest
from unittest.mock import patch

from jarvis import cli
from test_note import NoteFixture


class RoutingTests(NoteFixture, unittest.TestCase):
    def enable(self):
        with self.config.open("a") as config:
            config.write("routing_enabled = true\n")

    def test_exact_aliases_and_slash_commands_bypass_router(self):
        self.enable()
        with patch.object(cli, "_route_report") as route, patch.object(cli, "_dispatch", return_value=0) as dispatch:
            self.chat(" RAM ", "/ask Hi", "/note", "/recall", "/remember", "/unknown")
        route.assert_not_called()
        dispatch.assert_called_once()
        self.assertEqual(dispatch.call_args.args[0], "memory")
        self.request.assert_called_once()

    def test_model_intent_requires_confirmation_and_dispatches_text_only(self):
        self.enable()
        with patch("jarvis.ask.ask", return_value="battery") as ask, \
                patch.object(cli, "_confirm_voice", side_effect=[False, True]), \
                patch.object(cli, "_dispatch", return_value=0) as dispatch:
            self.chat("Could you check my battery charge?", "Could you check my battery charge?")
        self.assertEqual(ask.call_count, 2)
        self.assertIn("Could you check my battery charge?", ask.call_args.args[0])
        dispatch.assert_called_once()
        intent, settings = dispatch.call_args.args
        self.assertEqual(intent, "battery")
        self.assertFalse(settings.voice_enabled)
        self.assertIn("Report cancelled.", self.output.getvalue())

    def test_rejects_unknown_and_malformed_model_output(self):
        self.enable()
        labels = ["unknown", "battery; time", "BATTERY", "/remember", "exit", "```time```", "RAM"]
        with patch("jarvis.ask.ask", side_effect=labels), patch.object(cli, "_confirm_voice") as confirm, \
                patch.object(cli, "_dispatch") as dispatch:
            self.chat(*["What can you do?"] * len(labels))
        confirm.assert_not_called()
        dispatch.assert_not_called()
        self.assertEqual(self.output.getvalue().count("No supported report matched"), len(labels))

    def test_default_off_and_redirected_input_never_infer(self):
        with patch("jarvis.ask.ask") as ask:
            self.chat("Is my laptop warm?")
            self.enable()
            self.stdout_tty.return_value = False
            self.chat("Is my laptop warm?")
        ask.assert_not_called()

    def test_timeout_does_not_dispatch_or_end_chat(self):
        from jarvis.ask import AskError

        self.enable()
        with patch("jarvis.ask.ask", side_effect=AskError("local server timed out")), \
                patch.object(cli, "_dispatch", return_value=0) as dispatch:
            self.chat("Could you check my battery charge?", "time")
        dispatch.assert_called_once()
        self.assertEqual(dispatch.call_args.args[0], "time")
        self.assertIn("intent routing: local server timed out", self.errors.getvalue())
