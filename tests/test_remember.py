import json
import unittest
from unittest.mock import patch

from jarvis import cli, note
from test_note import NoteFixture


class RememberTests(NoteFixture, unittest.TestCase):
    def enable(self):
        self.entries = self.notes / "entries"
        self.entries.mkdir()
        self.config.write_text(self.config.read_text() + (
            f'\n[memory]\nenabled = true\nroot = {json.dumps(str(self.notes))}\nwrite_enabled = true\n'
        ))

    def test_confirmation_publishes_exact_content_and_recall_finds_it(self):
        self.enable()
        original = self.context.read_bytes()

        def confirm(_):
            self.assertEqual(list(self.entries.iterdir()), [])
            self.assertIn(json.dumps("Saffron café\n"), self.output.getvalue())
            self.transport.assert_not_called()
            return True

        with patch.object(cli, "_confirm_note", side_effect=confirm):
            self.chat("/remember Saffron café")
        self.assertEqual(self.errors.getvalue(), "")
        (saved,) = self.entries.iterdir()
        relative = f"entries/{saved.name}"
        self.assertIn(f"Destination: {relative}", self.output.getvalue())
        self.assertEqual(saved.read_bytes(), "Saffron café\n".encode())
        self.assertEqual(saved.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.context.read_bytes(), original)
        with patch.object(cli, "_confirm_note", return_value=True):
            self.chat("/recall What about saffron?")
        self.assertIn(f"Source: {relative}", self.output.getvalue())
        self.request.assert_called_once()

    def test_disabled_redirected_cancelled_and_oversize_do_not_write(self):
        with patch.object(cli, "_confirm_note") as confirm:
            self.chat("/remember Disabled")
            confirm.assert_not_called()
        self.enable()
        with patch.object(cli, "_confirm_note", return_value=False) as confirm:
            self.stdout_tty.return_value = False
            self.chat("/remember Redirected")
            self.stdout_tty.return_value = True
            self.chat("/remember " + "é" * 4096, "/remember Cancelled")
            confirm.assert_called_once()
        self.assertEqual(list(self.entries.iterdir()), [])
        self.transport.assert_not_called()

    def test_collision_and_failed_staging_never_replace_or_publish(self):
        self.enable()
        name, content = note.prepare_entry("Original")
        note.publish_entry(self.notes, name, content)
        with self.assertRaisesRegex(note.NoteError, "nothing overwritten"):
            note.publish_entry(self.notes, name, "Replacement\n")
        next_name, next_content = note.prepare_entry("Other")
        with patch.object(note.os, "fsync", side_effect=OSError), self.assertRaises(note.NoteError):
            note.publish_entry(self.notes, next_name, next_content)
        self.assertEqual(list(self.entries.iterdir()), [self.entries / name])
        self.assertEqual((self.entries / name).read_text(), content)

    def test_rejects_symlink_directory_and_candidate(self):
        self.enable()
        name, content = note.prepare_entry("Other")
        outside = self.root / "outside"
        outside.mkdir()
        (self.entries / name).symlink_to(self.context)
        with self.assertRaises(note.NoteError):
            note.recall_note("synthetic", root=self.notes, include_entries=True)
        self.entries.rename(self.notes / "old-entries")
        self.entries.symlink_to(outside, target_is_directory=True)
        with self.assertRaises(note.NoteError):
            note.publish_entry(self.notes, name, content)
        self.assertEqual(list(outside.iterdir()), [])

    def test_recall_keeps_registered_paths_and_bounds_discovery(self):
        self.enable()
        for index in range(33):
            (self.entries / f"{index:020d}-{'a' * 32}.md").write_text(
                "orchid" if index == 0 else "newer"
            )
        with self.assertRaisesRegex(note.NoteError, "no matching"):
            note.recall_note("orchid", root=self.notes, paths=("Context.md",), include_entries=True)
        selected, _ = note.recall_note(
            "synthetic", root=self.notes, paths=("Context.md",), include_entries=True
        )
        self.assertEqual(selected, "Context.md")
        with patch.object(note, "_ENTRY_SCAN_LIMIT", 32):
            with self.assertRaisesRegex(note.NoteError, "scan limit"):
                note.recall_note("newer", root=self.notes, include_entries=True)
