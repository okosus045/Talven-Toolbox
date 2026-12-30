"""Inspect and retime user-selected SRT/WebVTT. No language/audio generation."""
from __future__ import annotations

from dataclasses import dataclass,replace
from decimal import Decimal,InvalidOperation,ROUND_HALF_UP
import html
import re
from pathlib import Path


@dataclass(frozen=True)
class Issue:
    level:str
    block:int
    code:str
    message:str


@dataclass(frozen=True)
class Cue:
    block:int
    identifier:str|None
    start:int
    end:int
    settings:str
    text:tuple[str,...]


@dataclass(frozen=True)
class RawBlock:
    block:int
    text:tuple[str,...]
    kind:str


@dataclass(frozen=True)
class Document:
    kind:str
    elements:tuple[Cue|RawBlock,...]
    parse_issues:tuple[Issue,...]=()

    @property
    def cues(self):
        return tuple(x for x in self.elements if isinstance(x,Cue))


def parse_time(value,kind):
    if kind not in ("srt","vtt"):raise ValueError("unknown subtitle format")
    if kind=="srt":
        m=re.fullmatch(r"(-?)([0-9]{2,6}):([0-5][0-9]):([0-5][0-9]),([0-9]{3})",value)
        if not m:raise ValueError("invalid SRT timecode")
        sign,h,minute,seconds,milli=m.groups()
    else:
        m=re.fullmatch(r"(-?)(?:([0-9]{2,6}):)?([0-5][0-9]):([0-5][0-9])\.([0-9]{3})",value)
        if not m:raise ValueError("invalid WebVTT timecode")
        sign,h,minute,seconds,milli=m.groups();h=h or "0"
    total=((int(h)*60+int(minute))*60+int(seconds))*1000+int(milli)
    return -total if sign else total


def format_time(ms,kind):
    if type(ms) is not int:raise ValueError("milliseconds must be integer")
    neg="-" if ms<0 else ""
    h,rem=divmod(abs(ms),3600000);minute,rem=divmod(rem,60000);s,milli=divmod(rem,1000)
    sep="," if kind=="srt" else "."
    return f"{neg}{h:02}:{minute:02}:{s:02}{sep}{milli:03}"


def parse_text(text,kind):
    if kind not in ("srt","vtt"):raise ValueError("unknown subtitle format")
    text=text.replace("\r\n","\n").replace("\r","\n").lstrip("\ufeff")
    # Keep meaningful payload whitespace; blank lines delimit blocks.
    raw=[tuple(b.splitlines()) for b in re.split(r"\n[ \t]*\n+",text.strip("\n")) if b.strip()]
    elements=[];issues=[]
    if kind=="vtt":
        if not raw or not re.fullmatch(r"WEBVTT(?:[ \t].*)?",raw[0][0]) or "-->" in raw[0][0]:
            issues.append(Issue("error",0,"header","Missing valid WEBVTT header"))
        elif any("-->" in line for line in raw[0][1:]):
            issues.append(Issue("error",0,"header","Missing blank line after WEBVTT header"))
        else:elements.append(RawBlock(0,raw.pop(0),"header"))
    seen_ids=set()
    for block,lines in enumerate(raw,1):
        first=lines[0]
        if kind=="vtt" and (first=="NOTE" or first.startswith(("NOTE ","NOTE\t")) or first in ("STYLE","REGION")):
            elements.append(RawBlock(block,lines,"metadata"))
            continue
        if kind=="srt":
            if not re.fullmatch(r"[0-9]{1,10}",first.strip()) or int(first.strip())<1:
                issues.append(Issue("error",block,"index","SRT cue index missing or invalid"))
                elements.append(RawBlock(block,lines,"invalid"));continue
            identifier=first.strip()
            canonical=str(int(identifier))
            if canonical in seen_ids:issues.append(Issue("warning",block,"duplicate_index","Duplicate SRT index"))
            seen_ids.add(canonical)
            timing_at=1
        else:
            identifier=None if "-->" in first else first
            timing_at=0 if identifier is None else 1
        if timing_at>=len(lines):
            issues.append(Issue("error",block,"timecode","Cue timing line missing"))
            elements.append(RawBlock(block,lines,"invalid"));continue
        timing=lines[timing_at]
        # SRT position extensions and VTT cue settings are retained verbatim.
        m=re.fullmatch(r"[ \t]*(\S+)[ \t]+-->[ \t]+(\S+)([ \t]+.*)?",timing)
        if not m:
            issues.append(Issue("error",block,"timecode","Malformed cue timing line"))
            elements.append(RawBlock(block,lines,"invalid"));continue
        try:
            a=parse_time(m.group(1),kind);b=parse_time(m.group(2),kind)
        except ValueError as exc:
            issues.append(Issue("error",block,"timecode",str(exc)))
            elements.append(RawBlock(block,lines,"invalid"));continue
        elements.append(Cue(block,identifier,a,b,m.group(3) or "",lines[timing_at+1:]))
    if not any(isinstance(c,Cue) for c in elements):
        issues.append(Issue("error",0,"empty","No valid cues"))
    return Document(kind,tuple(elements),tuple(issues))


def load_document(path):
    p=Path(path);kind=p.suffix.lower().lstrip(".")
    if kind not in ("srt","vtt"):raise ValueError("select an .srt or .vtt file")
    limit=16*1024*1024
    with p.open("rb") as f:data=f.read(limit+1)
    if len(data)>limit:raise ValueError("subtitle exceeds 16 MiB")
    try:
        text=data.decode("utf-16") if data.startswith((b"\xff\xfe",b"\xfe\xff")) else data.decode("utf-8-sig")
    except UnicodeError as exc:raise ValueError("unsupported encoding; save as UTF-8 or UTF-16 BOM first") from exc
    return parse_text(text,kind)


# WebVTT timestamp tags in cue text represent synchronised presentation.
INLINE=re.compile(r"<(-?(?:[0-9]{2,6}:)?[0-5][0-9]:[0-5][0-9]\.[0-9]{3})>")


def visible_chars(lines):
    # Approximation: strip simple markup/timing tags, decode entities, collapse whitespace.
    plain=html.unescape(re.sub(r"<[^>]*>",""," ".join(lines)))
    return len(" ".join(plain.split()))


def inspect(doc,reading_limit=20):
    if not isinstance(reading_limit,(int,float)) or not 1<=reading_limit<=100:raise ValueError("reading threshold must be 1..100 chars/sec")
    issues=list(doc.parse_issues)
    previous_start=None
    for cue in doc.cues:
        if cue.start<0 or cue.end<0:issues.append(Issue("error",cue.block,"negative","Negative timestamp"))
        if cue.end<=cue.start:issues.append(Issue("error",cue.block,"duration","Cue length must be positive"))
        if previous_start is not None and cue.start<previous_start:issues.append(Issue("warning",cue.block,"order","Cue starts before preceding cue"))
        previous_start=cue.start
        if not visible_chars(cue.text):issues.append(Issue("warning",cue.block,"empty_text","Cue has no visible text"))
        elif cue.end>cue.start:
            speed=visible_chars(cue.text)*1000/(cue.end-cue.start)
            if speed>reading_limit:issues.append(Issue("warning",cue.block,"reading_speed",f"Approx. {speed:.1f} chars/sec exceeds {reading_limit:g}"))
        if doc.kind=="vtt":
            previous=None
            for line in cue.text:
                for m in INLINE.finditer(line):
                    t=parse_time(m.group(1),"vtt")
                    if not cue.start<t<cue.end or (previous is not None and t<=previous):
                        issues.append(Issue("error",cue.block,"inline_timestamp","Inline timestamp must increase strictly within cue"))
                    previous=t
    max_end=None;max_block=None
    for cue in sorted(doc.cues,key=lambda c:(c.start,c.end,c.block)):
        if cue.end<=cue.start:continue
        if max_end is not None and cue.start<max_end:
            issues.append(Issue("warning",cue.block,"overlap",f"Overlaps cue in block {max_block}"))
        if max_end is None or cue.end>max_end:max_end=cue.end;max_block=cue.block
    return tuple(sorted(issues,key=lambda x:(x.block,x.level,x.code)))


def factor_value(stretch):
    try:x=Decimal(str(stretch))
    except InvalidOperation as exc:raise ValueError("invalid stretch factor") from exc
    if not x.is_finite() or not Decimal("0.1")<=x<=Decimal("10"):raise ValueError("stretch factor must be 0.1..10")
    return x


def transformed_time(ms,shift_ms,factor):
    # Exact decimal arithmetic, rounded to the closest millisecond (ties away from zero).
    result=int((Decimal(ms)*factor+Decimal(shift_ms)).to_integral_value(rounding=ROUND_HALF_UP))
    if abs(result)>3_599_999_999_999:raise ValueError("adjusted timestamp exceeds supported six-digit hours")
    return result


def retime(doc,shift_ms=0,stretch=1):
    if type(shift_ms) is not int or abs(shift_ms)>86_400_000:raise ValueError("shift must be integer milliseconds within ±24 hours")
    factor=factor_value(stretch)
    elements=[]
    for item in doc.elements:
        if not isinstance(item,Cue):elements.append(item);continue
        text=item.text
        if doc.kind=="vtt":
            def sub(m):
                t=parse_time(m.group(1),"vtt")
                return "<"+format_time(transformed_time(t,shift_ms,factor),"vtt")+">"
            text=tuple(INLINE.sub(sub,line) for line in text)
        elements.append(replace(item,start=transformed_time(item.start,shift_ms,factor),
                                end=transformed_time(item.end,shift_ms,factor),text=text))
    return Document(doc.kind,tuple(elements),doc.parse_issues)


def render(doc):
    issues=inspect(doc)
    errors=[x for x in issues if x.level=="error"]
    if errors:raise ValueError(f"{len(errors)} blocking issue(s); preview and correct before exporting")
    blocks=[]
    for item in doc.elements:
        if isinstance(item,RawBlock):blocks.append("\n".join(item.text));continue
        lines=[]
        if item.identifier is not None:lines.append(item.identifier)
        lines.append(f"{format_time(item.start,doc.kind)} --> {format_time(item.end,doc.kind)}{item.settings}")
        lines.extend(item.text)
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)+"\n"


def export(doc,path):
    p=Path(path)
    if p.suffix.lower()!="."+doc.kind:raise ValueError("output extension must match input format")
    value=render(doc)
    with p.open("x",encoding="utf-8",newline="\n") as f:f.write(value)


def describe(before,after,reading_limit=20,limit=20):
    issues=inspect(after,reading_limit)
    lines=[f"{after.kind.upper()} • {len(after.cues)} valid cues • "
           f"{sum(x.level=='error' for x in issues)} blocking and {sum(x.level=='warning' for x in issues)} warning(s)",
           "Preview (timings only):"]
    for a,b in list(zip(before.cues,after.cues))[:limit]:
        lines.append(f"#{a.block}: {format_time(a.start,before.kind)} → {format_time(a.end,before.kind)}  |  {format_time(b.start,after.kind)} → {format_time(b.end,after.kind)}")
    if len(after.cues)>limit:lines.append(f"... {len(after.cues)-limit} more cues")
    for item in issues[:limit]:lines.append(f"{item.level.upper()} block {item.block}: {item.message}")
    if len(issues)>limit:lines.append(f"... {len(issues)-limit} more issues")
    return "\n".join(lines)
