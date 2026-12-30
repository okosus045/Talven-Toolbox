from __future__ import annotations

import html
import os
import re
import stat
import unicodedata
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable
from urllib.parse import quote

MAX_BYTES = 2 * 1024 * 1024
MAX_LINES = 100_000
MAX_HEADINGS = 10_000
MAX_TITLE = 4096
MAX_FILES = 32
EXTENSIONS = {".md", ".markdown", ".mdown", ".mkd"}
ATX = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*)|[ \t]*$)")
SETEXT = re.compile(r"^ {0,3}(=+|-+)[ \t]*$")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
THEMATIC = re.compile(r"^ {0,3}(?:(?:\*[ \t]*){3,}|(?:-[ \t]*){3,}|(?:_[ \t]*){3,})$")
BLOCK = re.compile(r"^ {0,3}(?:>|[-+*][ \t]+|\d{1,9}[.)][ \t]+|\[[^]]+\]:|<[/!?A-Za-z])")
WORDS = re.compile(r"[^\W_]+(?:['’\-][^\W_]+)*", re.UNICODE)

@dataclass
class Heading:
    index: int
    level: int
    line: int
    end_line: int
    title: str
    anchor: str = ""
    base_anchor: str = ""
    parent: int | None = None
    depth: int = 0
    direct_words: int = 0
    subtree_words: int = 0

@dataclass(frozen=True)
class Issue:
    line: int
    category: str
    level: int | None = None
    detail: str = ""

@dataclass
class Outline:
    file: str
    headings: list[Heading] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    total_lines: int = 0
    word_count: int = 0
    prose_words: int = 0
    introduction_words: int = 0
    duplicate_groups: int = 0
    partial: bool = False
    cancelled: bool = False
    text: str = ""

    def report(self, include_headings=False):
        result = {
            "file": self.file,
            "heading_count": len(self.headings),
            "total_lines": self.total_lines,
            "word_count": self.word_count,
            "prose_words": self.prose_words,
            "introduction_words": self.introduction_words,
            "duplicate_anchor_groups": self.duplicate_groups,
            "issues": [asdict(issue) for issue in self.issues],
            "partial": self.partial,
            "cancelled": self.cancelled,
            "notes": [
                "Lightweight ATX/Setext outline, not a complete Markdown parser or renderer.",
                "Anchors use a documented local slug approximation; a target renderer can use different anchors.",
                "Word counts are approximate, exclude fenced/indented code and comments, and count headings separately from prose.",
            ],
        }
        if include_headings:
            result["headings"] = [asdict(heading) for heading in self.headings]
        return result


def plain_inline(text):
    # A small deterministic label approximation; no link resolution or HTML render.
    text = re.sub(r"!?\[([^]\n]{0,1024})\]\([^\n)]{0,1024}\)", r"\1", text)
    text = re.sub(r"!?\[([^]\n]{0,1024})\]\[[^]\n]{0,1024}\]", r"\1", text)
    text = re.sub(r"<[^>\n]{1,1024}>", "", text)
    text = re.sub(r"(?<!\w)_{1,2}([^_\n]{1,2048})_{1,2}(?!\w)", r"\1", text)
    text = re.sub(r"\\([!\x22#$%&'()*+,\-./:;<=>?@\[\]\\^_`{|}~])", r"\1", text)
    text = text.replace("`", "").replace("*", "").replace("~", "")
    return html.unescape(text).strip()


def words(text):
    return len(WORDS.findall(plain_inline(text)))


def slug(title):
    value = unicodedata.normalize("NFC", plain_inline(title)).lower()
    value = "".join(c for c in value if c.isspace() or c in "-_" or unicodedata.category(c)[0] in "LNM")
    value = re.sub(r"\s+", "-", value.strip())
    return value or "section"


def selected_text(path: Path):
    if path.suffix.casefold() not in EXTENSIONS:
        raise ValueError("Choose a Markdown file (.md, .markdown, .mdown or .mkd).")
    if str(path).startswith(("\\\\", "//")):
        raise ValueError("Choose a local file, not a network/UNC location.")
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
        raise ValueError("Choose an existing regular Markdown file, not a link.")
    if info.st_size > MAX_BYTES:
        raise ValueError("Markdown file exceeds the 2 MiB limit.")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    fd = os.open(path, flags)
    try:
        with os.fdopen(fd, "rb") as stream:
            fd = None
            before = os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode):
                raise ValueError("Not a regular Markdown file.")
            data = stream.read(MAX_BYTES + 1)
            after = os.fstat(stream.fileno())
            if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                raise ValueError("Markdown file changed during reading.")
    finally:
        if fd is not None:
            os.close(fd)
    if len(data) > MAX_BYTES:
        raise ValueError("Markdown file exceeds the 2 MiB limit.")
    try:
        return data.decode("utf-8-sig")
    except UnicodeError:
        raise ValueError("Markdown file is not valid UTF-8.") from None


def analyze(text: str, file="<selected>", *, cancelled: Callable[[], bool] | None = None):
    if not isinstance(text, str) or len(text.encode("utf-8", "surrogatepass")) > MAX_BYTES:
        raise ValueError("Markdown text exceeds the 2 MiB limit.")
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    result = Outline(file, text=normalized)
    all_lines = normalized.split("\n") if normalized else []
    if normalized.endswith("\n"):
        all_lines.pop()
    result.total_lines = len(all_lines)
    lines = all_lines[:MAX_LINES]
    if len(all_lines) > MAX_LINES:
        result.partial = True
        result.issues.append(Issue(MAX_LINES, "LINE_LIMIT", detail="Remaining lines were not analyzed."))
    total_words = [0] * len(lines)
    heading_lines = set()
    paragraph = []
    fence = None
    in_comment = False
    processed = 0

    def add_heading(level, first, last, title):
        if len(result.headings) >= MAX_HEADINGS:
            result.partial = True
            result.issues.append(Issue(first, "HEADING_LIMIT", level, "Remaining headings were not analyzed."))
            return False
        if len(title) > MAX_TITLE:
            result.partial = True
            result.issues.append(Issue(first, "TITLE_LIMIT", level, "Heading title clipped; TOC generation disabled."))
            title = title[:MAX_TITLE]
        result.headings.append(Heading(len(result.headings), level, first, last, title))
        heading_lines.update(range(first - 1, last))
        return True

    for idx, raw in enumerate(lines):
        if cancelled and cancelled():
            result.cancelled = True
            result.partial = True
            break
        processed = idx + 1
        number = idx + 1
        if fence:
            pattern = r"^ {0,3}" + re.escape(fence[0]) + "{" + str(fence[1]) + r",}[ \t]*$"
            if re.fullmatch(pattern, raw):
                fence = None
            paragraph.clear()
            continue
        # Drop HTML comments without interpreting HTML blocks.
        line = raw
        if in_comment:
            finish = line.find("-->")
            if finish < 0:
                paragraph.clear()
                continue
            line = line[finish+3:]
            in_comment = False
        while "<!--" in line:
            start = line.find("<!--")
            finish = line.find("-->", start + 4)
            if finish < 0:
                line = line[:start]
                in_comment = True
                break
            line = line[:start] + line[finish+3:]
        opening = FENCE.match(line)
        if opening and not (opening.group(1).startswith("`") and "`" in opening.group(2)):
            fence = (opening.group(1)[0], len(opening.group(1)))
            paragraph.clear()
            continue
        if line.startswith(("    ", "\t")) or not line.strip():
            paragraph.clear()
            continue
        match = ATX.fullmatch(line)
        if match:
            title = (match.group(2) or "").strip()
            title = "" if re.fullmatch(r"#+", title) else re.sub(r"[ \t]+#+[ \t]*$", "", title).strip()
            total_words[idx] = words(title)
            if not add_heading(len(match.group(1)), number, number, title):
                break
            paragraph.clear()
            continue
        underline = SETEXT.fullmatch(line)
        if underline and paragraph:
            title = " ".join(value.strip() for _line, value in paragraph)
            # Prior paragraph text already contributes to total word count.
            if not add_heading(1 if underline.group(1)[0] == "=" else 2, paragraph[0][0], number, title):
                break
            paragraph.clear()
            continue
        if THEMATIC.fullmatch(line):
            paragraph.clear()
            continue
        total_words[idx] = words(line)
        if BLOCK.match(line):
            paragraph.clear()
        else:
            paragraph.append((number, line))

    if fence and not result.cancelled:
        result.issues.append(Issue(processed or 1, "UNCLOSED_FENCE", detail="Code fence remained open at end of analyzed text."))
    if in_comment and not result.cancelled:
        result.issues.append(Issue(processed or 1, "UNCLOSED_COMMENT", detail="HTML comment remained open at end of analyzed text."))

    # Prefix sums permit section and subtree counts without re-reading text.
    body = [count if i not in heading_lines else 0 for i, count in enumerate(total_words[:processed])]
    prefix = [0]
    for count in body:
        prefix.append(prefix[-1] + count)
    result.word_count = sum(total_words[:processed])
    result.prose_words = prefix[-1]
    result.introduction_words = prefix[max(0, result.headings[0].line-1)] if result.headings else result.prose_words

    # A stack finds the nearest lower heading and each subtree boundary.
    stack = []
    used = set()
    group_counts = {}
    next_suffix = {}
    for heading in result.headings:
        while stack and result.headings[stack[-1]].level >= heading.level:
            prior = result.headings[stack.pop()]
            prior.subtree_words = prefix[heading.line-1] - prefix[prior.end_line]
        if stack:
            heading.parent = stack[-1]
            heading.depth = result.headings[stack[-1]].depth + 1
            parent_level = result.headings[stack[-1]].level
        else:
            parent_level = 0
        if heading.level > parent_level + 1:
            result.issues.append(Issue(heading.line, "HEADING_GAP", heading.level,
                                       f"Nearest parent level {parent_level}; jumps to H{heading.level}."))
        base = slug(heading.title)
        heading.base_anchor = base
        group_counts[base] = group_counts.get(base, 0) + 1
        candidate = base
        suffix = next_suffix.get(base, 1)
        if candidate in used:
            result.issues.append(Issue(heading.line, "DUPLICATE_ANCHOR", heading.level,
                                       "Base anchor conflicts with an earlier assigned anchor; suffix allocated."))
            while f"{base}-{suffix}" in used:
                suffix += 1
            candidate = f"{base}-{suffix}"
            next_suffix[base] = suffix + 1
        heading.anchor = candidate
        used.add(candidate)
        stack.append(heading.index)
    while stack:
        prior = result.headings[stack.pop()]
        prior.subtree_words = prefix[-1] - prefix[prior.end_line]
    for i, heading in enumerate(result.headings):
        end = result.headings[i+1].line-1 if i+1 < len(result.headings) else len(body)
        heading.direct_words = prefix[end] - prefix[heading.end_line]
    result.duplicate_groups = sum(count > 1 for count in group_counts.values())
    result.issues.sort(key=lambda issue: (issue.line, issue.category))
    return result


def load(path: Path, cancelled=None):
    text = selected_text(path)
    return analyze(text, str(path.absolute()), cancelled=cancelled)


def toc(outline: Outline):
    if outline.partial or outline.cancelled:
        raise ValueError("Cannot generate a TOC from a partial outline.")
    if not outline.headings:
        raise ValueError("No headings available for a table of contents.")
    rows = []
    for heading in outline.headings:
        label = html.escape(plain_inline(heading.title), quote=False).replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]").replace("\n", " ")
        if not label:
            label = "Untitled heading"
        # Indentation follows actual nearest-parent hierarchy, not absent levels.
        indent = "  " * heading.depth
        rows.append(f"{indent}- [{label}](#{quote(heading.anchor, safe='-_')})")
    return "\n".join(rows) + "\n"


def write_toc(outline: Outline, destination: Path):
    if destination.suffix.casefold() not in {".md", ".markdown"}:
        raise ValueError("Choose a new Markdown (.md/.markdown) TOC file.")
    if str(destination).startswith(("\\\\", "//")):
        raise ValueError("Network/UNC destinations are not supported.")
    data = toc(outline).encode("utf-8")
    with destination.open("xb") as stream:
        stream.write(data)


def format_report(outline: Outline, include_headings=False):
    lines = [f"File: {outline.file}", f"Headings: {len(outline.headings)} · Words: {outline.word_count} · Prose words: {outline.prose_words}",
             f"Potential duplicate anchor groups: {outline.duplicate_groups}"]
    for issue in outline.issues:
        lines.append(f"Line {issue.line}: [{issue.category}] {issue.detail}")
    if include_headings:
        for heading in outline.headings:
            lines.append("  " * heading.depth + f"H{heading.level} line {heading.line}: {heading.title} (#{heading.anchor})")
    if outline.partial:
        lines.append("WARNING: partial outline.")
    lines.append("Anchors and word counts are approximate; no original files changed.")
    return "\n".join(lines)
