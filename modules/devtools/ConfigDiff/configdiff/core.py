from __future__ import annotations

import configparser
import datetime as dt
import json
import math
import os
import re
import stat
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

MAX_BYTES = 1024 * 1024
MAX_DEPTH = 64
MAX_NODES = 50_000
MAX_KEY = 1024
MAX_CHANGES = 10_000
MAX_PREVIEW = 180
FORMAT_EXT = {".json": "json", ".toml": "toml", ".ini": "ini", ".cfg": "ini", ".conf": "ini"}
MISSING = object()
SECRET_TOKENS = {
    "password", "passwd", "pwd", "passphrase", "secret", "token", "authorization", "credential",
    "credentials", "cookie", "cookies", "sessionkey", "sessionid", "apikey", "accesskey",
    "privatekey", "auth", "bearer", "jwt", "dsn", "signature", "pass", "session", "key", "pin", "otp",
    "secrets", "tokens", "passwords", "пароль", "пароли", "секрет", "токен", "ключ", "авторизация", "куки", "сессия", "пин",
}
SECRET_COMPOUND = {
    "apikey", "apiaccesskey", "accesstoken", "refreshtoken", "idtoken", "clientsecret",
    "clientidsecret", "privatekey", "sshkey", "sessionkey", "sessionid", "accesskey",
    "accesskeyid", "secretaccesskey", "connectionstring", "databaseurl", "dburl",
    "redisurl", "smtpurl", "proxyurl", "webhookurl", "signingkey", "encryptionkey",
    "decryptionkey", "cookiekey", "authkey", "authtoken", "webhooktoken", "passwordhash",
}
SECRET_VALUE_PATTERNS = [
    re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----", re.I),
    re.compile(r"\b(?:Bearer|Basic)\s+[A-Za-z0-9+/_.=-]{8,}", re.I),
    re.compile(r"\b[A-Za-z][A-Za-z0-9+.-]*://[^/\s?#@:]{1,2048}:[^/\s?#@]{1,2048}@", re.I),
    re.compile(r"(?:[?&;\s]|^)(?:password|passwd|pwd|token|secret|api[_-]?key|access[_-]?key|credential|authorization)\s*=", re.I),
    re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b"),
    re.compile(r"\b(?:ghp_|gho_|ghu_|ghs_|github_pat_|glpat-|xox[baprs]-|sk-(?:proj-)?)[A-Za-z0-9_-]{12,}", re.I),
    re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
]

class ConfigError(ValueError):
    """Safe diagnostic text that must never include original scalar values."""


@dataclass
class Change:
    path: str
    kind: str
    before_type: str
    after_type: str
    before: str | None
    after: str | None
    redacted: bool


@dataclass
class Report:
    old_format: str
    new_format: str
    changes: list[Change] = field(default_factory=list)
    added: int = 0
    removed: int = 0
    changed: int = 0
    redacted: int = 0
    truncated: bool = False
    cancelled: bool = False
    notes: list[str] = field(default_factory=lambda: [
        "Paths use JSON Pointer escaping; root is empty. Long paths and control characters are clipped/escaped for display.",
        "Arrays are compared by index, not by semantic identity or sequence alignment.",
        "Secret-like path components and common credential-looking values are masked. No unmask option.",
        "Redaction is heuristic; arbitrary data and property names can still be sensitive. Review reports before sharing.",
    ])

    def as_dict(self):
        return asdict(self)


def open_regular(path: Path):
    # No UNC path or symlink/reparse point; inspect only the explicitly selected local file.
    if str(path).startswith(("\\\\", "//")):
        raise ConfigError("Network/UNC paths are not supported.")
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
        raise ConfigError("Select an existing regular local config file, not a link.")
    if info.st_size > MAX_BYTES:
        raise ConfigError("Config exceeds the 1 MiB size limit.")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    fd = os.open(path, flags)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ConfigError("Not a regular config file.")
        return os.fdopen(fd, "rb")
    except BaseException:
        os.close(fd)
        raise


def duplicate_json(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ConfigError("JSON contains a duplicate property.")
        result[key] = value
    return result


def reject_constant(_value):
    raise ConfigError("JSON contains a non-standard non-finite numeric literal.")


def choose_format(path, override):
    if override is not None:
        if override not in {"json", "toml", "ini"}:
            raise ConfigError("Unsupported format.")
        return override
    fmt = FORMAT_EXT.get(path.suffix.casefold())
    if fmt is None:
        raise ConfigError("Unknown extension. Choose JSON, TOML or INI explicitly.")
    return fmt


def validate(value):
    stack = [(value, 0)]
    visited = 0
    while stack:
        item, depth = stack.pop()
        visited += 1
        if visited > MAX_NODES or depth > MAX_DEPTH:
            raise ConfigError("Config structure exceeds node/depth safety limits.")
        if isinstance(item, dict):
            if len(item) > MAX_NODES:
                raise ConfigError("Config object exceeds node limit.")
            for key, subvalue in item.items():
                if not isinstance(key, str) or len(key) > MAX_KEY:
                    raise ConfigError("Config property name exceeds supported bounds.")
                stack.append((subvalue, depth + 1))
        elif isinstance(item, list):
            if len(item) > MAX_NODES:
                raise ConfigError("Config array exceeds node limit.")
            stack.extend((subvalue, depth + 1) for subvalue in item)
        elif item is not None and not isinstance(item, (str, int, float, bool, dt.datetime, dt.date, dt.time)):
            raise ConfigError("Unsupported config scalar.")
        # Bound outstanding work as well as processed nodes.
        if visited + len(stack) > MAX_NODES:
            raise ConfigError("Config exceeds node limit.")


def parse_text(text, fmt):
    try:
        if fmt == "json":
            value = json.loads(text, object_pairs_hook=duplicate_json, parse_constant=reject_constant)
        elif fmt == "toml":
            try:
                import tomllib
            except ImportError:
                raise ConfigError("TOML requires Python 3.11 or newer.") from None
            value = tomllib.loads(text)
        elif fmt == "ini":
            # Use a reserved default-section sentinel so [DEFAULT] is ordinary explicit
            # structural data even when the file contains it. Avoid inherited values.
            sentinel = "__configdiff_no_default_section__"
            if sentinel in text:
                raise ConfigError("INI uses a reserved internal section name.")
            parser = configparser.ConfigParser(interpolation=None, strict=True, default_section=sentinel)
            parser.optionxform = str  # preserve key case
            parser.read_string(text)
            value = {section: dict(parser.items(section, raw=True)) for section in parser.sections()}
        else:
            raise ConfigError("Unsupported config format.")
    except ConfigError:
        raise
    except json.JSONDecodeError as error:
        raise ConfigError(f"Invalid JSON at line {error.lineno}, column {error.colno}.") from None
    except (ValueError, RecursionError, configparser.Error, OverflowError):
        # Parser exception strings may include raw config text/secrets.
        raise ConfigError(f"Invalid or unsupported {fmt.upper()} structure.") from None
    validate(value)
    return value


def load_config(path: Path, override=None):
    fmt = choose_format(path, override)
    try:
        with open_regular(path) as stream:
            before = os.fstat(stream.fileno())
            data = stream.read(MAX_BYTES + 1)
            after = os.fstat(stream.fileno())
    except ConfigError:
        raise
    except OSError:
        raise ConfigError("Could not read the selected configuration file.") from None
    if len(data) > MAX_BYTES:
        raise ConfigError("Config exceeds the 1 MiB size limit.")
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise ConfigError("Config changed while being read.")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeError:
        raise ConfigError("Config is not valid UTF-8.") from None
    return fmt, parse_text(text, fmt)


def secret_key(key: str):
    camel = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", key)
    tokens = re.findall(r"[^\W_]+", camel.casefold())
    compact = "".join(tokens)
    if set(tokens) & SECRET_TOKENS:
        return True
    if compact in SECRET_COMPOUND:
        return True
    return any(compact.endswith(suffix) for suffix in SECRET_COMPOUND if len(suffix) >= 6)


def secret_value(value):
    return isinstance(value, str) and any(pattern.search(value) for pattern in SECRET_VALUE_PATTERNS)


def pointer(parts, sensitive=frozenset()):
    def safe(component):
        if isinstance(component, int):
            return str(component)
        if secret_value(component) or component in sensitive:
            return "<redacted-key>"
        # Escape control characters without exposing surrounding raw content.
        clean = "".join(c if c.isprintable() else f"\\u{ord(c):04x}" for c in component)
        return clean.replace("~", "~0").replace("/", "~1")
    result = "".join("/" + safe(p) for p in parts)
    return result if len(result) <= 2048 else result[:1000] + "/<path clipped>/" + result[-1000:]


def type_name(value):
    if value is MISSING:
        return "missing"
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "float"
    if isinstance(value, str):
        return "string"
    if isinstance(value, dict):
        return "object"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dt.datetime):
        return "datetime"
    if isinstance(value, dt.date):
        return "date"
    if isinstance(value, dt.time):
        return "time"
    return "unknown"


def same(a, b):
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(same(v, b[k]) for k, v in a.items())
    if isinstance(a, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    if isinstance(a, float) and math.isnan(a) and math.isnan(b):
        return True
    if isinstance(a, (dt.datetime, dt.date, dt.time)):
        return a.isoformat() == b.isoformat()
    return a == b


def preview(value, masked):
    if value is MISSING:
        return None
    if masked:
        return "<redacted>"
    if isinstance(value, dict):
        return f"<object: {len(value)} properties>"
    if isinstance(value, list):
        return f"<array: {len(value)} items>"
    if isinstance(value, (dt.datetime, dt.date, dt.time)):
        return value.isoformat()
    if isinstance(value, str):
        # Escape unusual control sequences for stable report/UI display.
        rendered = json.dumps(value[:MAX_PREVIEW + 1], ensure_ascii=False)
        rendered = "".join(c if c.isprintable() else f"\\u{ord(c):04x}" for c in rendered)
    elif isinstance(value, float) and not math.isfinite(value):
        rendered = str(value)
    else:
        rendered = json.dumps(value)
    if len(rendered) > MAX_PREVIEW:
        return rendered[:MAX_PREVIEW] + "…"
    return rendered


def sensitive_strings(value):
    """Keep local exact strings only to avoid leaking repeated secret values elsewhere."""
    found = set()
    stack = [(value, False)]
    while stack:
        item, masked = stack.pop()
        if isinstance(item, dict):
            stack.extend((v, masked or secret_key(k) or secret_value(k)) for k, v in item.items())
        elif isinstance(item, list):
            stack.extend((v, masked) for v in item)
        elif isinstance(item, str) and (masked or secret_value(item)):
            found.add(item)
    return found


def diff(old, new, old_format="json", new_format="json", *, max_changes=MAX_CHANGES,
         cancelled: Callable[[], bool] | None = None, paths_only=False):
    if not 1 <= max_changes <= 100000:
        raise ConfigError("Change row limit outside supported range.")
    # Also validate callers who provide already-parsed structures.
    validate(old)
    validate(new)
    report = Report(old_format, new_format)
    sensitive = sensitive_strings(old) | sensitive_strings(new)
    if paths_only:
        report.notes.append("Paths-only mode masks all value previews.")

    def add(parts, a, b, masked):
        kind = "added" if a is MISSING else "removed" if b is MISSING else "changed"
        setattr(report, kind, getattr(report, kind) + 1)
        masked = masked or paths_only
        if masked:
            report.redacted += 1
        if len(report.changes) < max_changes:
            # Only redacted/truncated scalar previews enter the report.
            report.changes.append(Change(pointer(parts, sensitive), kind, type_name(a), type_name(b),
                                         preview(a, masked), preview(b, masked), masked))
        else:
            report.truncated = True

    def walk(parts, a, b, ancestor_masked=False):
        if report.cancelled:
            return
        if cancelled and cancelled():
            report.cancelled = True
            return
        component = parts[-1] if parts else None
        masked = ancestor_masked or (isinstance(component, str) and (secret_key(component) or secret_value(component)))
        if masked:
            if not same(a, b):
                add(parts, a, b, True)
            return
        if isinstance(a, dict) and isinstance(b, dict):
            for key in sorted(a.keys() | b.keys()):
                walk(parts + (key,), a.get(key, MISSING), b.get(key, MISSING))
            return
        if isinstance(a, list) and isinstance(b, list):
            for i in range(max(len(a), len(b))):
                walk(parts + (i,), a[i] if i < len(a) else MISSING, b[i] if i < len(b) else MISSING)
            return
        if a is MISSING and isinstance(b, dict) and b:
            for key in sorted(b):
                walk(parts + (key,), MISSING, b[key])
            return
        if b is MISSING and isinstance(a, dict) and a:
            for key in sorted(a):
                walk(parts + (key,), a[key], MISSING)
            return
        if a is MISSING and isinstance(b, list) and b:
            for i, value in enumerate(b):
                walk(parts + (i,), MISSING, value)
            return
        if b is MISSING and isinstance(a, list) and a:
            for i, value in enumerate(a):
                walk(parts + (i,), value, MISSING)
            return
        if not same(a, b):
            add(parts, a, b, secret_value(a) or secret_value(b) or
                (isinstance(a, str) and a in sensitive) or (isinstance(b, str) and b in sensitive))
    walk((), old, new)
    return report


def compare_files(old_path: Path, new_path: Path, old_format=None, new_format=None,
                  *, max_changes=MAX_CHANGES, cancelled=None, paths_only=False):
    old_kind, old = load_config(old_path, old_format)
    new_kind, new = load_config(new_path, new_format)
    return diff(old, new, old_kind, new_kind, max_changes=max_changes, cancelled=cancelled, paths_only=paths_only)


def format_report(report):
    lines = [f"{report.old_format.upper()} → {report.new_format.upper()}",
             f"Added: {report.added} · Removed: {report.removed} · Changed: {report.changed} · Redacted: {report.redacted}"]
    for change in report.changes:
        lines.append(f"[{change.kind}] {change.path or '<root>'}")
        if change.before is not None:
            lines.append(f"  Before ({change.before_type}): {change.before}")
        if change.after is not None:
            lines.append(f"  After ({change.after_type}): {change.after}")
    if report.truncated:
        lines.append("WARNING: display row limit reached; counts include omitted changes.")
    if report.cancelled:
        lines.append("WARNING: comparison cancelled; counts and rows are partial.")
    lines.extend("Note: " + note for note in report.notes)
    return "\n".join(lines)
