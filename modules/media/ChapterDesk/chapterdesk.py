"""Validate explicitly provided text chapters. No media retrieval or processing."""
from __future__ import annotations
import argparse,json,re,sys
from dataclasses import dataclass
from pathlib import Path
MAX_BYTES=128*1024
MAX_CHARS=100_000
MAX_LINES=2500
MAX_CHAPTERS=500
MAX_TITLE=300
MAX_SECONDS=999*3600+3599
STAMP=re.compile(r"(?:(\d{1,3}):)?(\d{1,5}):(\d{2})")
LINE=re.compile(r"\s*(\S+)\s+(.+?)\s*$")

@dataclass(frozen=True)
class Chapter:
    line:int
    seconds:int
    title:str
@dataclass(frozen=True)
class Problem:
    line:int
    code:str
    message:str
@dataclass
class Review:
    chapters:list[Chapter]
    problems:list[Problem]
    duration:int|None
    require_zero:bool
    @property
    def valid(self):return not self.problems
    def records(self):
        if not self.valid:raise ValueError("Fix validation problems before exporting.")
        return [{"timestamp":format_time(c.seconds),"start_seconds":c.seconds,"end_seconds":self.chapters[i+1].seconds if i+1<len(self.chapters) else self.duration,"title":c.title} for i,c in enumerate(self.chapters)]

def parse_time(raw):
    m=STAMP.fullmatch(raw.strip())
    if not m:raise ValueError("Use mm:ss or hh:mm:ss.")
    hours,minutes,seconds=m.groups()
    h=int(hours or 0);m=int(minutes);s=int(seconds)
    if s>=60 or hours is not None and (m>=60 or len(minutes)!=2):raise ValueError("Seconds and hh:mm:ss minutes must be 00–59.")
    total=h*3600+m*60+s
    if total>MAX_SECONDS:raise ValueError("Timestamp exceeds 999:59:59.")
    return total

def format_time(seconds):
    if type(seconds) is not int or not 0<=seconds<=MAX_SECONDS:raise ValueError("Invalid timestamp.")
    h,r=divmod(seconds,3600);m,s=divmod(r,60)
    return f"{h:02d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"

def read_text(path):
    p=Path(path)
    if not p.is_file() or p.stat().st_size>MAX_BYTES:raise ValueError("Choose UTF-8 text no larger than 128 KiB.")
    with p.open("rb") as f:raw=f.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:raise ValueError("File exceeds 128 KiB.")
    text=raw.decode("utf-8-sig")
    if len(text)>MAX_CHARS:raise ValueError("Input exceeds character limit.")
    return text

def review(text,duration=None,require_zero=False):
    if not isinstance(text,str) or len(text)>MAX_CHARS:raise ValueError("Chapter text exceeds 100,000 characters.")
    if duration is not None and (type(duration) is not int or not 1<=duration<=MAX_SECONDS):raise ValueError("Duration must be positive and within 999:59:59.")
    lines=text.replace("\r\n","\n").replace("\r","\n").split("\n")
    if len(lines)>MAX_LINES:raise ValueError("Input exceeds 2,500 lines.")
    chapters=[];problems=[];seen=set()
    for n,line in enumerate(lines,1):
        if not line.strip():continue
        if any(ord(c)<32 and c!="\t" or 127<=ord(c)<=159 or c in "\u2028\u2029" for c in line):
            problems.append(Problem(n,"control","Unsupported control characters."));continue
        m=LINE.fullmatch(line)
        if not m:
            problems.append(Problem(n,"syntax","Expected timestamp followed by a title."));continue
        raw,title=m.groups()
        try:seconds=parse_time(raw)
        except ValueError as e:problems.append(Problem(n,"timestamp",str(e)));continue
        if not title.strip() or len(title)>MAX_TITLE:
            problems.append(Problem(n,"title","Title must contain 1–300 characters."));continue
        if len(chapters)>=MAX_CHAPTERS:raise ValueError("Input exceeds 500 chapters.")
        if seconds in seen:problems.append(Problem(n,"duplicate","Timestamp duplicates an earlier chapter."))
        elif chapters and seconds<chapters[-1].seconds:problems.append(Problem(n,"order","Timestamp must increase."))
        if duration is not None and seconds>=duration:problems.append(Problem(n,"duration","Chapter must start before duration end."))
        seen.add(seconds);chapters.append(Chapter(n,seconds,title))
    if not chapters:problems.append(Problem(0,"empty","At least one valid chapter is required."))
    elif require_zero and chapters[0].seconds!=0:problems.append(Problem(chapters[0].line,"zero","First chapter must start at zero."))
    return Review(chapters,problems,duration,require_zero)

def export(result,path,kind):
    if not result.valid:raise ValueError("Fix validation problems before exporting.")
    p=Path(path)
    if kind=="text" and p.suffix.lower()==".txt":
        contents="\n".join(f"{format_time(c.seconds)} {c.title}" for c in result.chapters)+"\n"
    elif kind=="json" and p.suffix.lower()==".json":
        contents=json.dumps({"duration_seconds":result.duration,"chapters":result.records()},ensure_ascii=True,indent=2)+"\n"
    else:raise ValueError("Choose .txt or .json matching the export format.")
    with p.open("x",encoding="utf-8",newline="\n") as f:f.write(contents)

def main(argv=None):
    a=argparse.ArgumentParser(description=__doc__);sub=a.add_subparsers(dest="cmd")
    p=sub.add_parser("check");inp=p.add_mutually_exclusive_group(required=True);inp.add_argument("--file");inp.add_argument("--stdin",action="store_true")
    p.add_argument("--duration");p.add_argument("--require-zero",action="store_true")
    p.add_argument("--export-text");p.add_argument("--export-json")
    sub.add_parser("gui");v=a.parse_args(argv)
    try:
        if v.cmd=="check":
            text=read_text(v.file) if v.file else sys.stdin.read(MAX_CHARS+1)
            r=review(text,parse_time(v.duration) if v.duration is not None else None,v.require_zero)
            print(json.dumps({"valid":r.valid,"chapter_count":len(r.chapters),"problems":[vars(x) for x in r.problems]},indent=2))
            if not r.valid:return 1
            if v.export_text and v.export_json:raise ValueError("Choose one export format per command.")
            if v.export_text:export(r,v.export_text,"text")
            if v.export_json:export(r,v.export_json,"json")
        else:
            from chapterdesk_gui import main as gui;gui()
        return 0
    except (OSError,ValueError) as e:print(str(e),file=sys.stderr);return 2
if __name__=="__main__":raise SystemExit(main())
