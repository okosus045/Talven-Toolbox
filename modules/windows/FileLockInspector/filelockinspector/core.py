from __future__ import annotations

import os
import ntpath
import platform
import re
import stat
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

MAX_PROCESSES = 4096
MAX_FDS = 100_000
MAX_LOCK_TABLE = 1024 * 1024
MAX_RM_RESULTS = 4096
ERROR_SUCCESS = 0
ERROR_MORE_DATA = 234

@dataclass
class ProcessEvidence:
    pid: int | None
    name: str
    name_source: str
    evidence: list[str] = field(default_factory=list)
    matching_fds: int | None = None

@dataclass
class Report:
    path: str
    platform: str
    backend: str
    matches: list[ProcessEvidence] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    scanned_processes: int = 0
    scanned_fds: int = 0
    inaccessible: int = 0
    complete: bool = True
    cancelled: bool = False

    def as_dict(self):
        return asdict(self)

@dataclass(frozen=True)
class RMRow:
    pid: int
    start_low: int
    start_high: int
    app_name: str
    app_type: int


def clean(text, limit=180):
    return "".join(char for char in str(text) if char.isprintable())[:limit].strip()


def selected_file(path: Path):
    if str(path).startswith(("\\\\", "//")):
        raise ValueError("Select a local file, not a network/UNC path.")
    path = path.absolute()
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
        raise ValueError("Select a regular local file, not a symbolic link, reparse point or directory.")
    return path, info


def process_name(proc_root: Path, pid: int):
    process = proc_root / str(pid)
    try:
        # Only after matching the selected inode. Discard directory path.
        target = os.readlink(process / "exe")
        leaf = os.path.basename(target.removesuffix(" (deleted)"))
        if leaf:
            return clean(leaf), "proc exe basename"
    except OSError:
        pass
    try:
        with (process / "comm").open("rb") as stream:
            label = clean(stream.read(256).decode("utf-8", "replace"))
        if label:
            return label, "proc comm (process label)"
    except OSError:
        pass
    return "Unknown", "unavailable"


def parse_lock_table(data: bytes, device: int, inode: int):
    """Match exact Linux /proc/locks device+inode, returning selected rows only."""
    matches = []
    major, minor = os.major(device), os.minor(device)
    for line in data.splitlines():
        # Format: ID: [->] TYPE ADVISORY/MANDATORY READ/WRITE PID MAJ:MIN:INO START END
        fields = line.split()
        if len(fields) < 8:
            continue
        pos = 1
        waiting = fields[pos] == b"->"
        if waiting:
            pos += 1
        if len(fields) < pos + 7:
            continue
        kind, scope, mode, pid, identifier = fields[pos:pos + 5]
        try:
            dmajor, dminor, ino = identifier.split(b":", 2)
            if (int(dmajor, 16), int(dminor, 16), int(ino, 10)) != (major, minor, inode):
                continue
            pid_value = int(pid)
            pid_value = pid_value if pid_value > 0 else None  # OFD locks may have no attributable PID
            label = " ".join(x.decode("ascii", "replace") for x in (kind, scope, mode))
            description = clean(("Waiting lock request: " if waiting else "Kernel lock table: ") + label)
            matches.append((pid_value, description))
        except (ValueError, OverflowError):
            continue
    return matches


def scan_linux(path: Path, info=None, *, proc_root=Path("/proc"), max_processes=MAX_PROCESSES,
               max_fds=MAX_FDS, seconds=5.0, cancelled: Callable[[], bool] | None = None,
               progress: Callable[[int], None] | None = None):
    if not 1 <= max_processes <= 50_000 or not 1 <= max_fds <= 1_000_000 or not 0.1 <= seconds <= 60:
        raise ValueError("Linux scan limits outside supported bounds.")
    if info is None:
        path, info = selected_file(path)
    report = Report(str(path), "Linux", "proc fd + lock table")
    report.notes = [
        "Open descriptor matches use the exact selected device/inode; an open descriptor is usage evidence, not proof of an exclusive lock.",
        "Kernel lock table matches are advisory/other lock records and can include waiting requests.",
        "Only matching processes are named; no command lines, environment, process memory or file contents are read.",
        "Processes can change between observations. Restricted descriptors, mappings without open FDs, mount namespaces and other lock mechanisms may be invisible."
    ]
    deadline = time.monotonic() + seconds
    evidence = {}

    def stop():
        if cancelled and cancelled():
            report.complete = False
            report.cancelled = True
            return True
        if time.monotonic() >= deadline:
            if "Scan time limit reached." not in report.notes:
                report.notes.append("Scan time limit reached.")
            report.complete = False
            return True
        return False

    def get(pid):
        if pid not in evidence:
            name, source = process_name(proc_root, pid) if pid is not None else ("Unattributed lock", "kernel lock table")
            evidence[pid] = ProcessEvidence(pid, name, source, matching_fds=0 if pid is not None else None)
        return evidence[pid]

    try:
        with os.scandir(proc_root) as processes:
            for process in processes:
                if stop():
                    break
                if not process.name.isdecimal() or not process.name.isascii():
                    continue
                try:
                    pid = int(process.name)
                except ValueError:
                    continue
                if pid <= 0:
                    continue
                if report.scanned_processes >= max_processes:
                    report.complete = False
                    report.notes.append("Process scan count limit reached.")
                    break
                report.scanned_processes += 1
                try:
                    with os.scandir(Path(process.path) / "fd") as descriptors:
                        for fd in descriptors:
                            if stop():
                                break
                            if report.scanned_fds >= max_fds:
                                report.complete = False
                                if "Descriptor scan count limit reached." not in report.notes:
                                    report.notes.append("Descriptor scan count limit reached.")
                                break
                            if not fd.name.isdecimal():
                                continue
                            report.scanned_fds += 1
                            if progress and report.scanned_fds % 200 == 0:
                                progress(report.scanned_fds)
                            try:
                                # stat through procfs FD, without opening/readlinking unrelated targets.
                                target = os.stat(fd.path, follow_symlinks=True)
                                if stat.S_ISREG(target.st_mode) and (target.st_dev, target.st_ino) == (info.st_dev, info.st_ino):
                                    row = get(pid)
                                    if row.matching_fds is not None:
                                        row.matching_fds += 1
                                    if "Open descriptor for exact inode" not in row.evidence:
                                        row.evidence.append("Open descriptor for exact inode")
                            except OSError:
                                report.inaccessible += 1
                                report.complete = False
                except OSError:
                    report.inaccessible += 1
                    report.complete = False
                if report.scanned_fds >= max_fds:
                    report.complete = False
                    if "Descriptor scan count limit reached." not in report.notes:
                        report.notes.append("Descriptor scan count limit reached.")
                    break
                if stop():
                    break
    except OSError:
        report.complete = False
        report.notes.append("Process metadata directory is unavailable.")
    if not stop():
        try:
            with (proc_root / "locks").open("rb") as stream:
                raw = stream.read(MAX_LOCK_TABLE + 1)
            if len(raw) > MAX_LOCK_TABLE:
                report.complete = False
                report.notes.append("Kernel lock table exceeds scan budget; tail ignored.")
                raw = raw[:MAX_LOCK_TABLE]
                raw = raw[:raw.rfind(b"\n")] if b"\n" in raw else b""
            for pid, description in parse_lock_table(raw, info.st_dev, info.st_ino):
                row = get(pid)
                if description not in row.evidence:
                    row.evidence.append(description)
        except OSError:
            report.complete = False
            report.notes.append("Kernel lock table unavailable.")
    if report.inaccessible:
        report.notes.append("Some process/descriptor metadata was inaccessible or changed during the scan.")
    if report.cancelled:
        report.notes.append("Inspection cancelled; evidence is partial.")
    report.matches = sorted(evidence.values(), key=lambda row: (row.pid is None, row.pid or 0))
    return report


def trusted_system_directory(get_directory):
    """Validate path returned by GetSystemDirectoryW; synthetic-testable."""
    import ctypes
    buffer=ctypes.create_unicode_buffer(32768)
    count=get_directory(buffer,len(buffer))
    if not count or count>=len(buffer) or not re.fullmatch(r"[A-Za-z]:\\.*",buffer.value):
        raise OSError("Trusted Windows system directory unavailable.")
    return Path(buffer.value)


class RestartManager:
    """Minimal Windows read-only Restart Manager bindings.

    Only session start/register/list/end are bound; no shutdown/restart entry points.
    """

    def __init__(self):
        if os.name != "nt":
            raise OSError("Windows Restart Manager only available on Windows.")
        import ctypes as c
        from ctypes import wintypes as w
        self.c, self.w = c, w

        class FILETIME(c.Structure):
            _fields_ = [("low", c.c_uint32), ("high", c.c_uint32)]

        class RM_UNIQUE_PROCESS(c.Structure):
            _fields_ = [("pid", c.c_uint32), ("start", FILETIME)]

        class RM_PROCESS_INFO(c.Structure):
            _fields_ = [
                ("process", RM_UNIQUE_PROCESS),
                ("app_name", c.c_wchar * 256),
                ("service_short_name", c.c_wchar * 64),
                ("app_type", c.c_int32),
                ("app_status", c.c_uint32),
                ("session_id", c.c_uint32),
                ("restartable", c.c_int32),
            ]

        if c.sizeof(RM_PROCESS_INFO) != 668:
            raise OSError("Unexpected Restart Manager structure layout.")
        self.FileTime, self.ProcessInfo = FILETIME, RM_PROCESS_INFO
        # Obtain trusted system directory via OS API rather than mutable environment.
        kernel = c.WinDLL("kernel32.dll", use_last_error=True)
        fn=kernel.GetSystemDirectoryW
        fn.argtypes=[w.LPWSTR,w.UINT];fn.restype=w.UINT
        system=trusted_system_directory(fn)
        self.rm = c.WinDLL(str(system / "Rstrtmgr.dll"))
        u32 = c.c_uint32
        self.rm.RmStartSession.argtypes = [c.POINTER(u32), u32, c.POINTER(c.c_wchar)]
        self.rm.RmStartSession.restype = u32
        self.rm.RmRegisterResources.argtypes = [u32, u32, c.POINTER(c.c_wchar_p), u32,
                                                c.POINTER(RM_UNIQUE_PROCESS), u32, c.POINTER(c.c_wchar_p)]
        self.rm.RmRegisterResources.restype = u32
        self.rm.RmGetList.argtypes = [u32, c.POINTER(u32), c.POINTER(u32), c.POINTER(RM_PROCESS_INFO), c.POINTER(u32)]
        self.rm.RmGetList.restype = u32
        self.rm.RmEndSession.argtypes = [u32]
        self.rm.RmEndSession.restype = u32
        self.kernel = kernel
        self.kernel.OpenProcess.argtypes = [u32, c.c_int32, u32]
        self.kernel.OpenProcess.restype = c.c_void_p
        self.kernel.CloseHandle.argtypes = [c.c_void_p]
        self.kernel.CloseHandle.restype = c.c_int32
        self.kernel.GetProcessTimes.argtypes = [c.c_void_p, c.POINTER(FILETIME), c.POINTER(FILETIME), c.POINTER(FILETIME), c.POINTER(FILETIME)]
        self.kernel.GetProcessTimes.restype = c.c_int32
        self.kernel.QueryFullProcessImageNameW.argtypes = [c.c_void_p, u32, c.POINTER(c.c_wchar), c.POINTER(u32)]
        self.kernel.QueryFullProcessImageNameW.restype = c.c_int32

    def start(self):
        handle = self.c.c_uint32()
        key = self.c.create_unicode_buffer(33)
        status = self.rm.RmStartSession(self.c.byref(handle), 0, key)
        return int(status), int(handle.value)

    def register(self, handle, path):
        paths = (self.c.c_wchar_p * 1)(str(path))
        return int(self.rm.RmRegisterResources(handle, 1, paths, 0, None, 0, None))

    def query(self, handle, capacity):
        c = self.c
        needed = c.c_uint32()
        count = c.c_uint32(capacity)
        reason = c.c_uint32()
        array = (self.ProcessInfo * capacity)() if capacity else None
        status = self.rm.RmGetList(handle, c.byref(needed), c.byref(count), array, c.byref(reason))
        rows = []
        if status == ERROR_SUCCESS and array is not None:
            for i in range(min(count.value, capacity)):
                row = array[i]
                rows.append(RMRow(int(row.process.pid), int(row.process.start.low), int(row.process.start.high),
                                  row.app_name, int(row.app_type)))
        return int(status), int(needed.value), rows, int(reason.value)

    def end(self, handle):
        return int(self.rm.RmEndSession(handle))

    def basename(self, row):
        c = self.c
        # Query-limited access only. Verify PID start time against RM's snapshot.
        handle = self.kernel.OpenProcess(0x1000, 0, row.pid)
        if not handle:
            return None
        try:
            start, end, kernel, user = (self.FileTime() for _ in range(4))
            if not self.kernel.GetProcessTimes(handle, c.byref(start), c.byref(end), c.byref(kernel), c.byref(user)):
                return None
            if (start.low, start.high) != (row.start_low, row.start_high):
                return None
            size = c.c_uint32(32768)
            buffer = c.create_unicode_buffer(size.value)
            if not self.kernel.QueryFullProcessImageNameW(handle, 0, buffer, c.byref(size)):
                return None
            return clean(os.path.basename(buffer.value)) or None
        finally:
            self.kernel.CloseHandle(handle)


def scan_windows(path: Path, *, adapter=None, cancelled=None):
    report = Report(str(path), "Windows", "Restart Manager")
    report.notes = [
        "Restart Manager reports applications/services using the registered file; this does not prove a specific exclusive lock or denied access mode.",
        "Process names are query-limited executable basenames when PID creation time still matches, otherwise Restart Manager labels.",
        "Only StartSession, RegisterResources, GetList and EndSession are used. No application is stopped or restarted.",
        "Restricted/system resources and rapidly changing processes may not appear in results.",
    ]
    def stopped():
        if cancelled and cancelled():
            report.complete = False
            report.cancelled = True
            return True
        return False

    if stopped():
        return report
    try:
        rm = adapter or RestartManager()
    except (OSError, AttributeError) as error:
        report.complete = False
        report.notes.append("Restart Manager unavailable: " + type(error).__name__)
        return report
    handle = None
    try:
        code, session = rm.start()
        if code != ERROR_SUCCESS:
            report.complete = False
            report.notes.append(f"Could not start read-only Restart Manager session (error {code}).")
            return report
        handle = session
        if stopped():
            return report
        code = rm.register(handle, path)
        if code != ERROR_SUCCESS:
            report.complete = False
            report.notes.append(f"Could not register selected file for inspection (error {code}).")
            return report
        if stopped():
            return report
        capacity = 0
        for _ in range(5):
            code, needed, rows, reason = rm.query(handle, capacity)
            if stopped():
                return report
            if code == ERROR_MORE_DATA:
                capacity = max(capacity + 1, needed)
                if capacity > MAX_RM_RESULTS:
                    report.complete = False
                    report.notes.append("Restart Manager result exceeds safety capacity.")
                    break
                continue
            if code != ERROR_SUCCESS:
                report.complete = False
                report.notes.append(f"Restart Manager list query failed (error {code}).")
                break
            if reason:
                report.notes.append("Restart Manager reported reboot-related resource flags; no action was taken.")
            seen = set()
            for row in rows:
                if stopped():
                    break
                identity = (row.pid, row.start_low, row.start_high)
                if identity in seen or row.pid <= 0:
                    continue
                seen.add(identity)
                try:
                    basename = rm.basename(row)
                except OSError:
                    basename = None
                fallback = clean(row.app_name)
                if ntpath.isabs(fallback):
                    fallback = ntpath.basename(fallback)
                label = basename or fallback or "Unknown"
                source = "Executable basename (PID start checked)" if basename else "Restart Manager application label"
                report.matches.append(ProcessEvidence(row.pid, label, source, ["Restart Manager: selected resource in use"]))
            break
        else:
            report.complete = False
            report.notes.append("Restart Manager list changed repeatedly; retry later.")
    except (OSError, AttributeError) as error:
        report.complete = False
        report.notes.append("Restart Manager operation unavailable: " + type(error).__name__)
    finally:
        if handle is not None:
            try:
                code = rm.end(handle)
                if code != ERROR_SUCCESS:
                    report.complete = False
                    report.notes.append(f"Read-only inspection session cleanup reported error {code}.")
            except OSError:
                report.complete = False
                report.notes.append("Read-only inspection session cleanup unavailable.")
    report.matches.sort(key=lambda evidence: evidence.pid or 0)
    return report


def inspect(path: Path, *, seconds=5.0, max_fds=MAX_FDS, cancelled=None, progress=None):
    path, info = selected_file(path)
    system = platform.system()
    if system == "Linux":
        report = scan_linux(path, info, seconds=seconds, max_fds=max_fds, cancelled=cancelled, progress=progress)
    elif system == "Windows":
        report = scan_windows(path, cancelled=cancelled)
    else:
        report = Report(str(path), system or "Unknown", "unsupported", notes=[
            "This operating system has no supported inspection backend. No lock state inferred."
        ], complete=False)
    try:
        later = path.lstat()
        if (later.st_dev, later.st_ino) != (info.st_dev, info.st_ino):
            report.complete = False
            report.notes.append("Selected path changed identity while being inspected; retry with the intended file.")
    except OSError:
        report.complete = False
        report.notes.append("Selected path is no longer available; evidence is historical.")
    return report


def format_report(report):
    lines = [f"File: {report.path}", f"Backend: {report.platform} / {report.backend}",
             f"Evidence rows: {len(report.matches)} · {'Finished in available scope' if report.complete else 'Incomplete visibility'}"]
    for row in report.matches:
        pid = str(row.pid) if row.pid is not None else "Unknown"
        lines.append(f"[PID {pid}] {row.name} ({row.name_source})")
        lines.extend("  " + item for item in row.evidence)
        if row.matching_fds:
            lines.append(f"  Matching descriptors: {row.matching_fds}")
    if not report.matches:
        lines.append("No matching process-use evidence observed; this does not prove the file is unlocked.")
    lines.extend("Note: " + note for note in report.notes)
    lines.append("If you recognize an application, save work and close it normally yourself. No processes or files are modified.")
    return "\n".join(lines)
