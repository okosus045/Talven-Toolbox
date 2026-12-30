import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from pathcheck.core import (audit, audit_names, portability_findings, portable_key, reserved_name,
                            sanitized, utf16_units, utf8_bytes)

class PathTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def put(self, rel, data=b"fixture"):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def kinds(self, name):
        return {f.kind for f in portability_findings(name, (), 12)}

    def test_windows_reserved_chars(self):
        for name in ['a:b.txt', 'a?b', 'a*b', 'a\\b', 'a|b', 'a<b', 'a\x01b']:
            with self.subTest(name=name):
                self.assertIn("WINDOWS_INVALID_CHAR", self.kinds(name))

    def test_windows_device_names(self):
        for name in ["CON", "con.txt", "NUL.png", "LPT9.txt", "COM1.dat", "COM¹", "CONIN$", "AUX.txt"]:
            with self.subTest(name=name):
                self.assertTrue(reserved_name(name))
                self.assertIn("WINDOWS_DEVICE_NAME", self.kinds(name))
                self.assertFalse(reserved_name(sanitized(name)))

    def test_not_reserved(self):
        for name in ["COM10", "LPT0", "CONTRACT.txt", "auxiliary", ".NUL"]:
            self.assertFalse(reserved_name(name))

    def test_trailing_dot_space(self):
        for name in ["test.", "test "]:
            self.assertIn("WINDOWS_TRAILING", self.kinds(name))
            self.assertEqual(sanitized(name), "test")

    def test_case_collision_and_unique_suggestion(self):
        rows, collisions = audit_names(["readme.txt", "README.txt", "readme_2.txt"])
        self.assertEqual(collisions, 1)
        self.assertEqual(sum(f.kind == "CASE_COLLISION" for f in rows), 2)
        proposed = {f.suggested_name for f in rows if f.suggested_name}
        self.assertEqual(len(proposed), 1)
        suggestion = next(iter(proposed))
        self.assertNotIn(portable_key(suggestion), {portable_key("readme.txt"), portable_key("readme_2.txt")})

    def test_nfc_collision(self):
        rows, collisions = audit_names(["café.txt", "cafe\u0301.txt"])
        self.assertEqual(collisions, 1)
        self.assertTrue(any(f.kind == "NFC_COLLISION" for f in rows))
        self.assertTrue(any(f.kind == "NON_NFC" for f in rows))

    def test_portable_collision_trailing(self):
        rows, count = audit_names(["photo", "photo."])
        self.assertEqual(count, 1)
        self.assertTrue(any(f.kind == "PORTABLE_COLLISION" for f in rows))
        proposals = {portable_key(f.suggested_name) for f in rows if f.suggested_name}
        self.assertEqual(len(proposals), 1)

    def test_sanitized_collision_with_valid_name(self):
        rows, _ = audit_names(["bad?name.txt", "bad_name.txt"])
        row = next(f for f in rows if f.path == "bad?name.txt")
        self.assertNotEqual(portable_key(row.suggested_name), portable_key("bad_name.txt"))
        self.assertNotIn("?", row.suggested_name)

    def test_sanitized_collision_between_two_bad_names(self):
        rows, _ = audit_names(["bad?name.txt", "bad*name.txt"])
        proposals = {portable_key(f.suggested_name) for f in rows if f.suggested_name}
        self.assertEqual(len(proposals), 2)

    def test_utf16_units(self):
        self.assertEqual(utf16_units("😀"), 2)
        self.assertEqual(utf8_bytes("😀"), 4)
        self.assertIn("WINDOWS_COMPONENT_LENGTH", self.kinds("😀"*128))
        self.assertIn("UTF8_COMPONENT_LENGTH", self.kinds("é"*128))

    def test_long_path_dest_prefix(self):
        parent = ("a"*230,)
        rows, _ = audit_names(["b"*50+".txt"], parent, prefix_units=20)
        row = next(f for f in rows if f.kind == "WINDOWS_LEGACY_LENGTH")
        self.assertIsNotNone(row.suggested_name)
        self.assertLessEqual(20 + 230 + 1 + utf16_units(row.suggested_name), 259)

    def test_impossible_name_only_long_path(self):
        rows, _ = audit_names(["x.txt"], ("a"*250,), prefix_units=20)
        row = next(f for f in rows if f.kind == "WINDOWS_LEGACY_LENGTH")
        self.assertIsNone(row.suggested_name)

    def test_normalization_suggestion(self):
        rows, _ = audit_names(["cafe\u0301.txt"])
        self.assertEqual(rows[0].suggested_name, "café.txt")

    def test_invalid_unicode_surrogate(self):
        rows, _ = audit_names(["file\udc80.txt"])
        self.assertTrue(any(f.kind == "NON_UNICODE_NAME" for f in rows))
        self.assertTrue(all("\udc80" not in (f.suggested_name or "") for f in rows))

    def test_normal_folder_no_content_reads(self):
        file = self.put("photos/hello.jpg")
        with patch.object(Path, "open", side_effect=AssertionError("must not read any file")):
            report = audit(self.root)
        self.assertEqual(report.files, 1)
        self.assertEqual(report.directories, 1)
        self.assertEqual(report.findings, [])
        self.assertEqual(file.read_bytes(), b"fixture")

    def test_link_no_traversal(self):
        target = self.put("original/one.txt").parent
        try:
            (self.root / "link").symlink_to(target, target_is_directory=True)
        except OSError as error:
            self.skipTest(str(error))
        report = audit(self.root)
        self.assertEqual(report.files, 1)
        self.assertEqual(report.excluded, 1)
        self.assertTrue(any(f.kind == "LINK_OR_REPARSE" for f in report.findings))

    def test_special_fifo(self):
        if not hasattr(os, "mkfifo"):
            self.skipTest("POSIX FIFO unavailable")
        os.mkfifo(self.root / "pipe")
        report = audit(self.root)
        self.assertTrue(any(f.kind == "SPECIAL_ENTRY" for f in report.findings))

    def test_depth_limit(self):
        self.put("one/two/three/file.txt")
        report = audit(self.root, max_depth=1)
        self.assertTrue(any(f.kind == "DEPTH_LIMIT" for f in report.findings))
        self.assertEqual(report.files, 0)

    def test_entry_limit_and_cancel(self):
        for i in range(10):
            self.put(f"file{i}")
        limited = audit(self.root, max_entries=2)
        self.assertTrue(limited.truncated)
        self.assertEqual(limited.entries, 2)
        cancelled = audit(self.root, cancelled=lambda: True)
        self.assertTrue(cancelled.cancelled)

    def test_cli_json(self):
        self.put("sample.txt")
        result = subprocess.run([sys.executable, "-m", "pathcheck", str(self.root), "--json"],
                                capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(result.stdout)["files"], 1)

    def test_related_bounded(self):
        names = [f"name{'.'*i}" for i in range(20)]
        rows, count = audit_names(names)
        self.assertEqual(count, 1)
        self.assertTrue(all(len(row.related) <= 16 for row in rows))

if __name__ == "__main__":
    unittest.main()
