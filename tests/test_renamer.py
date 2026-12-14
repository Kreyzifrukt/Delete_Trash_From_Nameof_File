"""Automated tests for name rules, preview validation and filesystem operations."""
import tempfile
import unittest
from pathlib import Path
from renamer.operations import RenameError, apply_batch, undo_last_batch
from renamer.rules import transform_name, validate_rules
from renamer.scanner import build_preview


class RuleTests(unittest.TestCase):
    def test_removes_text_and_preserves_extension(self):
        rules = [
            {"action": "remove", "find": "Track - "},
            {"action": "remove", "find": " (Example.ru)"},
        ]
        self.assertEqual(transform_name("Track - Song (Example.ru).mp3", rules), "Song.mp3")

    def test_replaces_text_case_insensitively(self):
        rules = [{"action": "replace", "find": "my", "replace": "New"}]
        self.assertEqual(transform_name("MY file.TXT", rules), "New file.TXT")

    def test_regex_replacement_supports_capture_groups(self):
        rules = [{"action": "replace", "find": r"(Hello) (World)", "replace": r"\\2 \\1", "regex": True}]
        self.assertEqual(transform_name("Hello World.txt", rules), "World Hello.txt")

    def test_regex_rule(self):
        rules = [{"action": "remove", "find": r"\s*\(\d{4}\)", "regex": True}]
        self.assertEqual(transform_name("Song (2024).mp3", rules), "Song.mp3")

    def test_empty_result_is_rejected(self):
        with self.assertRaises(ValueError):
            transform_name("name.txt", [{"action": "remove", "find": "name"}])

    def test_windows_invalid_filename_characters_are_rejected(self):
        with self.assertRaises(ValueError):
            transform_name("safe.txt", [{"action": "replace", "find": "safe", "replace": "bad/name"}])

    def test_windows_reserved_device_names_are_rejected(self):
        with self.assertRaises(ValueError):
            transform_name("file.txt", [{"action": "replace", "find": "file", "replace": "CON"}])

    def test_invalid_regex_is_rejected(self):
        with self.assertRaises(ValueError):
            validate_rules([{"action": "remove", "find": "[", "regex": True}])


class PreviewTests(unittest.TestCase):
    def test_preview_detects_duplicate_targets(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "one-song.txt").write_text("1")
            (root / "two-song.txt").write_text("2")
            rules = [{"action": "remove", "find": r"^(one-|two-)", "regex": True}]
            preview = build_preview(root, rules, recursive=False)
            self.assertEqual(len(preview), 2)
            self.assertTrue(all(item.status == "conflict" for item in preview))

    def test_non_recursive_preview_ignores_nested_items(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            nested = root / "folder"
            nested.mkdir()
            (nested / "old.txt").write_text("x")
            self.assertEqual(build_preview(root, [{"action": "remove", "find": "old"}], recursive=False, include_directories=False), [])


class OperationTests(unittest.TestCase):
    def test_apply_and_undo_batch(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "old-file.txt"
            source.write_text("keep contents")
            preview = build_preview(root, [{"action": "remove", "find": "old-"}], recursive=False)
            journal = root / "history.json"
            self.assertEqual(len(apply_batch(preview, journal)), 1)
            self.assertTrue((root / "file.txt").exists())
            self.assertEqual(undo_last_batch(journal), 1)
            self.assertEqual(source.read_text(), "keep contents")

    def test_apply_refuses_conflicts(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "one-song.txt").write_text("1")
            (root / "two-song.txt").write_text("2")
            rules = [{"action": "remove", "find": r"^(one-|two-)", "regex": True}]
            preview = build_preview(root, rules, recursive=False)
            with self.assertRaises(RenameError):
                apply_batch(preview, root / "history.json")

    def test_nested_folder_and_child_can_be_renamed_together(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            nested = root / "old-folder"
            nested.mkdir()
            (nested / "old-file.txt").write_text("data")
            rules = [{"action": "remove", "find": "old-"}]
            preview = build_preview(root, rules, recursive=True)
            apply_batch(preview, root / "history.json")
            self.assertTrue((root / "folder" / "file.txt").exists())
            self.assertEqual(undo_last_batch(root / "history.json"), 2)
            self.assertTrue((nested / "old-file.txt").exists())


if __name__ == "__main__":
    unittest.main()
