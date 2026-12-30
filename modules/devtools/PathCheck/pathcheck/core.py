from __future__ import annotations

import os
import re
import stat
import unicodedata
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

MAX_ENTRIES = 100_000
MAX_DEPTH = 64
DEFAULT_PREFIX = 12  # UTF-16 units of a representative destination prefix
FORBIDDEN = set('<>:"/\\|?*')
RESERVED = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"} | {
    prefix + digit for prefix in ("COM", "LPT") for digit in "123456789¹²³"
}

@dataclass
class Finding:
    path: str
    kind: str
    message: str
    suggested_name: str | None = None
    related: list[str] = field(default_factory=list)

@dataclass
class Report:
    root: str
    destination_prefix_units: int
    findings: list[Finding] = field(default_factory=list)
    entries: int = 0
    directories: int = 0
    files: int = 0
    excluded: int = 0
    collisions: int = 0
    cancelled: bool = False
    truncated: bool = False

    def as_dict(self):
        return asdict(self)


def utf16_units(text):
    return len(text.encode("utf-16-le", errors="surrogatepass")) // 2


def utf8_bytes(text):
    return len(text.encode("utf-8", errors="surrogatepass"))


def display_component(text):
    return "".join(c if c.isprintable() else f"\\u{ord(c):04x}" for c in text)


def display_path(parts):
    return "/".join(display_component(p) for p in parts) or "."


def portable_key(name):
    # A conservative delivery key, not an exact emulation of platform collation.
    return unicodedata.normalize("NFC", name.rstrip(" .")).casefold()


def reserved_name(name):
    # Windows device basenames are reserved even when followed by an extension.
    basename = name.rstrip(" .").split(".", 1)[0].rstrip(" ").upper()
    return basename in RESERVED


def invalid_char(char):
    return char in FORBIDDEN or ord(char) < 32 or unicodedata.category(char) == "Cs"


def fits(text, units, byte_limit=255):
    return utf16_units(text) <= units and utf8_bytes(text) <= byte_limit


def trim_to(text, units, byte_limit):
    output = []
    used16 = used8 = 0
    for char in text:
        c16, c8 = utf16_units(char), utf8_bytes(char)
        if used16 + c16 > units or used8 + c8 > byte_limit:
            break
        output.append(char)
        used16 += c16
        used8 += c8
    return "".join(output)


def split_ext(name):
    stem, sep, ext = name.rpartition(".")
    if sep and stem and ext and utf16_units(ext) <= 16 and utf8_bytes(ext) <= 24:
        return stem, "." + ext
    return name, ""


def shortened(name, units=255, byte_limit=255, suffix=""):
    if units < 1 or byte_limit < 1:
        return None
    stem, ext = split_ext(name)
    if not fits(suffix + ext + "_", units, byte_limit):
        ext = ""
        stem = name
    suffix_units, suffix_bytes = utf16_units(suffix + ext), utf8_bytes(suffix + ext)
    if suffix_units >= units or suffix_bytes >= byte_limit:
        return None
    stem = trim_to(stem, units - suffix_units, byte_limit - suffix_bytes).rstrip(" .") or "_"
    candidate = (stem + suffix + ext).rstrip(" .")
    if reserved_name(candidate):
        stem = trim_to("_" + stem, units - suffix_units, byte_limit - suffix_bytes).rstrip(" .")
        candidate = (stem + suffix + ext).rstrip(" .")
    if not candidate or reserved_name(candidate) or not fits(candidate, units, byte_limit):
        return None
    return candidate


def sanitized(name, units=255, byte_limit=255):
    normalized = unicodedata.normalize("NFC", name)
    value = "".join("_" if invalid_char(c) else c for c in normalized).rstrip(" .")
    if not value:
        value = "unnamed"
    if reserved_name(value):
        value = "_" + value
    return shortened(value, units, byte_limit)


def portability_findings(name, parent, prefix_units):
    relative = parent + (name,)
    path = display_path(relative)
    findings = []
    if any(c in FORBIDDEN or ord(c) < 32 for c in name):
        findings.append(Finding(path, "WINDOWS_INVALID_CHAR", "Windows does not normally accept this name's reserved character or control character."))
    if any(unicodedata.category(c) == "Cs" for c in name):
        findings.append(Finding(path, "NON_UNICODE_NAME", "Filename contains an unpaired surrogate/non-UTF-8 byte; portability is uncertain."))
    if name.endswith((" ", ".")):
        findings.append(Finding(path, "WINDOWS_TRAILING", "Trailing spaces or dots can be stripped or rejected by Windows APIs."))
    if reserved_name(name):
        findings.append(Finding(path, "WINDOWS_DEVICE_NAME", "Basename is a reserved Windows device name, even with an extension."))
    if unicodedata.normalize("NFC", name) != name:
        findings.append(Finding(path, "NON_NFC", "Name is not NFC-normalized; filesystems can normalize Unicode differently."))
    if utf16_units(name) > 255:
        findings.append(Finding(path, "WINDOWS_COMPONENT_LENGTH", "Component exceeds 255 UTF-16 code units."))
    if utf8_bytes(name) > 255:
        findings.append(Finding(path, "UTF8_COMPONENT_LENGTH", "Component exceeds 255 UTF-8 bytes (a common POSIX limit)."))
    relative_units = sum(utf16_units(part) for part in relative) + len(relative) - 1
    if prefix_units + relative_units >= 260:
        findings.append(Finding(path, "WINDOWS_LEGACY_LENGTH",
            f"Estimated destination path uses {prefix_units + relative_units} UTF-16 units, beyond legacy 259-unit visible path length. Long-path-aware apps may work."))
    relative_bytes = sum(utf8_bytes(part) for part in relative) + len(relative) - 1
    if relative_bytes >= 4096:
        findings.append(Finding(path, "POSIX_PATH_LENGTH",
            "Relative path alone exceeds a common 4095-byte visible path limit; destination behavior varies."))
    return findings


def audit_names(names: list[str], parent: tuple[str, ...] = (), prefix_units=DEFAULT_PREFIX):
    """Audit sibling names and allocate conservative non-colliding suggestions."""
    unique = sorted(set(names), key=lambda value: (portable_key(value), value))
    grouped = {}
    for name in unique:
        grouped.setdefault(portable_key(name), []).append(name)
    collisions = 0
    by_name = {}
    for name in unique:
        by_name[name] = portability_findings(name, parent, prefix_units)
    for group in grouped.values():
        if len(group) < 2:
            continue
        collisions += 1
        nfc_counts = Counter(unicodedata.normalize("NFC", value) for value in group)
        case_counts = Counter(value.casefold() for value in group)
        preview = group[:17]
        for name in group:
            siblings = [display_component(other) for other in preview if other != name][:16]
            if nfc_counts[unicodedata.normalize("NFC", name)] > 1:
                kind = "NFC_COLLISION"
                message = "Different sibling names become identical after Unicode NFC normalization."
            elif case_counts[name.casefold()] > 1:
                kind = "CASE_COLLISION"
                message = "Sibling names conflict under conservative case-insensitive comparison."
            else:
                kind = "PORTABLE_COLLISION"
                message = "Sibling names conflict after NFC/case-fold/trailing-dot normalization."
            if len(group) > 17:
                message += f" Group has {len(group)} entries; first 16 conflicts shown."
            by_name[name].append(Finding(display_path(parent + (name,)), kind, message, related=siblings))
    # Preserve all original sibling keys (even ones likely to change). A proposal
    # never claims a key held by a different original sibling or earlier suggestion.
    used = set(grouped)
    allocated = set()
    next_suffix = {}
    parent_units = sum(utf16_units(p) for p in parent) + len(parent)
    max_units = min(255, 259 - prefix_units - parent_units)
    parent_bytes = sum(utf8_bytes(p) for p in parent) + len(parent)
    max_bytes = min(255, 4095 - parent_bytes)
    for name in unique:
        rows = by_name[name]
        if not rows:
            continue
        candidate = sanitized(name, max_units, max_bytes)
        key = portable_key(name)
        leader = grouped[key][0] == name

        def available(value):
            if not value:
                return False
            ck = portable_key(value)
            return ck not in allocated and (ck not in used or (ck == key and leader))

        if candidate == name and leader:
            # First portable spelling can be retained; other collision members
            # receive distinct suggestions. Length issues may still need a shorter root.
            candidate = None
        elif not available(candidate):
            base = sanitized(name, max_units, max_bytes)
            candidate = None
            if base:
                base_key = portable_key(base)
                start = next_suffix.get(base_key, 2)
                for index in range(start, start + 1000):
                    proposal = shortened(base, max_units, max_bytes, suffix=f"_{index}")
                    if not proposal:
                        break
                    if available(proposal):
                        candidate = proposal
                        next_suffix[base_key] = index + 1
                        break
        if candidate:
            allocated.add(portable_key(candidate))
        for row in rows:
            row.suggested_name = candidate
    return [row for name in unique for row in by_name[name]], collisions


def audit(root: Path, *, prefix_units=DEFAULT_PREFIX, max_entries=MAX_ENTRIES, max_depth=MAX_DEPTH,
          cancelled: Callable[[], bool] | None = None, progress: Callable[[int], None] | None = None):
    if not 0 <= prefix_units <= 259:
        raise ValueError("Destination prefix length must be 0–259 UTF-16 units.")
    if not 1 <= max_entries <= 1_000_000 or not 1 <= max_depth <= 256:
        raise ValueError("Scan bounds outside supported range.")
    root = root.absolute()
    info = root.lstat()
    if not stat.S_ISDIR(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
        raise ValueError("Choose an existing real directory, not a symlink or reparse point.")
    if root.parent == root:
        raise ValueError("Choose a delivery folder, not an entire filesystem.")
    report = Report(str(root), prefix_units)
    stack = [(root, ())]
    while stack and not (report.cancelled or report.truncated):
        directory, parent = stack.pop()
        if cancelled and cancelled():
            report.cancelled = True
            break
        children = []
        folders = []
        try:
            current_info = directory.lstat()
            if not stat.S_ISDIR(current_info.st_mode) or getattr(current_info, "st_file_attributes", 0) & 0x400:
                report.excluded += 1
                report.findings.append(Finding(display_path(parent), "LINK_OR_REPARSE",
                    "Directory changed into a link/reparse point before inspection; not traversed."))
                continue
            with os.scandir(directory) as entries:
                for entry in entries:
                    if cancelled and cancelled():
                        report.cancelled = True
                        break
                    if report.entries >= max_entries:
                        report.truncated = True
                        break
                    report.entries += 1
                    if progress and report.entries % 100 == 0:
                        progress(report.entries)
                    names = parent + (entry.name,)
                    shown = display_path(names)
                    children.append(entry.name)
                    try:
                        info = entry.stat(follow_symlinks=False)
                        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
                            report.excluded += 1
                            report.findings.append(Finding(shown, "LINK_OR_REPARSE",
                                "Symbolic link or reparse point may not survive copying/archive extraction; target was not read."))
                        elif stat.S_ISDIR(info.st_mode):
                            report.directories += 1
                            if len(names) >= max_depth:
                                report.excluded += 1
                                report.findings.append(Finding(shown, "DEPTH_LIMIT",
                                    "Directory depth limit reached; descendants not audited."))
                            else:
                                folders.append((Path(entry.path), names))
                        elif stat.S_ISREG(info.st_mode):
                            report.files += 1
                        else:
                            report.excluded += 1
                            report.findings.append(Finding(shown, "SPECIAL_ENTRY",
                                "Not a regular file or directory; target format may not represent this entry."))
                    except OSError:
                        report.excluded += 1
                        report.findings.append(Finding(shown, "UNREADABLE_ENTRY", "Could not read entry metadata."))
        except OSError:
            report.excluded += 1
            report.findings.append(Finding(display_path(parent), "UNREADABLE_DIRECTORY", "Directory entries were unavailable."))
        rows, collisions = audit_names(children, parent, prefix_units)
        report.findings.extend(rows)
        report.collisions += collisions
        stack.extend(folders)
    report.findings.sort(key=lambda f: (f.path.casefold(), f.kind))
    return report


def format_report(report):
    lines = [f"Root: {report.root}", f"Entries: {report.entries:,} · Files: {report.files:,} · Directories: {report.directories:,}",
             f"Findings: {len(report.findings):,} · Potential collision groups: {report.collisions:,} · Unchecked/excluded: {report.excluded:,}"]
    for row in report.findings:
        lines.append(f"[{row.kind}] {row.path}")
        lines.append("  " + row.message)
        if row.suggested_name:
            lines.append("  Suggested basename: " + display_component(row.suggested_name))
        if row.related:
            lines.append("  Conflicting sibling names: " + ", ".join(row.related))
    if report.cancelled or report.truncated:
        lines.append("WARNING: inventory stopped early; results incomplete.")
    lines.append("Suggestions only. No files are read, opened, renamed, moved, or deleted.")
    return "\n".join(lines)
