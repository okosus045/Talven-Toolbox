"""Bounded file identification and structural checks. No application is launched."""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import struct
import zipfile
import zlib
from dataclasses import asdict, dataclass, field
from pathlib import Path

PROBE_BYTES = 64 * 1024
CHECK_LIMIT = 32 * 1024 * 1024
FORMATS = {
    "PNG": ((".png",), "Image viewer / Paint"),
    "JPEG": ((".jpg", ".jpeg", ".jpe", ".jfif"), "Image viewer / Paint"),
    "GIF": ((".gif",), "Image viewer / browser"),
    "WebP": ((".webp",), "Image viewer / browser"),
    "BMP": ((".bmp", ".dib"), "Image viewer / Paint"),
    "PDF": ((".pdf",), "PDF reader"),
    "ZIP": ((".zip",), "Archive manager"),
    "DOCX": ((".docx",), "Word / LibreOffice Writer"),
    "XLSX": ((".xlsx",), "Excel / LibreOffice Calc"),
    "PPTX": ((".pptx",), "PowerPoint / LibreOffice Impress"),
    "WAV": ((".wav", ".wave"), "Audio player"),
    "JSON": ((".json",), "Text editor"),
    "Text": ((".txt", ".md", ".csv", ".log", ".ini", ".cfg", ".conf", ".toml", ".yaml", ".yml",
              ".xml", ".html", ".htm", ".css", ".js", ".ts", ".py", ".rs", ".c", ".cpp", ".h",
              ".java", ".sh", ".bat", ".cmd", ".ps1", ".rtf"), "Text editor (not execution)"),
    "PE executable": ((".exe", ".dll", ".sys", ".scr"), "Executable; do not launch merely because the signature matches"),
    "ELF executable": (("", ".so", ".elf", ".bin"), "Executable; do not launch merely because the signature matches"),
}

@dataclass
class Diagnosis:
    path: str
    size: int
    format: str = "Unknown"
    extension: str = ""
    expected: list[str] = field(default_factory=list)
    status: str = "unknown"
    application: str = ""
    facts: list[str] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)
    extension_mismatch: bool = False
    copy_allowed: bool = False

    def as_dict(self):
        return asdict(self)


def open_regular(path: Path):
    # Reject symbolic links and special files. Caller chooses an explicit file.
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    if path.is_symlink() or not path.is_file():
        raise ValueError("Choose a regular file, not a link or directory.")
    fd = os.open(path, flags)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("Not a regular file.")
        return os.fdopen(fd, "rb")
    except BaseException:
        os.close(fd)
        raise


def issue(report, description):
    report.issues.append(description)
    report.status = "suspect"


def partial(report, description):
    report.facts.append(description)
    if report.status != "suspect":
        report.status = "partial"


def parse_png(stream, report):
    stream.seek(8)
    idat = False
    end = False
    first = True
    while stream.tell() < report.size:
        header = stream.read(8)
        if len(header) != 8:
            issue(report, "PNG chunk header truncated.")
            break
        length, kind = struct.unpack(">I4s", header)
        if length > report.size - stream.tell() - 4:
            issue(report, "PNG chunk extends beyond file.")
            break
        crc = zlib.crc32(kind)
        left = length
        sample = bytearray()
        while left:
            block = stream.read(min(left, 65536))
            if not block:
                issue(report, "PNG chunk data truncated.")
                return
            if len(sample) < 32:
                sample.extend(block[:32 - len(sample)])
            crc = zlib.crc32(block, crc)
            left -= len(block)
        check = stream.read(4)
        if len(check) != 4 or crc != struct.unpack(">I", check)[0]:
            issue(report, f"PNG chunk CRC mismatch ({kind.decode('ascii', 'replace')}).")
        if first:
            if kind != b"IHDR" or length != 13:
                issue(report, "Missing or invalid first IHDR chunk.")
            else:
                width, height = struct.unpack_from(">II", sample)
                report.facts.append(f"Dimensions: {width} × {height}")
                if not width or not height:
                    issue(report, "Zero image dimensions.")
            first = False
        if kind == b"IDAT":
            idat = True
        if kind == b"IEND":
            if length:
                issue(report, "IEND must have zero data length.")
            end = True
            if stream.tell() != report.size:
                issue(report, "Trailing bytes after IEND.")
            break
    if not idat:
        issue(report, "No IDAT image data chunk.")
    if not end:
        issue(report, "No IEND chunk.")
    if report.status == "recognized":
        report.facts.append("PNG chunk boundaries and CRCs validated; pixels were not decoded.")


def parse_jpeg(stream, report, tail):
    stream.seek(2)
    found_sos = False
    found_sof = False
    limit = min(report.size, CHECK_LIMIT)
    while stream.tell() < limit:
        if stream.read(1) != b"\xff":
            issue(report, "Expected JPEG marker before image scan.")
            break
        marker = stream.read(1)
        while marker == b"\xff":
            marker = stream.read(1)
        if not marker:
            issue(report, "JPEG marker truncated.")
            break
        if marker == b"\xd9":
            break
        if marker in (b"\x00", b"\xd8") or 0xd0 <= marker[0] <= 0xd7 or marker == b"\x01":
            issue(report, "Unexpected standalone JPEG marker before scan.")
            break
        raw_length = stream.read(2)
        if len(raw_length) != 2:
            issue(report, "JPEG segment length truncated.")
            break
        length = struct.unpack(">H", raw_length)[0]
        if length < 2 or stream.tell() + length - 2 > report.size:
            issue(report, "Invalid JPEG segment length.")
            break
        code = marker[0]
        if code in {0xc0, 0xc1, 0xc2, 0xc3, 0xc5, 0xc6, 0xc7, 0xc9, 0xca, 0xcb, 0xcd, 0xce, 0xcf}:
            if length < 8:
                issue(report, "Truncated JPEG frame.")
                break
            sample = stream.read(5)
            _, height, width = struct.unpack(">BHH", sample)
            found_sof = True
            report.facts.append(f"Dimensions: {width} × {height}")
            if not width or not height:
                issue(report, "Zero image dimensions.")
            stream.seek(length - 7, 1)
        else:
            stream.seek(length - 2, 1)
        if code == 0xda:
            found_sos = True
            break
    if not found_sos or not found_sof:
        if stream.tell() >= limit and limit < report.size:
            partial(report, "JPEG header exceeds scan budget.")
        else:
            issue(report, "JPEG frame or start-of-scan marker not found.")
    if not tail.endswith(b"\xff\xd9"):
        issue(report, "JPEG does not end with EOI (may be truncated or contain trailing data).")
    partial(report, "JPEG metadata checked; compressed image data was not decoded.")


def parse_zip(stream, report):
    if report.size > CHECK_LIMIT:
        partial(report, "ZIP central directory not parsed because file exceeds 32 MiB scan budget.")
        return
    # Bounded preflight: reject huge/ZIP64 directories before ZipFile allocates metadata.
    stream.seek(max(0, report.size - 65557))
    ending = stream.read(65557)
    end_index = ending.rfind(b"PK\x05\x06")
    if end_index < 0 or len(ending) - end_index < 22:
        issue(report, "Archive end-of-central-directory record missing or truncated.")
        return
    _, disk, start_disk, disk_count, count, central_size, central_offset, comment_len = struct.unpack_from("<4s4H2IH", ending, end_index)
    if disk or start_disk or disk_count != count:
        issue(report, "Multi-disk ZIP is not supported.")
        return
    if count == 65535 or central_size == 0xffffffff or central_offset == 0xffffffff:
        partial(report, "ZIP64 metadata not parsed.")
        return
    if count > 10000 or central_size > 2 * 1024 * 1024:
        partial(report, "ZIP central directory exceeds metadata safety budget.")
        return
    if end_index + 22 + comment_len != len(ending) or central_offset + central_size > report.size:
        issue(report, "ZIP directory end or size inconsistent.")
        return
    try:
        with zipfile.ZipFile(stream, "r") as archive:
            members = archive.infolist()
            names = set(archive.namelist())
            office = [("DOCX", "word/document.xml"), ("XLSX", "xl/workbook.xml"), ("PPTX", "ppt/presentation.xml")]
            if "[Content_Types].xml" in names:
                matches = [label for label, item in office if item in names]
                if len(matches) == 1:
                    report.format = matches[0]
            report.facts.append(f"Archive directory: {len(members)} entries; no extraction performed.")
            if len(names) != len(members):
                issue(report, "Archive contains duplicate member names.")
            for member in members:
                name = member.filename.replace("\\", "/")
                if name.startswith("/") or re.match(r"^[A-Za-z]:", name) or ".." in name.split("/"):
                    issue(report, "Archive contains absolute or parent-traversal member paths.")
                    break
            if any(member.flag_bits & 1 for member in members):
                report.facts.append("Encrypted member(s) present; payloads unverified.")
            if any(member.file_size > 100 * 1024 * 1024 and member.file_size > 1000 * max(1, member.compress_size)
                   for member in members):
                issue(report, "Archive has highly compressed large member(s); avoid unchecked extraction.")
            if any(member.header_offset < 0 or member.header_offset >= report.size for member in members):
                issue(report, "Archive has member header offsets outside file.")
            partial(report, "Central directory parsed; member data and CRCs not decompressed or verified.")
    except (OSError, ValueError, zipfile.BadZipFile, OverflowError, UnicodeError) as error:
        issue(report, f"ZIP central directory invalid ({type(error).__name__}).")


def classify(stream, head, tail, report):
    size = report.size
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        report.format = "PNG"
        if size <= CHECK_LIMIT:
            parse_png(stream, report)
        else:
            partial(report, "PNG signature matches; chunks exceed scan budget.")
    elif head.startswith(b"\xff\xd8\xff"):
        report.format = "JPEG"
        parse_jpeg(stream, report, tail)
    elif head.startswith((b"GIF87a", b"GIF89a")):
        report.format = "GIF"
        if len(head) < 13:
            issue(report, "GIF logical screen descriptor truncated.")
        else:
            width, height = struct.unpack_from("<HH", head, 6)
            report.facts.append(f"Dimensions: {width} × {height}")
            if width == 0 or height == 0:
                issue(report, "Zero image dimensions.")
        if not tail.endswith(b";"):
            issue(report, "GIF trailer missing or followed by trailing data.")
        partial(report, "Header and trailer checked; image blocks were not decoded.")
    elif head.startswith(b"RIFF") and head[8:12] in (b"WEBP", b"WAVE"):
        report.format = "WebP" if head[8:12] == b"WEBP" else "WAV"
        declared = struct.unpack_from("<I", head, 4)[0] + 8
        report.facts.append(f"RIFF declared length: {declared} bytes.")
        if declared != size:
            issue(report, "RIFF length differs from actual file size.")
        if len(head) < 20:
            issue(report, "First RIFF chunk header truncated.")
        partial(report, "Container header checked; audio or image data was not decoded.")
    elif head.startswith(b"BM"):
        report.format = "BMP"
        if len(head) < 26:
            issue(report, "BMP header truncated.")
        else:
            declared, pixel_offset = struct.unpack_from("<I", head, 2)[0], struct.unpack_from("<I", head, 10)[0]
            dib = struct.unpack_from("<I", head, 14)[0]
            if declared != size or pixel_offset >= size or dib < 12:
                issue(report, "BMP header size or pixel offset inconsistent.")
        partial(report, "File header checked; pixel image was not decoded.")
    elif re.search(rb"%PDF-[0-9]\.[0-9]", head[:1024]):
        report.format = "PDF"
        if b"%%EOF" not in tail:
            issue(report, "PDF end-of-file marker missing from tail.")
        match = re.search(rb"startxref\s+(\d+)\s+%%EOF", tail)
        if match:
            offset = int(match.group(1)[:20])
            if not 0 <= offset < size:
                issue(report, "PDF cross-reference offset outside file.")
        else:
            issue(report, "PDF startxref not found near EOF.")
        partial(report, "PDF header and trailer checked; objects/streams not rendered or interpreted.")
    elif head.startswith((b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")):
        report.format = "ZIP"
        parse_zip(stream, report)
    elif head.startswith(b"MZ"):
        report.format = "PE executable"
        if len(head) < 64:
            issue(report, "DOS executable header truncated.")
        else:
            pe_offset = struct.unpack_from("<I", head, 60)[0]
            if pe_offset + 4 > size or pe_offset < 64:
                issue(report, "Invalid PE header offset.")
            else:
                stream.seek(pe_offset)
                if stream.read(4) != b"PE\0\0":
                    issue(report, "MZ does not identify a valid PE signature.")
        partial(report, "Executable evidence only; not a malware or safety check.")
    elif head.startswith(b"\x7fELF"):
        report.format = "ELF executable"
        if len(head) < 16 or head[4] not in (1, 2) or head[5] not in (1, 2):
            issue(report, "ELF identification header invalid or truncated.")
        partial(report, "Executable evidence only; not a malware or safety check.")
    else:
        if not head:
            report.status = "unknown"
            report.issues.append("File is empty.")
            return
        try:
            if head.startswith((b"\xff\xfe", b"\xfe\xff")):
                encoding = "utf-16"
            elif b"\0" in head:
                raise UnicodeError("binary")
            else:
                encoding = "utf-8-sig"
            stream.seek(0)
            if size > CHECK_LIMIT:
                # Decode a bounded incremental prefix without treating split UTF as invalid.
                import codecs
                prefix = codecs.getincrementaldecoder(encoding)().decode(head, final=False)
                if sum(c.isprintable() or c in "\t\r\n" for c in prefix) / max(1, len(prefix)) < 0.95:
                    raise UnicodeError("binary")
                report.format = "Text"
                partial(report, f"Prefix decodes as {encoding}; remainder not checked.")
                return
            data = stream.read(CHECK_LIMIT + 1).decode(encoding)
            if len(data) and sum(c.isprintable() or c in "\t\r\n" for c in data) / len(data) < 0.95:
                raise UnicodeError("binary")
            report.format = "Text"
            report.facts.append(f"Text encoding: {encoding}.")
            if data.lstrip().startswith(("{", "[")):
                try:
                    parsed = json.loads(data)
                    if isinstance(parsed, (dict, list)):
                        report.format = "JSON"
                        report.facts.append("JSON parsed successfully.")
                except (ValueError, RecursionError):
                    if report.extension == ".json":
                        issue(report, "File has a JSON extension but JSON parsing failed.")
        except UnicodeError:
            report.status = "unknown"
            report.facts.append("No supported signature or text encoding matched.")


def diagnose(path: Path) -> Diagnosis:
    with open_regular(path) as stream:
        size = os.fstat(stream.fileno()).st_size
        report = Diagnosis(str(path.absolute()), size, extension=path.suffix.lower(), status="recognized")
        head = stream.read(PROBE_BYTES)
        stream.seek(max(0, size - PROBE_BYTES))
        tail = stream.read(PROBE_BYTES)
        classify(stream, head, tail, report)
    if report.format in FORMATS:
        expected, report.application = FORMATS[report.format]
        report.expected = list(expected)
        report.extension_mismatch = report.extension not in expected
        if report.extension_mismatch:
            report.suggestions.append(f"Detected {report.format}; extension {report.extension or '(none)'} does not match the known format.")
        report.copy_allowed = report.extension_mismatch and report.status != "suspect" and report.format not in {"Text", "PE executable", "ELF executable"}
        if report.copy_allowed:
            report.suggestions.append("Make a byte-identical copy with the candidate extension. This does not repair contents.")
    if report.status == "suspect":
        report.suggestions.append("Keep the original. Try restoring a trusted backup or re-downloading the source; do not overwrite it.")
    if report.format == "Unknown":
        report.suggestions.append("Ask the file's creator which application produced it, or recover an earlier copy.")
    if "executable" in report.format:
        report.suggestions.append("Verify the source and use a trusted antivirus; do not run it based on this diagnosis.")
    return report


def _remove_owned_output(path: Path, owned_fd: int | None) -> bool:
    """Best-effort cleanup only while a verified original file handle is held."""
    try:
        current = path.lstat()
    except FileNotFoundError:
        return True
    except OSError:
        return False
    if owned_fd is None:
        return False
    try:
        created = os.fstat(owned_fd)
        if (not created.st_ino or not current.st_ino or
                (current.st_dev, current.st_ino) != (created.st_dev, created.st_ino) or
                not stat.S_ISREG(current.st_mode) or
                bool(getattr(current, 'st_file_attributes', 0) & 0x400)):
            return False
        path.unlink()
        return True
    except OSError:
        return False


def copy_corrected(source: Path, destination: Path) -> Diagnosis:
    report = diagnose(source)
    if not report.copy_allowed:
        raise ValueError("No supported, non-suspect extension correction is available.")
    if destination.suffix.lower() not in report.expected:
        raise ValueError(f"Destination extension must be one of: {', '.join(report.expected)}")
    if os.path.normcase(os.path.abspath(source)) == os.path.normcase(os.path.abspath(destination)):
        raise ValueError("Destination must differ from source.")
    created = False
    owned_fd = None
    try:
        with open_regular(source) as src:
            before = os.fstat(src.fileno())
            with destination.open("xb") as dst:
                created = True
                # Keep the actual created inode alive through later verification;
                # this also prevents ordinary inode reuse after replacement.
                owned_fd = os.dup(dst.fileno())
                digest = hashlib.sha256()
                for block in iter(lambda: src.read(65536), b""):
                    dst.write(block)
                    digest.update(block)
                dst.flush()
            after = os.fstat(src.fileno())
            if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                raise OSError("Source changed during copy.")
        with open_regular(destination) as copied:
            observed = hashlib.file_digest(copied, "sha256") if hasattr(hashlib, "file_digest") else _sha256(copied)
        if observed.hexdigest() != digest.hexdigest():
            raise OSError("Copy hash mismatch.")
        corrected = diagnose(destination)
        if corrected.format != report.format or corrected.extension_mismatch:
            raise OSError("Copied file no longer has the expected format.")
        corrected.facts.append(f"Verified byte-identical copy: SHA-256 {digest.hexdigest()}")
        return corrected
    except BaseException as exc:
        if created and not _remove_owned_output(destination, owned_fd):
            raise OSError('Copy failed; output identity/cleanup could not be verified. No uncertain file was removed.') from exc
        raise
    finally:
        if owned_fd is not None:
            os.close(owned_fd)


def _sha256(stream):
    digest = hashlib.sha256()
    for block in iter(lambda: stream.read(65536), b""):
        digest.update(block)
    return digest


def format_report(report: Diagnosis) -> str:
    lines = [f"File: {report.path}", f"Size: {report.size:,} bytes",
             f"Format: {report.format} · {report.status}",
             f"Extension: {report.extension or '(none)'}" +
             (f" — expected {', '.join(report.expected)}" if report.extension_mismatch else "")]
    if report.application:
        lines.append(f"Suggested application: {report.application}")
    lines += [f"• {fact}" for fact in report.facts]
    lines += [f"WARNING: {problem}" for problem in report.issues]
    lines += [f"Next step: {hint}" for hint in report.suggestions]
    lines.append("This is not a full decoder, repair utility, or antivirus verdict.")
    return "\n".join(lines)
