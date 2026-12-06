import io
import json
import os
import sys
import termios
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, call, patch

from jarvis import ask, cli, note
from jarvis.config import ConfigError, load_settings


class NoteFixture:
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory(dir=Path(__file__).resolve().parent)))
        self.notes = self.root / "fixtures"
        self.notes.mkdir()
        self.context = self.notes / "Context.md"
        self.context.write_text("Synthetic café.\n", encoding="utf-8")
        self.config = self.root / "test.toml"
        self.config.write_text("[ask]\nenabled = true\n")
        self.state = self.root / "state"
        self.enterContext(patch.dict(os.environ, {"XDG_STATE_HOME": str(self.state)}))
        self.enterContext(patch.object(note, "NOTE_ROOT", self.notes))
        self.output = self.enterContext(redirect_stdout(io.StringIO()))
        self.errors = self.enterContext(redirect_stderr(io.StringIO()))
        self.stdin = Mock()
        self.stdin.fileno.return_value = 42
        self.stdin.isatty.return_value = True
        self.enterContext(patch.object(sys, "stdin", self.stdin))
        self.stdout_tty = self.enterContext(patch.object(self.output, "isatty", return_value=True))
        self.foreground = self.enterContext(patch.object(os, "tcgetpgrp", return_value=os.getpgrp()))
        self.transport = self.enterContext(patch.object(ask, "HTTPConnection", autospec=True))
        self.http = self.transport.return_value.request
        self.request = Mock()
        self.tokens = [42]
        response = self.transport.return_value.getresponse.return_value.__enter__.return_value
        response.status = 200

        def server_reply(limit):
            method, path, body, headers = self.http.call_args.args
            if path == "/apply-template":
                message = json.loads(body)["messages"][0]["content"]
                return json.dumps({"prompt": self.render(message)}).encode()
            if path == "/tokenize":
                return json.dumps({"tokens": self.tokens}).encode()
            self.assertEqual(path, "/v1/chat/completions")
            self.request(method, path, body, headers)
            return b'{"choices":[{"message":{"content":"Final answer"}}]}'

        response.read.side_effect = server_reply

    @staticmethod
    def render(message):
        return f"<|im_start|>user\n{message}<|im_end|>\n<|im_start|>assistant\n"

    def chat(self, *lines, enabled=True):
        config = self.config if enabled else self.root / "missing.toml"
        with patch("builtins.input", side_effect=(*lines, "quit")):
            self.assertEqual(cli.main(["--config", str(config), "chat"]), 0)


class NoteTests(NoteFixture, unittest.TestCase):
    def test_exact_paths_and_same_named_notes(self):
        for folder, text in (("conversation", "Blue"), ("journal", "Red")):
            directory = self.notes / folder
            directory.mkdir()
            (directory / "Example.md").write_text(text)
            self.assertEqual(note.read_note(f"{folder}/Example.md"), text)
        for invalid in ("Example.md", "context.md", "./Context.md", "../Context.md",
                        "/Context.md", "conversation//Example.md", "conversation/../Context.md",
                        "conversation\\Example.md", "Context.md ", "Context.md/"):
            with self.subTest(path=invalid), self.assertRaises(note.NoteError):
                note.read_note(invalid)
        self.chat("/note Context.md ")
        self.transport.assert_not_called()

    def test_links_and_nonregular_fixtures_are_rejected(self):
        outside = self.root / "outside"
        outside.mkdir()
        target = outside / "Other.md"
        target.write_text("Must not read")
        (self.notes / "Alias.md").symlink_to(target)
        (self.notes / "alias").symlink_to(outside)
        (self.notes / "Directory.md").mkdir()
        os.link(target, self.notes / "Hard.md")
        for path in ("Alias.md", "alias/Other.md", "Directory.md", "Hard.md"):
            with self.subTest(path=path), self.assertRaises(note.NoteError):
                note.read_note(path)
        for name, root in (("missing", self.root / "missing"), ("linked", self.root / "alias")):
            if name == "linked":
                root.symlink_to(self.notes)
            with patch.object(note, "NOTE_ROOT", root), self.assertRaises(note.NoteError):
                note.read_note("Context.md")
        with patch.object(note, "NOTE_ROOT", self.notes / "alias" / "nested"), self.assertRaises(note.NoteError):
            note.read_note("Other.md")

    def test_malformed_unsafe_and_oversize_data_never_submit(self):
        for data in (b"\xff", b"# unsafe\x1b", b"\n", b"x" * 8193):
            self.context.write_bytes(data)
            self.chat("/note Context.md")
        self.context.write_text("é" * 4000, encoding="utf-8")
        self.chat("/note Context.md", "é" * 100)
        self.chat("/note Context.md", "unsafe\x1b")
        self.assertNotIn("Exact message", self.output.getvalue())
        self.assertIn("complete message exceeds 8192 UTF-8 bytes", self.errors.getvalue())
        self.transport.assert_not_called()

    def test_requires_opt_in_and_foreground_terminal_before_reading(self):
        with patch.object(note, "read_note") as read:
            self.chat("/note Context.md", enabled=False)
            self.stdin.isatty.return_value = False
            self.chat("/note Context.md")
            self.stdin.isatty.return_value = True
            self.stdout_tty.return_value = False
            self.chat("/note Context.md")
            self.stdout_tty.return_value = True
            self.foreground.return_value = -1
            self.chat("/note Context.md")
        read.assert_not_called()
        self.transport.assert_not_called()

    def test_authorizes_only_the_flushed_snapshot_once(self):
        flushed = []

        def authorize(fd):
            self.assertEqual(fd, 42)
            self.assertIn("Press uppercase Y", flushed[-1])
            self.transport.assert_not_called()
            self.context.write_text("Changed after preview")
            return True

        with patch.object(self.output, "flush", side_effect=lambda: flushed.append(self.output.getvalue())), \
                patch.object(cli, "_confirm_note", side_effect=authorize), patch.object(cli, "_speech") as speech:
            self.chat("help", "/NoTe Context.md", "What Does It Say?")
        self.request.assert_called_once()
        payload = json.loads(self.request.call_args.args[2])
        preview = next(line for line in flushed[-1].splitlines() if line.startswith("Exact message"))
        message = json.loads(preview.split(": ", 1)[1])
        self.assertEqual(payload["messages"], [{"role": "user", "content": message}])
        self.assertEqual([(request.args[1], json.loads(request.args[2])) for request in self.http.call_args_list], [
            ("/apply-template", payload),
            ("/tokenize", {"content": self.render(message), "add_special": True, "parse_special": True}),
            ("/v1/chat/completions", payload),
        ])
        self.assertEqual(payload["chat_template_kwargs"], {"enable_thinking": False})
        self.assertEqual(payload["max_tokens"], 256)
        self.assertIn("Source: Context.md\nQuestion: What Does It Say?", message)
        self.assertTrue(message.endswith("Synthetic café.\n"))
        self.assertIn("Source: Context.md\nFinal answer\n", self.output.getvalue())
        speech.assert_not_called()
        self.assertFalse(self.state.exists())

    def test_no_submit_on_cancellation_eof_or_master_disable(self):
        for confirmation in (False, KeyboardInterrupt):
            with patch.object(cli, "_confirm_note", side_effect=[confirmation]):
                self.chat("/note Context.md", "Question")
        self.chat("/note Context.md", EOFError)

        def disable(fd):
            self.assertEqual(cli.main(["disable"]), 0)
            return True

        with patch.object(cli, "_confirm_note", side_effect=disable):
            self.chat("/note Context.md", "Question")
        self.transport.assert_not_called()
        self.assertIn("jarvis enable", self.errors.getvalue())

    def test_confirmation_discards_queued_input_and_restores_terminal(self):
        for fresh, accepted in ((b"Y", True), (b"", False), (b"\x1b", False), (KeyboardInterrupt, None)):
            queued = [b"Y"]

            def flush(fd, mode):
                self.assertEqual((fd, mode), (42, termios.TCSAFLUSH))
                queued.clear()

            def read(fd, count):
                self.assertEqual((fd, count), (42, 1))
                self.assertFalse(queued)
                if fresh is KeyboardInterrupt:
                    raise KeyboardInterrupt
                return fresh

            with self.subTest(fresh=fresh), patch("termios.tcgetattr", return_value=["original"]), \
                    patch("tty.setcbreak", side_effect=flush) as start, patch("termios.tcsetattr") as restore, \
                    patch.object(os, "read", side_effect=read):
                if accepted is None:
                    with self.assertRaises(KeyboardInterrupt):
                        cli._confirm_note(42)
                else:
                    self.assertIs(cli._confirm_note(42), accepted)
                start.assert_called_once_with(42, termios.TCSAFLUSH)
                self.assertEqual(restore.call_args_list, [call(42, termios.TCSAFLUSH, ["original"])])

    def recall_fixtures(self):
        conversation = self.notes / "conversation" / "Example.md"
        journal = self.notes / "journal" / "Example.md"
        conversation.parent.mkdir()
        journal.parent.mkdir()
        conversation.write_text("Rin, Rin suggested a blue flag at the observatory on Straße.", encoding="utf-8")
        journal.write_text("The observatory used a red flag on rehearsal day.")
        return conversation, journal

    def test_recall_matches_rin_and_rehearsal_case_insensitively(self):
        self.recall_fixtures()
        with patch.object(cli, "_confirm_note", return_value=True) as confirm:
            self.chat("/ReCaLl What did RIN suggest?", "/recall What happened at REHEARSAL?",
                      "/recall What happened on STRASSE?", "/recall Rin blue rehearsal")
        sources = ("conversation/Example.md", "journal/Example.md", "conversation/Example.md",
                   "conversation/Example.md")
        for request, source in zip(self.request.call_args_list, sources, strict=True):
            message = json.loads(request.args[2])["messages"][0]["content"]
            self.assertTrue(message.startswith(f"Source: {source}\n"))
        self.assertEqual(confirm.call_count, 4)
        self.assertIn("Source: journal/Example.md\nFinal answer", self.output.getvalue())

    def test_recall_ties_repetition_and_no_hits_do_not_preview_or_submit(self):
        self.recall_fixtures()
        (self.notes / "Other.md").write_text("Koala")
        with patch.object(cli, "_confirm_note") as confirm:
            self.chat("/recall What about the flag?", "/recall Rin Rin RIN rehearsal",
                      "/recall rinning rehearsals", "/recall Koala", "/recall What was on the?")
        self.assertEqual(self.errors.getvalue().count("refine your question"), 2)
        self.assertEqual(self.errors.getvalue().count("no matching synthetic note"), 3)
        self.assertNotIn("Exact message", self.output.getvalue())
        confirm.assert_not_called()
        self.transport.assert_not_called()

    def test_recall_fails_closed_on_missing_or_unsafe_candidate(self):
        with patch.object(cli, "_confirm_note") as confirm:
            self.chat("/recall Synthetic")
            (self.notes / "conversation").mkdir()
            (self.notes / "conversation" / "Example.md").symlink_to(self.context)
            self.chat("/recall Synthetic")
        self.assertIn("fixture unavailable or unsafe", self.errors.getvalue())
        self.assertIn("fixture must be a regular file", self.errors.getvalue())
        confirm.assert_not_called()
        self.transport.assert_not_called()

    def test_recall_cancel_and_combined_budget_do_not_submit(self):
        conversation, _ = self.recall_fixtures()
        with patch.object(cli, "_confirm_note", return_value=False) as confirm:
            self.chat("/recall Rin")
            conversation.write_text("Rin " + "é" * 4000, encoding="utf-8")
            self.chat("/recall Rin " + "é" * 100)
        confirm.assert_called_once_with(42)
        self.assertIn("/recall cancelled", self.output.getvalue())
        self.assertIn("complete message exceeds 8192 UTF-8 bytes", self.errors.getvalue())
        self.transport.assert_not_called()

    def test_recall_snapshot_survives_file_change_and_ask_stays_stateless(self):
        conversation, _ = self.recall_fixtures()
        flushed = []

        def authorize(fd):
            self.assertIn("Press uppercase Y", flushed[-1])
            self.transport.assert_not_called()
            conversation.write_text("Changed after preview")
            return True

        with patch.object(self.output, "flush", side_effect=lambda: flushed.append(self.output.getvalue())), \
                patch.object(cli, "_confirm_note", side_effect=authorize), \
                patch.object(note, "read_note", wraps=note.read_note) as read:
            self.chat("help", "/recall What did RiN suggest?", "/ask Follow-Up")
        self.assertEqual(read.call_args_list, [
            call("Context.md"), call("conversation/Example.md"), call("journal/Example.md"),
        ])
        recall, follow_up = (json.loads(request.args[2])["messages"] for request in self.request.call_args_list)
        preview = next(line for line in flushed[-1].splitlines() if line.startswith("Exact message"))
        message = json.loads(preview.split(": ", 1)[1])
        self.assertEqual(recall, [{"role": "user", "content": message}])
        self.assertIn("Question: What did RiN suggest?", message)
        self.assertIn("suggested a blue flag", message)
        self.assertNotIn("Changed after preview", message)
        self.assertEqual(follow_up, [{"role": "user", "content": "Follow-Up"}])
        self.assertIn("Source: conversation/Example.md\nFinal answer", self.output.getvalue())
        self.assertFalse(self.state.exists())

    def test_recall_does_not_read_when_disabled_or_redirected(self):
        with patch.object(note, "read_note") as read:
            self.chat("/recall Rin", enabled=False)
            self.stdin.isatty.return_value = False
            self.chat("/recall Rin")
        read.assert_not_called()
        self.transport.assert_not_called()


class MemoryTests(NoteFixture, unittest.TestCase):
    def memory_config(self, *paths, enabled=True, root=None):
        self.config.write_text(
            "[ask]\nenabled = true\n[memory]\n"
            f"enabled = {str(enabled).lower()}\nroot = {json.dumps(str(root or self.notes))}\n"
            f"recall_paths = {json.dumps(paths)}\n"
        )

    def test_config_is_strict_and_lexical_only(self):
        with patch.dict(os.environ, {"HOME": str(self.root)}), \
                patch.object(os, "open", side_effect=AssertionError("unexpected descriptor open")) as opened:
            self.memory_config("Café Notes/First Note.md", root="~/Not made")
            settings = load_settings(self.config)
            self.assertEqual(settings.memory_root, self.root / "Not made")
            self.assertEqual(settings.memory_recall_paths, ("Café Notes/First Note.md",))
            self.chat("help", "/ask Independent")
            opened.assert_not_called()
            self.chat("/recall What?", enabled=False)
            opened.assert_not_called()
            self.chat("/recall")
            opened.assert_not_called()
        self.request.assert_called_once()
        self.assertEqual(json.loads(self.request.call_args.args[2])["messages"],
                         [{"role": "user", "content": "Independent"}])

    def test_invalid_settings_and_noncanonical_paths(self):
        invalid = [
            "memory = true", "[memory]\nenabled = 1", "[memory]\nunknown = true",
            "[memory]\nenabled = true", "[memory]\nroot = 1", "[memory]\nrecall_paths = 'A.md'",
            "[memory]\nrecall_paths = [1]", "[memory]\nrecall_paths = ['A.md', 'A.md']",
            "[memory]\nrecall_paths = " + json.dumps([f"N{i}.md" for i in range(33)]),
        ]
        invalid += ["[memory]\nroot = " + json.dumps(root) for root in
                    ("relative", "~someone/notes", "/", "//notes", "/notes/", "/a//b",
                     "/a/./b", "/a/../b", "~/a/../b", "/a/\u202eb", "/a/ b")]
        invalid += ["[memory]\nrecall_paths = " + json.dumps([path]) for path in
                    ("/A.md", "../A.md", "./A.md", "Dir//A.md", "Dir/../A.md", "Dir\\A.md",
                     "A.md ", "A.txt", "A\u202e.md", "Dir/\tA.md")]
        for content in invalid:
            with self.subTest(content=content):
                self.config.write_text(content)
                with self.assertRaisesRegex(ConfigError, "memory"):
                    load_settings(self.config)

    def test_disabled_uses_fixtures_even_with_a_registered_root(self):
        self.memory_config("Unknown.md", enabled=False, root=self.root / "Absent")
        for directory in ("conversation", "journal"):
            (self.notes / directory).mkdir()
            (self.notes / directory / "Example.md").write_text(directory)
        with patch.object(cli, "_confirm_note", return_value=True):
            self.chat("/note Context.md", "Question", "/recall café")
        self.assertEqual(self.request.call_count, 2)
        for request in self.request.call_args_list:
            self.assertIn("Synthetic café.", json.loads(request.args[2])["messages"][0]["content"])

    def test_enabled_note_and_recall_use_exact_snapshots_and_preserve_tree(self):
        path = "Café Notes/First Note.md"
        source = self.notes / path
        source.parent.mkdir()
        source.write_text("Astronomy: a synthetic observation.", encoding="utf-8")
        self.memory_config(path)

        def contents():
            return {p.relative_to(self.notes): p.read_bytes() if p.is_file() else None
                    for p in self.notes.rglob("*")}

        before = contents()
        flushed = []

        def authorize(fd):
            self.assertEqual(fd, 42)
            self.assertIn("Press uppercase Y", flushed[-1])
            self.assertEqual(self.request.call_count, authorize.call_count)
            authorize.call_count += 1
            return True

        authorize.call_count = 0
        with patch.object(note, "read_note", wraps=note.read_note) as read, \
                patch.object(self.output, "flush", side_effect=lambda: flushed.append(self.output.getvalue())), \
                patch.object(cli, "_confirm_note", side_effect=authorize):
            self.chat(f"/note {path}", "What Was Recorded?", "/recall Astronomy", "/ask Fresh")
        self.assertEqual(read.call_args_list, [call(path, root=self.notes),
                                              call(path, root=self.notes, remaining=131072)])
        previews = [json.loads(line.split(": ", 1)[1]) for line in flushed[-1].splitlines()
                    if line.startswith("Exact message")]
        self.assertEqual(previews, [note.note_message(path, source.read_text(encoding="utf-8"), question)
                                   for question in ("What Was Recorded?", "Astronomy")])
        self.assertEqual([json.loads(request.args[2])["messages"] for request in self.request.call_args_list],
                         [[{"role": "user", "content": content}] for content in [*previews, "Fresh"]])
        self.assertEqual(self.output.getvalue().count(f"Source: {path}\nFinal answer"), 2)
        self.assertEqual(contents(), before)
        self.assertFalse(self.state.exists())

    def test_recall_does_not_mix_fallback_or_submit_partial_rank(self):
        self.memory_config()
        with patch.object(note, "read_note", wraps=note.read_note) as read, patch.object(cli, "_confirm_note") as confirm:
            self.chat("/recall café")
            read.assert_not_called()
            self.memory_config("Context.md", "Missing.md")
            self.chat("/recall café")
            remaining = 131072 - len(self.context.read_bytes())
            self.assertEqual(read.call_args_list, [call("Context.md", root=self.notes, remaining=131072),
                                                  call("Missing.md", root=self.notes, remaining=remaining)])
            self.memory_config(root=self.root / "Absent")
            self.chat("/note Context.md")
        confirm.assert_not_called()
        self.transport.assert_not_called()

    def test_rejects_links_nonregular_and_bad_paths_without_reading(self):
        outside = self.root / "outside"
        outside.mkdir()
        target = outside / "Target.md"
        target.write_text("not memory")
        (self.notes / "Alias.md").symlink_to(target)
        (self.notes / "Alias").symlink_to(outside)
        (self.notes / "Directory.md").mkdir()
        os.link(target, self.notes / "Hard.md")
        linked = self.root / "Linked"
        linked.symlink_to(self.notes)
        with patch.object(os, "fdopen") as read:
            self.memory_config()
            for path in ("Alias.md", "Alias/Target.md", "Directory.md", "Hard.md", "../outside/Target.md",
                         str(target), "./Context.md", " Context.md", "Context.md ", "Dir//Context.md", "A\u202e.md"):
                self.chat(f"/note {path}")
            self.chat("/note\tContext.md")
            self.memory_config(root=linked)
            self.chat("/note Context.md")
            self.memory_config(root=self.notes / "Alias" / "child")
            self.chat("/note Target.md")
        read.assert_not_called()
        self.transport.assert_not_called()

    def test_candidate_count_and_file_cap(self):
        paths = [f"Note{i}.md" for i in range(32)]
        for path in paths[:-1]:
            (self.notes / path).write_bytes(b"x" * 3900)
        (self.notes / paths[-1]).write_text("Astronomy")
        self.memory_config(*paths)
        with patch.object(note, "read_note", wraps=note.read_note) as read, \
                patch.object(cli, "_confirm_note", return_value=True) as confirm:
            self.chat("/recall Astronomy")
            self.assertEqual(read.call_args_list, [call(path, root=self.notes, remaining=131072 - i * 3900)
                                                  for i, path in enumerate(paths)])
            (self.notes / paths[-1]).write_bytes(b"x" * 8193)
            self.chat("/recall x")
            self.chat("/note " + paths[-1])
        self.request.assert_called_once()
        confirm.assert_called_once_with(42)
        self.assertEqual(self.errors.getvalue().count("memory note exceeds 8192 bytes"), 2)

    def test_recall_aggregate_edge_blocks_before_reading_overflow(self):
        paths = [f"Note{i}.md" for i in range(17)]
        for path in paths[:15]:
            (self.notes / path).write_bytes(b"x" * 8192)
        (self.notes / paths[15]).write_bytes(b"Astronomy " + b"y" * 90)
        tail = self.notes / paths[16]
        tail.write_bytes(b"z" * 8092)
        self.memory_config(*paths)
        with patch.object(cli, "_confirm_note", return_value=True) as confirm, \
                patch.object(os, "fdopen", wraps=os.fdopen) as content:
            self.chat("/recall Astronomy")
            self.assertEqual(content.call_count, 17)
            content.reset_mock()
            tail.write_bytes(b"z" * 8093)
            self.chat("/recall Astronomy")
            self.assertEqual(content.call_count, 16)
        confirm.assert_called_once_with(42)
        self.assertIn("recall exceeds 131072 candidate bytes", self.errors.getvalue())
        self.request.assert_called_once()

    def test_4468_and_composed_edges_require_confirmation(self):
        self.memory_config()
        question = "What Was Recorded?"
        header_bytes = len(note.note_message("Context.md", "", question).encode("utf-8"))
        self.context.write_bytes("é".encode("utf-8") * 2234)
        self.assertEqual(len(note.read_note("Context.md", root=self.notes).encode("utf-8")), 4468)
        with patch.object(cli, "_confirm_note", side_effect=[False, KeyboardInterrupt, True]) as confirm:
            self.context.write_bytes(b"x" * (4468 - header_bytes))
            self.chat("/note Context.md", question, "/note Context.md", question)
            self.context.write_bytes(b"x" * (8192 - header_bytes))
            self.chat("/note Context.md", question)
            self.context.write_bytes(b"x" * (8193 - header_bytes))
            self.chat("/note Context.md", question, "/ask " + "x" * 4097)
        previews = [json.loads(line.split(": ", 1)[1]) for line in self.output.getvalue().splitlines()
                    if line.startswith("Exact message")]
        self.assertEqual([len(text.encode("utf-8")) for text in previews], [4468, 4468, 8192])
        self.assertEqual(confirm.call_count, 3)
        self.assertIn("/note cancelled.", self.output.getvalue())
        self.assertIn("jarvis: /note cancelled", self.errors.getvalue())
        self.assertIn("complete message exceeds 8192 UTF-8 bytes", self.errors.getvalue())
        self.assertIn("question exceeds 4096 UTF-8 bytes", self.errors.getvalue())
        self.request.assert_called_once()
        self.assertEqual(json.loads(self.request.call_args.args[2])["messages"][0]["content"], previews[-1])

    def test_rendered_token_budget_and_invalid_counts_fail_closed(self):
        self.memory_config()
        with patch.object(cli, "_confirm_note", return_value=True):
            for tokens in ([0] * 3840, [0] * 3841, [], [True], [-1], "wrong"):
                self.tokens = tokens
                self.chat("/note Context.md", "Question")
        self.request.assert_called_once()
        self.assertEqual(self.errors.getvalue().count("invalid prompt token count"), 4)
        self.assertIn("exceeds 3840 tokens (3841 tokens)", self.errors.getvalue())

    def test_token_preflight_error_blocks_generation(self):
        response = self.transport.return_value.getresponse.return_value.__enter__.return_value
        with patch.object(cli, "_confirm_note", return_value=True):
            response.status = 404
            self.chat("/note Context.md", "Question")
            response.status = 200
            response.read.side_effect = None
            response.read.return_value = b'{"prompt":null}'
            self.chat("/note Context.md", "Question")
        self.request.assert_not_called()
        self.assertEqual([request.args[1] for request in self.http.call_args_list], ["/apply-template"] * 2)
        self.assertIn("HTTP 404", self.errors.getvalue())
        self.assertIn("invalid rendered prompt", self.errors.getvalue())
