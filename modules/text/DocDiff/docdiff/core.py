"""Local line/character comparison with bounded heuristic alignment."""
from __future__ import annotations

import difflib
import json
import os
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

MAX_BYTES=4*1024*1024
MAX_CHARS=2_000_000
MAX_LINES=20_000
MAX_PAIR_MATCHES=2_000_000
MAX_CHAR_LINE=4096
MAX_CHAR_PAIRS=2_000_000
MAX_CHAR_TOTAL=10_000_000
MAX_REPORT_CHANGES=1000
ENCODINGS=("utf-8","utf-16","utf-16-le","utf-16-be","cp1251","windows-1252")
SPLIT=re.compile(r"(?<=\n)|(?<=\r)(?!\n)")
END=re.compile(r"(\r\n|\r|\n)$")

@dataclass(frozen=True)
class Options:
    ignore_whitespace:bool=False
    ignore_line_endings:bool=False
@dataclass
class Comparison:
    left:list[str]
    right:list[str]
    opcodes:list[tuple[str,int,int,int,int]]
    characters:list[dict[str,Any]]
    report:dict[str,Any]
    options:Options

def split_lines(text:str)->list[str]:
    if len(text)>MAX_CHARS:raise ValueError("Text exceeds 2 million code points")
    if not text:return []
    lines=SPLIT.split(text)
    if lines[-1]=="":lines.pop()
    if len(lines)>MAX_LINES:raise ValueError("Text exceeds 20,000 lines")
    return lines

def body_end(line:str)->tuple[str,str]:
    match=END.search(line)
    if match:return line[:match.start()],match.group(1)
    return line,""

def read_text(path:Path,encoding:str="utf-8")->tuple[str,dict[str,Any]]:
    if encoding not in ENCODINGS:raise ValueError("Unsupported text encoding")
    with path.open("rb") as file:raw=file.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:raise ValueError("File exceeds 4 MiB")
    text=raw.decode(encoding,"strict")
    split_lines(text)
    bom="UTF-8" if raw.startswith(b"\xef\xbb\xbf") else ("UTF-16 LE" if raw.startswith(b"\xff\xfe") else "UTF-16 BE" if raw.startswith(b"\xfe\xff") else None)
    return text,{"encoding":encoding,"byte_length":len(raw),"input_bom":bom}

def normalize_line(line:str,options:Options)->str:
    body,ending=body_end(line)
    if options.ignore_whitespace:body=re.sub(r"\s+"," ",body).strip()
    if options.ignore_line_endings and ending:ending="\n"
    return body+ending

def align(a:list[str],b:list[str])->tuple[list[tuple[str,int,int,int,int]],bool]:
    # Preserve exact prefix/suffix matches before checking repetitive middle-region density.
    n,m=len(a),len(b);prefix=0
    while prefix<n and prefix<m and a[prefix]==b[prefix]:prefix+=1
    suffix=0
    while suffix<n-prefix and suffix<m-prefix and a[n-1-suffix]==b[m-1-suffix]:suffix+=1
    ae=n-suffix;be=m-suffix
    middle_left=a[prefix:ae];middle_right=b[prefix:be]
    left_count=Counter(middle_left);right_count=Counter(middle_right)
    density=sum(count*right_count.get(key,0) for key,count in left_count.items())
    opcodes=[];coarse=False
    if prefix:opcodes.append(("equal",0,prefix,0,prefix))
    if middle_left or middle_right:
        if density>MAX_PAIR_MATCHES:
            # One accurate changed range, but no speculative line-by-line alignment.
            opcodes.append(("replace" if middle_left and middle_right else "delete" if middle_left else "insert",prefix,ae,prefix,be))
            coarse=True
        else:
            for tag,i,j,k,l in difflib.SequenceMatcher(None,middle_left,middle_right,autojunk=False).get_opcodes():
                opcodes.append((tag,i+prefix,j+prefix,k+prefix,l+prefix))
    if suffix:opcodes.append(("equal",ae,n,be,m))
    # SequenceMatcher can produce no empty opcodes for identical empty input; that's fine.
    return opcodes,coarse

def line_endings(lines:list[str])->dict[str,int]:
    result={"CRLF":0,"LF":0,"CR":0,"missing_final":0}
    for l in lines:
        ending=body_end(l)[1]
        if ending:result[{"\r\n":"CRLF","\n":"LF","\r":"CR"}[ending]]+=1
        else:result["missing_final"]+=1
    return result

def compare(left_text:str,right_text:str,options:Options|None=None,left_meta:dict|None=None,right_meta:dict|None=None)->Comparison:
    options=options or Options()
    left=split_lines(left_text);right=split_lines(right_text)
    left_keys=[normalize_line(l,options) for l in left];right_keys=[normalize_line(l,options) for l in right]
    opcodes,coarse=align(left_keys,right_keys)
    changes=[];characters=[];counts=Counter();budget=0;char_partial=False;ignored_equivalent=0
    for tag,i,j,k,l in opcodes:
        if tag=="equal":
            counts["equal_lines"]+=j-i
            ignored_equivalent+=sum(1 for x,y in zip(left[i:j],right[k:l]) if x!=y)
            continue
        counts["changed_blocks"]+=1
        counts["left_changed_lines"]+=j-i;counts["right_changed_lines"]+=l-k
        counts[tag+"_blocks"]+=1
        changes.append({"kind":tag,"left_start":i+1,"left_count":j-i,"right_start":k+1,"right_count":l-k})
        if tag=="replace":
            # Pair within the changed range by order only; not a semantic line pairing.
            for x,y in zip(range(i,j),range(k,l)):
                a=body_end(left[x])[0];b=body_end(right[y])[0]
                if a==b:continue
                work=max(1,len(a))*max(1,len(b))
                if (coarse or len(a)>MAX_CHAR_LINE or len(b)>MAX_CHAR_LINE or work>MAX_CHAR_PAIRS or budget+work>MAX_CHAR_TOTAL):
                    char_partial=True
                    characters.append({"left_line":x+1,"right_line":y+1,"left_spans":[(0,len(a))] if a else [],"right_spans":[(0,len(b))] if b else [],"coarse":True})
                    continue
                budget+=work
                spans_left=[];spans_right=[]
                for c,p,q,r,s in difflib.SequenceMatcher(None,a,b,autojunk=False).get_opcodes():
                    if c!="equal":
                        if q>p:spans_left.append((p,q))
                        if s>r:spans_right.append((r,s))
                characters.append({"left_line":x+1,"right_line":y+1,"left_spans":spans_left,"right_spans":spans_right,"coarse":False})
    report={"schema":1,"options":{"ignore_whitespace":options.ignore_whitespace,"ignore_line_endings":options.ignore_line_endings},
            "left":{"lines":len(left),"codepoints":len(left_text),"line_endings":line_endings(left)},
            "right":{"lines":len(right),"codepoints":len(right_text),"line_endings":line_endings(right)},
            "exact_decoded_text_equal":left_text==right_text,"equal_under_options":not changes,
            "equal_lines":counts["equal_lines"],"ignored_equivalent_lines":ignored_equivalent,
            "changed_blocks":counts["changed_blocks"],"left_changed_lines":counts["left_changed_lines"],"right_changed_lines":counts["right_changed_lines"],
            "insert_blocks":counts["insert_blocks"],"delete_blocks":counts["delete_blocks"],"replace_blocks":counts["replace_blocks"],
            "coarse_line_alignment":coarse,"coarse_character_spans":char_partial,
            "character_pairs":len(characters),"detailed_changes":changes[:MAX_REPORT_CHANGES],"detailed_changes_truncated":len(changes)>MAX_REPORT_CHANGES,
            "warning":"Metadata-only report. Line alignment is heuristic; decoded text is compared, not byte-level encoding identity."}
    for label,meta in (("left",left_meta),("right",right_meta)):
        if meta:report[label].update({k:meta[k] for k in ("encoding","byte_length","input_bom") if k in meta})
    return Comparison(left,right,opcodes,characters,report,options)

def render(report:dict)->str:
    lines=["DocDiff | metadata-only report",f"Left: {report['left']['lines']} lines, {report['left']['codepoints']} code points",
           f"Right: {report['right']['lines']} lines, {report['right']['codepoints']} code points",
           f"Exact decoded text equal: {report['exact_decoded_text_equal']} | Equal under options: {report['equal_under_options']}",
           f"Equal lines: {report['equal_lines']} | Ignored equivalent lines: {report['ignored_equivalent_lines']}",
           f"Changed blocks: {report['changed_blocks']} | Left changed lines: {report['left_changed_lines']} | Right changed lines: {report['right_changed_lines']}"]
    for row in report["detailed_changes"]:
        lines.append(f"{row['kind'].upper()} | left {row['left_start']} (+{row['left_count']}) | right {row['right_start']} (+{row['right_count']})")
    if report["coarse_line_alignment"]:lines.append("Repetitive middle range shown as a coarse replacement.")
    if report["coarse_character_spans"]:lines.append("Some character details use whole-line spans due to limits.")
    if report["detailed_changes_truncated"]:lines.append("Change-position details capped; totals include full comparison.")
    lines.append(report["warning"])
    return "\n".join(lines)+"\n"

def review_patch(result:Comparison)->str:
    """Explicit content-bearing review diff, LF-normalized, not a byte-preserving patch."""
    # Do NOT use ignore options for a patch: the caller requested explicit content diffs.
    # Preserve missing-final-newline markers; line-ending-only changes remain metadata,
    # because review patches intentionally normalize CR/LF variants.
    def normalized(lines):
        return [body+("\n" if ending else "") for body,ending in map(body_end,lines)]
    left=normalized(result.left);right=normalized(result.right)
    # Guard worst-case density again and use the same bounded alignment strategy,
    # producing full changed ranges and context (rather than unbounded unified_diff).
    ops,coarse=align(left,right)
    groups=[]
    for tag,i,j,k,l in ops:
        if tag!="equal":groups.append((tag,i,j,k,l))
    if not groups:return ""
    # No context, one hunk per changed range. Stable unified-diff style and explicit
    # missing trailing newline marker. No physical input filename in headers.
    out=["--- LEFT\n","+++ RIGHT\n"]
    def fmt(start,count):return str(start+1) if count==1 else f"{start if count==0 else start+1},{count}"
    for tag,i,j,k,l in groups:
        out.append(f"@@ -{fmt(i,j-i)} +{fmt(k,l-k)} @@\n")
        for marker,rows in (("-",left[i:j]),("+",right[k:l])):
            for line in rows:
                out.append(marker+line)
                if not line.endswith("\n"):out.append("\n\\ No newline at end of file\n")
    return "".join(out)

def save_bytes(data:bytes,path:Path):
    if len(data)>16*1024*1024:raise ValueError("Output exceeds 16 MiB")
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,"wb") as file:file.write(data)
    except BaseException:
        path.unlink(missing_ok=True);raise

def save_report(report,path):
    save_bytes((json.dumps(report,ensure_ascii=True,indent=2,allow_nan=False)+"\n").encode("utf-8"),path)
def save_patch(result,path,*,include_content=False):
    if not include_content:raise ValueError("Explicit content disclosure approval required for patch export")
    save_bytes(review_patch(result).encode("utf-8"),path)
