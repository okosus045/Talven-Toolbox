from __future__ import annotations

import hashlib
import os
import stat
import struct
import unicodedata
from bisect import bisect_left, bisect_right
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

FONT_EXT = {".ttf", ".otf", ".ttc", ".otc", ".woff", ".woff2"}
MAX_FILE = 64 * 1024 * 1024
MAX_TABLE = 16 * 1024 * 1024
MAX_ENTRIES = 30_000
MAX_SAMPLE = 4096
MAX_FACES = 64
SFNT = {b"\x00\x01\x00\x00", b"OTTO", b"true", b"typ1"}
NAME_IDS = {1, 2, 4, 5, 6, 16, 17}
SKIP_DIRS = {".git", ".hg", ".svn", ".ssh", ".gnupg", ".aws", ".azure", ".kube"}

@dataclass
class Face:
    index: int
    family: str = "Unknown"
    style: str = "Unknown"
    full_name: str = ""
    version: str = ""
    postscript_name: str = ""
    glyph_count: int | None = None
    covered: list[int] = field(default_factory=list)
    missing: list[int] = field(default_factory=list)
    unknown: list[int] = field(default_factory=list)
    axes: list[dict] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

@dataclass
class FontFile:
    path: str
    size: int
    sha256: str | None = None
    format: str = "Unknown"
    faces: list[Face] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

@dataclass
class Report:
    files: list[FontFile] = field(default_factory=list)
    requested: list[int] = field(default_factory=list)
    excluded: list[int] = field(default_factory=list)
    duplicates: list[list[str]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    visited: int = 0
    skipped: int = 0
    truncated: bool = False
    cancelled: bool = False

    def as_dict(self):
        return asdict(self)


def clean(text, limit=200):
    return "".join(character for character in str(text) if character.isprintable())[:limit].strip()


def codepoints(sample: str):
    if len(sample) > MAX_SAMPLE:
        raise ValueError(f"Sample exceeds {MAX_SAMPLE} characters.")
    requested, excluded = [], []
    seen = set()
    for c in sample:
        cp = ord(c)
        if cp in seen:
            continue
        seen.add(cp)
        if unicodedata.category(c) in {"Cc", "Cf", "Cs"} or 0xfe00 <= cp <= 0xfe0f or 0xe0100 <= cp <= 0xe01ef:
            excluded.append(cp)
        else:
            requested.append(cp)
    return requested, excluded


def open_regular(path: Path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
        raise ValueError("Not a regular local file.")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    fd = os.open(path, flags)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("Not a regular file.")
        return os.fdopen(fd, "rb", buffering=0)
    except BaseException:
        os.close(fd)
        raise


def read_at(stream, offset, length, total):
    if offset < 0 or length < 0 or offset > total or length > total - offset:
        raise ValueError("Font table extends outside file.")
    stream.seek(offset)
    data = stream.read(length)
    if len(data) != length:
        raise ValueError("Unexpected end of font file.")
    return data


def u16(data, p):
    return struct.unpack_from(">H", data, p)[0]


def s16(data, p):
    return struct.unpack_from(">h", data, p)[0]


def u32(data, p):
    return struct.unpack_from(">I", data, p)[0]


def tables_at(stream, offset, size):
    header = read_at(stream, offset, 12, size)
    if header[:4] not in SFNT:
        raise ValueError("Unsupported SFNT face header.")
    count = u16(header, 4)
    if count > 256:
        raise ValueError("SFNT directory exceeds 256-table safety limit.")
    records = read_at(stream, offset + 12, 16 * count, size)
    tables = {}
    for i in range(count):
        tag, _checksum, at, length = struct.unpack_from(">4sIII", records, i * 16)
        if at > size or length > size - at:
            raise ValueError(f"Table {tag!r} extends outside file.")
        if tag in tables:
            raise ValueError("Duplicate SFNT table tag.")
        tables[tag] = (at, length)
    return tables


def get_table(stream, table, size):
    if table is None:
        return None
    offset, length = table
    if length > MAX_TABLE:
        raise ValueError("Metadata table exceeds 16 MiB safety limit.")
    return read_at(stream, offset, length, size)


def read_names(data: bytes):
    if len(data) < 6:
        raise ValueError("Name table too short.")
    version, count, start = struct.unpack_from(">HHH", data)
    if version not in {0, 1} or count > 4096 or 6 + 12 * count > len(data) or start > len(data):
        raise ValueError("Invalid name table bounds.")
    names = {}
    for i in range(count):
        platform, encoding, lang, name, length, offset = struct.unpack_from(">6H", data, 6 + 12 * i)
        if name not in NAME_IDS or start + offset + length > len(data):
            continue
        raw = data[start + offset:start + offset + length]
        try:
            if platform in {0, 3}:
                text = raw.decode("utf-16be")
                rank = 0 if platform == 3 and lang == 0x409 else 1 if platform == 0 else 2
            elif platform == 1 and encoding == 0:
                text = raw.decode("mac_roman")
                rank = 3 if lang == 0 else 4
            else:
                continue
        except UnicodeError:
            continue
        text = clean(text)
        if text and (name not in names or rank < names[name][0]):
            names[name] = (rank, text)
    return {k: v[1] for k, v in names.items()}


def cmap_subtable(data, fmt, requested, glyph_count):
    def valid(glyph):
        return glyph > 0 and glyph <= 0xffff and (glyph_count is None or glyph < glyph_count)
    mapped = set()
    if fmt in {0, 4, 6}:
        if len(data) < 4:
            raise ValueError("Truncated cmap subtable.")
        length = u16(data, 2)
    elif fmt in {10, 12, 13}:
        if len(data) < 8:
            raise ValueError("Truncated cmap subtable.")
        length = u32(data, 4)
    else:
        raise ValueError(f"Unsupported Unicode cmap format {fmt}.")
    if length > len(data):
        raise ValueError("cmap length exceeds available bytes.")
    data = data[:length]
    if fmt == 0:
        if length < 262:
            raise ValueError("Invalid cmap format 0 length.")
        for cp in requested:
            if cp < 256 and valid(data[6 + cp]):
                mapped.add(cp)
    elif fmt == 4:
        if length < 16:
            raise ValueError("Invalid cmap format 4 length.")
        doubled = u16(data, 6)
        segments = doubled // 2
        if not 1 <= segments <= 8192 or doubled % 2:
            raise ValueError("Invalid cmap segment count.")
        ends_offset = 14
        starts_offset = ends_offset + segments * 2 + 2
        deltas_offset = starts_offset + segments * 2
        ranges_offset = deltas_offset + segments * 2
        array_offset = ranges_offset + segments * 2
        if array_offset > length:
            raise ValueError("Truncated cmap format 4 arrays.")
        ends = list(struct.unpack_from(">" + "H" * segments, data, ends_offset))
        starts = list(struct.unpack_from(">" + "H" * segments, data, starts_offset))
        if any(starts[i] > ends[i] or (i and starts[i] <= ends[i-1]) for i in range(segments)):
            raise ValueError("Overlapping or unsorted cmap format 4 segments.")
        for cp in requested:
            if cp > 0xffff:
                continue
            index = bisect_left(ends, cp)
            if index >= segments or cp < starts[index]:
                continue
            delta = s16(data, deltas_offset + 2 * index)
            position = ranges_offset + 2 * index
            offset = u16(data, position)
            if offset == 0:
                glyph = (cp + delta) & 0xffff
            else:
                glyph_pos = position + offset + (cp - starts[index]) * 2
                if glyph_pos < array_offset or glyph_pos + 2 > length:
                    raise ValueError("Unsafe cmap format 4 glyph offset.")
                glyph = u16(data, glyph_pos)
                if glyph:
                    glyph = (glyph + delta) & 0xffff
            if valid(glyph):
                mapped.add(cp)
    elif fmt == 6:
        if length < 10:
            raise ValueError("Truncated cmap format 6.")
        start, count = u16(data, 6), u16(data, 8)
        if 10 + count * 2 > length:
            raise ValueError("cmap format 6 glyph array truncated.")
        for cp in requested:
            if start <= cp < start + count and valid(u16(data, 10 + (cp - start) * 2)):
                mapped.add(cp)
    elif fmt == 10:
        if length < 20:
            raise ValueError("Truncated cmap format 10.")
        start, count = u32(data, 12), u32(data, 16)
        if count > 0x110000 or start > 0x10ffff or start + count > 0x110000 or 20 + count * 2 > length:
            raise ValueError("Invalid cmap format 10 range.")
        for cp in requested:
            if start <= cp < start + count and valid(u16(data, 20 + (cp - start) * 2)):
                mapped.add(cp)
    elif fmt in {12, 13}:
        if length < 16:
            raise ValueError("Truncated cmap group header.")
        groups = u32(data, 12)
        if groups > 200000 or 16 + 12 * groups > length:
            raise ValueError("cmap group count exceeds bounds.")
        starts = []
        previous = -1
        for i in range(groups):
            start, end, _ = struct.unpack_from(">III", data, 16 + 12 * i)
            if start <= previous or end < start or end > 0x10ffff:
                raise ValueError("Invalid cmap group range or ordering.")
            starts.append(start)
            previous = end
        for cp in requested:
            idx = bisect_right(starts, cp) - 1
            if idx >= 0:
                start, end, glyph = struct.unpack_from(">III", data, 16 + 12 * idx)
                if cp <= end:
                    if fmt == 12:
                        glyph += cp - start
                    if valid(glyph):
                        mapped.add(cp)
    return mapped


def read_cmap(data, requested, glyph_count):
    if len(data) < 4 or u16(data, 0) != 0:
        raise ValueError("Invalid cmap header.")
    count = u16(data, 2)
    if count > 128 or 4 + 8 * count > len(data):
        raise ValueError("cmap subtable directory exceeds bounds.")
    mapped = set()
    notes = []
    offsets = set()
    completed = 0
    for i in range(count):
        platform, encoding, pos = struct.unpack_from(">HHI", data, 4 + 8 * i)
        if platform != 0 and not (platform == 3 and encoding in {1, 10}):
            continue
        if pos in offsets:
            continue
        offsets.add(pos)
        if pos + 2 > len(data):
            notes.append("Invalid Unicode cmap offset.")
            continue
        fmt = u16(data, pos)
        if fmt == 14:
            continue  # variation selectors deliberately excluded
        try:
            mapped.update(cmap_subtable(memoryview(data)[pos:], fmt, requested, glyph_count))
            completed += 1
        except (ValueError, struct.error) as error:
            notes.append(str(error))
    if not completed:
        notes.append("No supported Unicode cmap subtable could be checked.")
    not_mapped = [cp for cp in requested if cp not in mapped]
    return [cp for cp in requested if cp in mapped], [] if notes else not_mapped, not_mapped if notes else [], notes


def enrich_fonttools(stream, face: Face, face_index: int):
    """Optional enrichment limited to fvar; does not parse the cmap through fontTools."""
    try:
        from fontTools.ttLib import TTFont
    except ImportError:
        face.notes.append("Optional fontTools unavailable; variable-axis details are unknown.")
        return
    try:
        # Keep the caller's file object open if fontTools closes its own reader.
        fd = os.dup(stream.fileno())
        with os.fdopen(fd, "rb") as copy:
            copy.seek(0)
            font = TTFont(copy, lazy=True, fontNumber=face_index)
            try:
                if "fvar" in font:
                    axes = font["fvar"].axes
                    if len(axes) > 64:
                        raise ValueError("Too many variation axes.")
                    face.axes = [dict(tag=clean(axis.axisTag, 4), minimum=float(axis.minValue),
                                      default=float(axis.defaultValue), maximum=float(axis.maxValue)) for axis in axes]
            finally:
                font.close()
    except Exception as error:
        face.notes.append("Optional fontTools enrichment failed: " + type(error).__name__)


def inspect_file(path: Path, requested: list[int], use_fonttools=False, cancelled=None):
    item = FontFile(str(path), 0)
    try:
        with open_regular(path) as stream:
            before = os.fstat(stream.fileno())
            item.size = before.st_size
            if item.size > MAX_FILE:
                item.notes.append("File above 64 MiB limit; neither hash nor metadata checked.")
                return item
            digest = hashlib.sha256()
            remaining = item.size
            while remaining:
                if cancelled and cancelled():
                    item.notes.append("File inspection cancelled.")
                    return item
                block = stream.read(min(1024 * 1024, remaining))
                if not block:
                    item.notes.append("Font shortened while hashing; results discarded.")
                    return item
                digest.update(block)
                remaining -= len(block)
            after_hash = os.fstat(stream.fileno())
            if (before.st_size, before.st_mtime_ns) != (after_hash.st_size, after_hash.st_mtime_ns):
                item.notes.append("Font changed while hashing; results discarded.")
                return item
            item.sha256 = digest.hexdigest()
            stream.seek(0)
            header = stream.read(12)
            if header[:4] in (b"wOFF", b"wOF2"):
                item.format = "WOFF2" if header[:4] == b"wOF2" else "WOFF"
                item.notes.append("Compressed web-font metadata is not expanded; exact hash only.")
                return item
            if len(header) < 12:
                item.notes.append("Truncated font header.")
                return item
            if header[:4] == b"ttcf":
                item.format = "Collection"
                count = u32(header, 8)
                if not 1 <= count <= MAX_FACES:
                    raise ValueError("Collection face count exceeds safe bounds.")
                offsets = list(struct.unpack(">" + "I" * count, read_at(stream, 12, count * 4, item.size)))
            elif header[:4] in SFNT:
                item.format = "OpenType/CFF" if header[:4] == b"OTTO" else "TrueType/SFNT"
                offsets = [0]
            else:
                item.notes.append("Unsupported or unrecognized font signature; exact hash only.")
                return item
            for index, offset in enumerate(offsets):
                if cancelled and cancelled():
                    item.notes.append("Inspection cancelled before all faces were read.")
                    break
                face = Face(index)
                item.faces.append(face)
                try:
                    tables = tables_at(stream, offset, item.size)
                    name_table = get_table(stream, tables.get(b"name"), item.size)
                    if name_table is not None:
                        names = read_names(name_table)
                        face.family = names.get(16, names.get(1, "Unknown"))
                        face.style = names.get(17, names.get(2, "Unknown"))
                        face.full_name = names.get(4, "")
                        face.version = names.get(5, "")
                        face.postscript_name = names.get(6, "")
                    else:
                        face.notes.append("Font name table missing.")
                    maxp = tables.get(b"maxp")
                    if maxp and maxp[1] >= 6:
                        face.glyph_count = u16(read_at(stream, maxp[0], 6, item.size), 4)
                    cmap = get_table(stream, tables.get(b"cmap"), item.size)
                    if cmap is not None:
                        face.covered, face.missing, face.unknown, notes = read_cmap(cmap, requested, face.glyph_count)
                        face.notes.extend(notes)
                    else:
                        face.unknown = list(requested)
                        face.notes.append("Unicode cmap table missing.")
                    if use_fonttools and b"fvar" in tables:
                        if tables[b"fvar"][1] <= 1024 * 1024:
                            enrich_fonttools(stream, face, index)
                        else:
                            face.notes.append("Variable-axis table exceeds optional enrichment budget.")
                except (ValueError, OSError, struct.error, OverflowError) as error:
                    face.unknown = [cp for cp in requested if cp not in face.covered]
                    face.missing = []
                    face.notes.append(str(error))
            after = os.fstat(stream.fileno())
            if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                item.sha256 = None
                item.faces = []
                item.notes.append("Font changed during inspection; results discarded.")
    except (ValueError, OSError, struct.error, OverflowError) as error:
        item.notes.append(str(error))
    return item


def scan(paths: list[Path], sample: str, *, max_entries=MAX_ENTRIES, use_fonttools=False,
         cancelled: Callable[[], bool] | None = None, progress: Callable[[int], None] | None = None):
    if not paths:
        raise ValueError("Select one or more local font files or directories.")
    if not 1 <= max_entries <= 300000:
        raise ValueError("Entry limit must be from 1 to 300,000.")
    requested, excluded = codepoints(sample)
    report = Report(requested=requested, excluded=excluded, notes=[
        "Unicode cmap coverage is scalar-codepoint mapping evidence, not visual shaping, glyph quality, or rendering.",
        "Controls, formatting characters and variation selectors are excluded from coverage.",
        "Duplicate groups require exactly matching SHA-256 file bytes, not just matching font names.",
    ])
    if use_fonttools:
        try:
            import fontTools  # noqa: F401
            report.notes.append("Optional fontTools variable-axis enrichment enabled.")
        except ImportError:
            report.notes.append("Optional fontTools unavailable. Built-in SFNT metadata and coverage still work.")
    stack = [p.absolute() for p in paths]
    seen = set()
    while stack:
        if cancelled and cancelled():
            report.cancelled = True
            break
        if report.visited >= max_entries:
            report.truncated = True
            break
        path = stack.pop()
        identity = os.path.normcase(os.path.abspath(path))
        if identity in seen:
            continue
        seen.add(identity)
        report.visited += 1
        if progress and report.visited % 20 == 0:
            progress(report.visited)
        try:
            info = path.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
                report.skipped += 1
                continue
            if stat.S_ISDIR(info.st_mode):
                if path.parent == path or path.name.casefold() in SKIP_DIRS:
                    report.skipped += 1
                    continue
                with os.scandir(path) as entries:
                    for entry in entries:
                        # Keep pending traversal memory bounded too.
                        if len(stack) + report.visited >= max_entries:
                            report.truncated = True
                            break
                        stack.append(Path(entry.path))
            elif stat.S_ISREG(info.st_mode) and path.suffix.casefold() in FONT_EXT:
                report.files.append(inspect_file(path, requested, use_fonttools, cancelled))
                if cancelled and cancelled():
                    report.cancelled = True
                    break
        except (OSError, ValueError):
            report.skipped += 1
    groups = {}
    for file in report.files:
        if file.sha256:
            groups.setdefault(file.sha256, []).append(file.path)
    report.duplicates = [sorted(group) for group in groups.values() if len(group) > 1]
    report.duplicates.sort()
    report.files.sort(key=lambda f: f.path.casefold())
    return report


def cp_label(cp):
    return f"U+{cp:04X} {chr(cp)}"


def format_report(report: Report):
    lines = [f"Font files: {len(report.files)} · Sample scalars: {len(report.requested)} · Duplicate groups: {len(report.duplicates)}"]
    for file in report.files:
        lines.append(f"\n{file.path} ({file.format}, {file.size:,} bytes)")
        if file.sha256:
            lines.append(f"  SHA-256: {file.sha256}")
        for note in file.notes:
            lines.append(f"  Note: {note}")
        for face in file.faces:
            lines.append(f"  [{face.index}] {face.family} / {face.style} · {len(face.covered)}/{len(report.requested)} mapped")
            if face.missing:
                lines.append("    Missing: " + ", ".join(cp_label(cp) for cp in face.missing))
            if face.unknown:
                lines.append("    Unknown: " + ", ".join(cp_label(cp) for cp in face.unknown))
            for note in face.notes:
                lines.append("    Note: " + note)
            for axis in face.axes:
                lines.append(f"    Axis {axis['tag']}: {axis['minimum']} .. {axis['maximum']} (default {axis['default']})")
    for group in report.duplicates:
        lines.append("\nExact duplicates: " + " | ".join(group))
    if report.cancelled or report.truncated:
        lines.append("WARNING: partial inventory.")
    lines.extend("Note: " + note for note in report.notes)
    return "\n".join(lines)
