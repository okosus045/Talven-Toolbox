from __future__ import annotations

import ctypes.util
import importlib.util
import os
import platform
import re
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit, parse_qsl

MAX_PAYLOAD = 2048
MAX_PIXELS = 4096
LEVELS = {"L", "M", "Q", "H"}
SENSITIVE_URL_KEYS = {"password", "passwd", "pwd", "token", "accesstoken", "refreshtoken", "apikey",
                      "secret", "clientsecret", "credential", "credentials", "auth", "authorization", "session", "sessionid"}

@dataclass(frozen=True)
class QR:
    backend: str
    version: int
    symbols: tuple[tuple[bool, ...], ...]
    error_correction: str
    quiet_zone: int
    scale: int
    payload_bytes: int

    @property
    def modules(self):
        return len(self.symbols)

    @property
    def full_modules(self):
        return self.modules + 2 * self.quiet_zone

    @property
    def size_px(self):
        return self.full_modules * self.scale

    def metadata(self):
        return {
            "backend": self.backend, "version": self.version, "symbol_modules": self.modules,
            "quiet_zone_modules": self.quiet_zone, "total_modules": self.full_modules,
            "error_correction": self.error_correction, "pixels_per_module": self.scale,
            "width_px": self.size_px, "height_px": self.size_px, "payload_utf8_bytes": self.payload_bytes,
        }


def validate_text(text: str):
    if not isinstance(text, str) or not text:
        raise ValueError("Enter nonempty public text.")
    try:
        data = text.encode("utf-8")
    except UnicodeError:
        raise ValueError("Text is not valid Unicode.") from None
    if len(data) > MAX_PAYLOAD:
        raise ValueError(f"Payload exceeds {MAX_PAYLOAD} UTF-8 bytes.")
    if "\0" in text:
        raise ValueError("NUL characters are not supported.")
    stripped = text.lstrip()
    if stripped.upper().startswith("WIFI:") or stripped.lower().startswith("otpauth:"):
        raise ValueError("Wi-Fi credential and authentication-secret payloads are not supported.")
    if re.search(r"-----BEGIN [A-Z0-9 ]{0,70}PRIVATE KEY-----", text):
        raise ValueError("Private-key payloads are not supported.")
    if re.search(r"\bhttps?://[^/\s?#@:]{1,256}:[^/\s?#@]{1,512}@", text, re.I):
        raise ValueError("Credential-bearing URL user information is not supported.")
    return text


def validate_url(url: str):
    validate_text(url)
    if any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in url):
        raise ValueError("Enter a complete HTTP or HTTPS URL without whitespace/control characters.")
    try:
        parsed = urlsplit(url)
        if parsed.scheme.casefold() not in {"http", "https"} or not parsed.hostname:
            raise ValueError("Enter a complete HTTP or HTTPS URL.")
        if parsed.username is not None or parsed.password is not None:
            raise ValueError("Credential-bearing URL user information is not supported.")
        _ = parsed.port
        for query in [parsed.query, parsed.fragment]:
            for key, _value in parse_qsl(query, keep_blank_values=True, max_num_fields=100):
                compact = re.sub(r"[^a-z0-9]", "", key.casefold())
                if compact in SENSITIVE_URL_KEYS:
                    raise ValueError("URL contains a credential-like parameter. Use a public URL.")
    except ValueError as error:
        # Only known validation messages above are safe; urllib's parser
        # details may contain the input. Return a fixed fallback otherwise.
        if str(error).startswith(("Enter a complete", "Credential-bearing", "URL contains")):
            raise
        raise ValueError("Invalid public HTTP/HTTPS URL.") from None
    return url


def vcard_escape(value):
    return value.replace("\\", "\\\\").replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\\n").replace(";", "\\;").replace(",", "\\,")


def fold_vcard(line):
    chunks = []
    current = ""
    used = 0
    for char in line:
        width = len(char.encode("utf-8"))
        if used + width > 75:
            chunks.append(current)
            current = " "
            used = 1
        current += char
        used += width
    chunks.append(current)
    return "\r\n".join(chunks)


def contact_payload(name: str, phone="", email="", organization="", website=""):
    if not name.strip():
        raise ValueError("A public display name is required.")
    for value in (name, phone, email, organization, website):
        if len(value.encode("utf-8")) > 512:
            raise ValueError("A contact field exceeds 512 UTF-8 bytes.")
        if "\0" in value or any(ord(c) < 32 and c not in "\r\n\t" for c in value):
            raise ValueError("Unsupported control character in contact field.")
    if email and not re.fullmatch(r"[^\s@<>;,]+@[^\s@<>;,]+\.[^\s@<>;,]+", email):
        raise ValueError("Enter a public email address or leave it empty.")
    if website:
        validate_url(website)
    fields = ["BEGIN:VCARD", "VERSION:3.0", "FN:" + vcard_escape(name),
              # Keep the display name intact without guessing given/family components.
              "N:" + vcard_escape(name) + ";;;;"]
    if organization:
        fields.append("ORG:" + vcard_escape(organization))
    if phone:
        fields.append("TEL;TYPE=VOICE:" + vcard_escape(phone))
    if email:
        fields.append("EMAIL;TYPE=INTERNET:" + vcard_escape(email))
    if website:
        fields.append("URL:" + vcard_escape(website))
    fields.append("END:VCARD")
    return validate_text("\r\n".join(fold_vcard(line) for line in fields) + "\r\n")


def qrcode_backend(data, level):
    import qrcode
    levels = {"L": qrcode.constants.ERROR_CORRECT_L, "M": qrcode.constants.ERROR_CORRECT_M,
              "Q": qrcode.constants.ERROR_CORRECT_Q, "H": qrcode.constants.ERROR_CORRECT_H}
    code = qrcode.QRCode(version=None, error_correction=levels[level], box_size=1, border=0)
    code.add_data(data, optimize=0)
    code.make(fit=True)
    return code.version, code.get_matrix(), "qrcode"


def reportlab_backend(data, level):
    from reportlab.graphics.barcode import qrencoder
    code = qrencoder.QRCode(None, getattr(qrencoder.QRErrorCorrectLevel, level))
    code.addData(qrencoder.QR8bitByte(data))
    code.make()
    return code.version, code.modules, "ReportLab"


def qrencode_backend(data, level):
    import ctypes as c
    if platform.system() != "Linux":
        raise ImportError("Optional system qrencode backend is enabled only on Linux.")
    library = ctypes.util.find_library("qrencode")
    if not library:
        raise ImportError("Optional libqrencode unavailable.")

    class QRcode(c.Structure):
        _fields_ = [("version", c.c_int), ("width", c.c_int), ("data", c.POINTER(c.c_ubyte))]

    lib = c.CDLL(library)
    lib.QRcode_encodeData.argtypes = [c.c_int, c.POINTER(c.c_ubyte), c.c_int, c.c_int]
    lib.QRcode_encodeData.restype = c.POINTER(QRcode)
    lib.QRcode_free.argtypes = [c.POINTER(QRcode)]
    lib.QRcode_free.restype = None
    raw = (c.c_ubyte * len(data)).from_buffer_copy(data)
    levels = {"L": 0, "M": 1, "Q": 2, "H": 3}
    pointer = lib.QRcode_encodeData(len(data), raw, 0, levels[level])
    if not pointer:
        raise ValueError("Payload does not fit using the selected error correction.")
    try:
        code = pointer.contents
        if not (1 <= code.version <= 40 and code.width == 17 + 4*code.version and code.data):
            raise ValueError("Unexpected QR encoder matrix.")
        matrix = [[bool(code.data[y*code.width+x] & 1) for x in range(code.width)] for y in range(code.width)]
        return code.version, matrix, "libqrencode"
    finally:
        lib.QRcode_free(pointer)


BACKENDS = {"qrcode": qrcode_backend, "reportlab": reportlab_backend, "libqrencode": qrencode_backend}


def make_qr(payload: str, level="M", quiet_zone=4, scale=8, backend="auto"):
    data = validate_text(payload).encode("utf-8")
    if level not in LEVELS:
        raise ValueError("Error correction must be L, M, Q or H.")
    if not isinstance(quiet_zone, int) or isinstance(quiet_zone, bool) or not 4 <= quiet_zone <= 16:
        raise ValueError("Quiet zone must be 4–16 modules.")
    if not isinstance(scale, int) or isinstance(scale, bool) or not 1 <= scale <= 24:
        raise ValueError("Scale must be 1–24 pixels per module.")
    if backend != "auto" and backend not in BACKENDS:
        raise ValueError("Unsupported encoder backend.")
    options = list(BACKENDS) if backend == "auto" else [backend]
    unavailable = 0
    for option in options:
        try:
            version, matrix, label = BACKENDS[option](data, level)
        except (ImportError, OSError):
            unavailable += 1
            continue
        except Exception:
            # Encoder errors may include payload data. Show a fixed public message.
            raise ValueError("QR encoding failed. Try a shorter public payload or lower error correction.") from None
        if not isinstance(version, int) or not 1 <= version <= 40:
            raise ValueError("Unexpected QR encoder version.")
        modules = 17 + 4*version
        if len(matrix) != modules or any(len(row) != modules for row in matrix):
            raise ValueError("Unexpected QR encoder matrix dimensions.")
        result = QR(label, version, tuple(tuple(bool(cell) for cell in row) for row in matrix), level, quiet_zone, scale, len(data))
        if result.size_px > MAX_PIXELS:
            raise ValueError("Output exceeds 4096 pixels per side. Reduce pixels per module.")
        return result
    raise ValueError("No requested QR encoder is available. Install optional qrcode, or use an existing ReportLab/libqrencode installation.")


def complete_matrix(qr: QR):
    border = qr.quiet_zone
    total = qr.full_modules
    blank = tuple(False for _ in range(total))
    quiet = tuple(False for _ in range(border))
    return (blank,) * border + tuple(quiet + row + quiet for row in qr.symbols) + (blank,) * border


def png_chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def png_bytes(qr: QR):
    width = qr.size_px
    compressor = zlib.compressobj(6)
    compressed = []
    for row in complete_matrix(qr):
        pixels = b"".join((b"\x00" if dark else b"\xff") * qr.scale for dark in row)
        scanline = b"\x00" + pixels
        for _ in range(qr.scale):
            fragment = compressor.compress(scanline)
            if fragment:
                compressed.append(fragment)
    compressed.append(compressor.flush())
    return b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, width, 8, 0, 0, 0, 0)) + png_chunk(b"IDAT", b"".join(compressed)) + png_chunk(b"IEND", b"")


def dark_runs(row):
    x = 0
    while x < len(row):
        if not row[x]:
            x += 1
            continue
        start = x
        while x < len(row) and row[x]:
            x += 1
        yield start, x - start


def svg_bytes(qr: QR):
    total = qr.full_modules
    runs = []
    for y, row in enumerate(complete_matrix(qr)):
        for start, count in dark_runs(row):
            runs.append(f"M{start} {y}h{count}v1h-{count}z")
    # No payload strings, URLs or dynamic scripts are embedded in SVG metadata.
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{qr.size_px}" height="{qr.size_px}" viewBox="0 0 {total} {total}" shape-rendering="crispEdges">'
            f'<rect width="{total}" height="{total}" fill="#fff"/><path fill="#000" d="{" ".join(runs)}"/></svg>\n').encode("ascii")


def write_new(qr: QR, destination: Path):
    if str(destination).startswith(("\\\\", "//")):
        raise ValueError("Network/UNC destinations are not supported.")
    extension = destination.suffix.casefold()
    if extension == ".png":
        data = png_bytes(qr)
    elif extension == ".svg":
        data = svg_bytes(qr)
    else:
        raise ValueError("Choose a .png or .svg destination.")
    with destination.open("xb") as stream:
        stream.write(data)


def terminal_preview(qr: QR):
    return "\n".join("".join("██" if cell else "  " for cell in row) for row in complete_matrix(qr))
