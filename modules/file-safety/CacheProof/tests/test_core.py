from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from cacheproof.core import inventory, human_size


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def put(self, rel, data=b"x"):
        file = self.root / rel
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)
        return file

    def report(self, root=None, **options):
        return inventory(root or self.root, **options)

    def test_node_manifest_lock_strength(self):
        self.put("app/package.json", b"{}")
        self.put("app/package-lock.json", b"{}")
        item = self.put("app/node_modules/pkg/data.js", b"hello")
        result = self.report().candidates[0]
        self.assertEqual(result.evidence, "MANIFEST + LOCK")
        self.assertEqual(result.size_bytes, 5)
        self.assertEqual(result.file_count, 1)
        self.assertEqual(item.read_bytes(), b"hello")
        self.assertTrue(result.regeneration.startswith("UNKNOWN"))
        self.assertTrue(result.downloadable.startswith("UNKNOWN"))

    def test_manifest_only(self):
        self.put("app/package.json")
        self.put("app/node_modules/x.js")
        self.assertEqual(self.report().candidates[0].evidence, "MANIFEST")

    def test_name_only(self):
        self.put("node_modules/x.js")
        self.assertEqual(self.report().candidates[0].evidence, "NAME ONLY")

    def test_no_generic_build_folder(self):
        self.put("build/manual.zip")
        self.put("dist/manual.zip")
        self.put("target/manual.zip")
        self.put("bin/manual.exe")
        self.assertEqual(self.report().candidates, [])

    def test_gradle(self):
        self.put("app/build.gradle")
        self.put("app/.gradle/cache")
        self.put("app/build/output")
        result = self.report()
        self.assertEqual(len(result.candidates), 2)
        self.assertTrue(all(c.evidence == "MANIFEST" for c in result.candidates))

    def test_rust(self):
        self.put("app/Cargo.toml")
        self.put("app/Cargo.lock")
        self.put("app/target/debug/binary")
        result = self.report().candidates[0]
        self.assertEqual(result.kind, "Rust build output")
        self.assertEqual(result.evidence, "MANIFEST + LOCK")

    def test_dotnet(self):
        self.put("app/App.csproj")
        self.put("app/packages.lock.json")
        self.put("app/bin/output.dll")
        result = self.report().candidates[0]
        self.assertEqual(result.kind, ".NET output")
        self.assertEqual(result.evidence, "MANIFEST + LOCK")

    def test_python_env(self):
        self.put("app/pyproject.toml")
        self.put("app/uv.lock")
        self.put("app/.venv/pyvenv.cfg")
        self.put("app/.venv/package")
        result = self.report().candidates[0]
        self.assertEqual(result.kind, "Python environment")
        self.assertEqual(result.evidence, "MANIFEST + LOCK")

    def test_pycache_known(self):
        self.put("app/__pycache__/module.pyc")
        self.assertEqual(self.report().candidates[0].evidence, "KNOWN CACHE")

    def test_pycache_unexpected_data(self):
        self.put("app/__pycache__/module.pyc")
        self.put("app/__pycache__/important.txt")
        self.assertEqual(self.report().candidates[0].evidence, "NAME ONLY")

    def test_scope_ancestor_limit(self):
        self.put("app/package.json")
        self.put("app/package-lock.json")
        folder = self.put("app/node_modules/data").parent
        result = self.report(folder).candidates[0]
        self.assertEqual(result.evidence, "NAME ONLY")
        self.assertEqual(result.manifest_paths, [])

    def test_does_not_read_file_contents(self):
        self.put("app/package.json", b"not actually valid JSON")
        self.put("app/package-lock.json", b"not a real lock")
        self.put("app/node_modules/data", b"contents")
        with patch.object(Path, "open", side_effect=AssertionError("metadata only")):
            result = self.report().candidates[0]
        self.assertEqual(result.evidence, "MANIFEST + LOCK")
        self.assertTrue(result.regeneration.startswith("UNKNOWN"))

    def test_ignore_nested_candidates(self):
        self.put("app/node_modules/pkg/node_modules/dep/file", b"abc")
        self.put("app/node_modules/readme", b"def")
        result = self.report()
        self.assertEqual(len(result.candidates), 1)
        self.assertEqual(result.candidates[0].size_bytes, 6)

    def test_skip_credentials(self):
        self.put(".ssh/node_modules/x")
        self.put(".git/build/x")
        self.put("node_modules/x")
        result = self.report()
        self.assertEqual(len(result.candidates), 1)
        with self.assertRaises(ValueError):
            self.report(self.root / ".ssh")

    def test_symlink_no_traversal(self):
        target = self.put("outside/data", b"do not count").parent
        candidate = self.put("app/node_modules/a", b"b").parent
        try:
            (candidate / "external").symlink_to(target, target_is_directory=True)
        except OSError as error:
            self.skipTest(str(error))
        result = self.report().candidates[0]
        self.assertEqual(result.size_bytes, 1)
        self.assertFalse(result.complete)
        self.assertEqual(result.skipped, 1)

    def test_hardlink_caution(self):
        first = self.put("node_modules/a", b"abc")
        try:
            os.link(first, first.parent / "b")
        except OSError as error:
            self.skipTest(str(error))
        result = self.report().candidates[0]
        self.assertEqual(result.size_bytes, 6)
        self.assertEqual(result.hardlink_count, 2)

    def test_limit(self):
        self.put("node_modules/a")
        self.put("node_modules/b")
        result = self.report(max_entries=3)
        self.assertTrue(result.truncated)
        self.assertTrue(all(not c.complete for c in result.candidates))

    def test_cancel(self):
        self.put("node_modules/a")
        result = self.report(cancelled=lambda: True)
        self.assertTrue(result.cancelled)
        self.assertEqual(result.visited, 0)

    def test_progress(self):
        for i in range(110):
            self.put(f"node_modules/{i}")
        changes = []
        self.report(progress=changes.append)
        self.assertIn(100, changes)

    def test_cli_json(self):
        self.put("node_modules/a")
        result = subprocess.run([sys.executable, "-m", "cacheproof", str(self.root), "--json"],
                                capture_output=True, text=True, check=True)
        report = json.loads(result.stdout)
        self.assertEqual(report["candidates"][0]["size_bytes"], 1)

    def test_human_size(self):
        self.assertEqual(human_size(1024), "1.0 KiB")


if __name__ == "__main__":
    unittest.main()
