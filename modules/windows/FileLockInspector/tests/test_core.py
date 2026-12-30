import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from filelockinspector.core import (inspect, scan_linux, scan_windows, parse_lock_table, RMRow,
                                    ERROR_MORE_DATA, selected_file, MAX_RM_RESULTS, RestartManager)


class FakeManager:
    def __init__(self, queries=None, start_code=0, register_code=0, end_code=0):
        self.calls = []
        self.start_code = start_code
        self.register_code = register_code
        self.end_code = end_code
        self.queries = list(queries or [])

    def start(self):
        self.calls.append(("start",))
        return self.start_code, 31

    def register(self, handle, path):
        self.calls.append(("register", handle, path))
        return self.register_code

    def query(self, handle, capacity):
        self.calls.append(("query", handle, capacity))
        return self.queries.pop(0)

    def end(self, handle):
        self.calls.append(("end", handle))
        return self.end_code

    def basename(self, row):
        self.calls.append(("basename", row.pid))
        return "fixture.exe" if row.pid == 100 else None


class InspectorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.file = self.root / "selected.txt"
        self.file.write_bytes(b"fixture")

    def tearDown(self):
        self.temp.cleanup()

    def test_selected_file_not_opened(self):
        with patch.object(Path, "open", side_effect=AssertionError("not opened")):
            path, info = selected_file(self.file)
        self.assertEqual(path, self.file)
        self.assertEqual(info.st_size, 7)

    def test_symlink_rejected(self):
        link = self.root / "link.txt"
        try:
            link.symlink_to(self.file)
        except OSError as error:
            self.skipTest(str(error))
        with self.assertRaises(ValueError):
            selected_file(link)

    def test_directory_rejected(self):
        with self.assertRaises(ValueError):
            selected_file(self.root)

    @unittest.skipUnless(platform.system()=="Linux", "Linux proc metadata")
    def test_actual_linux_open_descriptor(self):
        with self.file.open("rb"):
            result = inspect(self.file, seconds=5)
        mine = [r for r in result.matches if r.pid == os.getpid()]
        self.assertTrue(mine)
        self.assertGreaterEqual(mine[0].matching_fds, 1)
        self.assertIn("Open descriptor for exact inode", mine[0].evidence)
        self.assertEqual(self.file.read_bytes(), b"fixture")

    @unittest.skipUnless(platform.system()=="Linux", "Linux proc metadata")
    def test_actual_linux_advisory_lock(self):
        import fcntl
        with self.file.open("rb") as stream:
            fcntl.flock(stream, fcntl.LOCK_SH | fcntl.LOCK_NB)
            result = inspect(self.file, seconds=5)
            path, info = selected_file(self.file)
            kernel_records = parse_lock_table(Path("/proc/locks").read_bytes(), info.st_dev, info.st_ino)
            fcntl.flock(stream, fcntl.LOCK_UN)
        if not kernel_records:
            self.skipTest("Kernel does not expose this lock in current namespace.")
        self.assertTrue(any("Kernel lock table" in item for r in result.matches if r.pid == os.getpid() for item in r.evidence))

    @unittest.skipUnless(hasattr(os, "major"), "Linux device identifiers")
    def test_exact_lock_table_and_waiting(self):
        info = self.file.stat()
        identifier = f"{os.major(info.st_dev):x}:{os.minor(info.st_dev):x}:{info.st_ino}"
        table = (f"1: POSIX ADVISORY WRITE 123 {identifier} 0 EOF\n"
                 f"2: -> FLOCK ADVISORY READ 124 {identifier} 0 EOF\n"
                 f"3: OFDLCK ADVISORY WRITE -1 {identifier} 0 EOF\n"
                 f"4: POSIX ADVISORY WRITE 999 99:99:999999 0 EOF\n").encode()
        matches = parse_lock_table(table, info.st_dev, info.st_ino)
        self.assertEqual([pid for pid, _ in matches], [123, 124, None])
        self.assertTrue(matches[1][1].startswith("Waiting lock request:"))

    @unittest.skipUnless(platform.system()=="Linux", "Linux proc metadata")
    def test_fake_proc_exact_scope(self):
        proc = self.root / "proc"
        (proc / "123" / "fd").mkdir(parents=True)
        (proc / "789" / "fd").mkdir(parents=True)
        other = self.root / "other.txt"
        other.write_text("not selected")
        (proc / "123" / "fd" / "3").symlink_to(self.file)
        (proc / "123" / "fd" / "4").symlink_to(self.file)
        (proc / "789" / "fd" / "5").symlink_to(other)
        (proc / "123" / "comm").write_text("selected-process\n")
        (proc / "789" / "comm").write_text("OTHER_PROCESS_SHOULD_NOT_APPEAR")
        (proc / "locks").write_text("")
        report = scan_linux(self.file, proc_root=proc)
        self.assertEqual(len(report.matches), 1)
        self.assertEqual(report.matches[0].pid, 123)
        self.assertEqual(report.matches[0].matching_fds, 2)
        self.assertEqual(report.matches[0].name, "selected-process")
        self.assertNotIn("OTHER_PROCESS", json.dumps(report.as_dict()))

    @unittest.skipUnless(platform.system()=="Linux", "Linux proc metadata")
    def test_hardlink_inode_match(self):
        proc = self.root / "proc"
        (proc / "123" / "fd").mkdir(parents=True)
        link = self.root / "hardlink"
        os.link(self.file, link)
        (proc / "123" / "fd" / "3").symlink_to(link)
        (proc / "locks").write_text("")
        self.assertEqual(scan_linux(self.file, proc_root=proc).matches[0].matching_fds, 1)

    @unittest.skipUnless(platform.system()=="Linux", "Linux proc metadata")
    def test_incomplete_fd_limit(self):
        proc = self.root / "proc"
        (proc / "123" / "fd").mkdir(parents=True)
        for i in range(3):
            (proc / "123" / "fd" / str(i)).symlink_to(self.file)
        (proc / "locks").write_text("")
        report = scan_linux(self.file, proc_root=proc, max_fds=1)
        self.assertFalse(report.complete)
        self.assertEqual(report.scanned_fds, 1)

    @unittest.skipUnless(platform.system()=="Linux", "Linux proc metadata")
    def test_missing_proc_incomplete(self):
        result = scan_linux(self.file, proc_root=self.root / "missing")
        self.assertFalse(result.complete)
        self.assertEqual(result.matches, [])

    @unittest.skipUnless(platform.system()=="Linux", "Linux proc metadata")
    def test_cancel_linux(self):
        report = scan_linux(self.file, cancelled=lambda: True)
        self.assertTrue(report.cancelled)
        self.assertFalse(report.complete)

    def test_windows_rm_list_only_lifecycle(self):
        rows = [RMRow(100, 1, 2, "Fixture app", 1), RMRow(200, 3, 4, r"C:\Example\other.exe", 2)]
        fake = FakeManager([(ERROR_MORE_DATA, 2, [], 0), (0, 2, rows, 0)])
        result = scan_windows(self.file, adapter=fake)
        self.assertTrue(result.complete)
        self.assertEqual([row.pid for row in result.matches], [100,200])
        self.assertEqual(result.matches[0].name, "fixture.exe")
        self.assertEqual(result.matches[1].name, "other.exe")
        self.assertEqual([call[0] for call in fake.calls], ["start", "register", "query", "query", "basename", "basename", "end"])

    def test_windows_rm_register_denied(self):
        fake = FakeManager(register_code=5)
        result = scan_windows(self.file, adapter=fake)
        self.assertFalse(result.complete)
        self.assertEqual([call[0] for call in fake.calls], ["start","register","end"])

    def test_windows_rm_start_denied(self):
        fake = FakeManager(start_code=5)
        result = scan_windows(self.file, adapter=fake)
        self.assertFalse(result.complete)
        self.assertEqual([call[0] for call in fake.calls], ["start"])

    def test_windows_rm_capacity_limit(self):
        fake = FakeManager([(ERROR_MORE_DATA, MAX_RM_RESULTS+1, [], 0)])
        result = scan_windows(self.file, adapter=fake)
        self.assertFalse(result.complete)
        self.assertEqual([call[0] for call in fake.calls], ["start","register","query","end"])

    def test_windows_rm_retry(self):
        fake = FakeManager([(ERROR_MORE_DATA, n, [], 0) for n in range(1,6)])
        result = scan_windows(self.file, adapter=fake)
        self.assertFalse(result.complete)
        self.assertEqual(fake.calls[-1], ("end",31))
        self.assertTrue(any("changed repeatedly" in note for note in result.notes))

    def test_windows_cancel_session_cleanup(self):
        fake = FakeManager()
        cancelled = iter([False, True])
        result = scan_windows(self.file, adapter=fake, cancelled=lambda: next(cancelled))
        self.assertTrue(result.cancelled)
        self.assertEqual([call[0] for call in fake.calls], ["start","end"])

    def test_windows_empty_list_not_proof(self):
        fake = FakeManager([(0,0,[],0)])
        result = scan_windows(self.file, adapter=fake)
        self.assertTrue(result.complete)
        self.assertEqual(result.matches, [])
        self.assertIn("does not prove", " ".join(result.notes))

    @unittest.skipUnless(platform.system()=="Windows", "Windows Restart Manager API")
    def test_actual_windows_read_only_session(self):
        try:
            adapter = RestartManager()
        except OSError as error:
            self.skipTest(str(error))
        result = scan_windows(self.file, adapter=adapter)
        self.assertEqual(result.backend, "Restart Manager")
        self.assertTrue(result.complete, result.notes)

    def test_cli_json(self):
        result = subprocess.run([sys.executable, "-m", "filelockinspector", str(self.file), "--json"],
                                capture_output=True, text=True, check=True)
        data = json.loads(result.stdout)
        self.assertEqual(data["path"], str(self.file.absolute()))
        self.assertIn("complete", data)


class SystemDirectoryFixture(unittest.TestCase):
    def test_trusted_system_path(self):
        from filelockinspector.core import trusted_system_directory
        def fake(buffer,capacity):
            buffer.value=r"D:\Windows\System32"
            return len(buffer.value)
        self.assertEqual(str(trusted_system_directory(fake)),r"D:\Windows\System32")
    def test_reject_relative_or_network_path(self):
        from filelockinspector.core import trusted_system_directory
        for value in ("relative",r"\\server\share"):
            def fake(buffer,capacity):
                buffer.value=value
                return len(value)
            with self.assertRaises(OSError):trusted_system_directory(fake)

if __name__ == "__main__":
    unittest.main()
