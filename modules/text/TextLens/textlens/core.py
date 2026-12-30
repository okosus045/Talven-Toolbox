"""Local Unicode inspection; metadata-only reports and explicit cleanup."""
from __future__ import annotations

import json
import os
import re
import unicodedata as ud
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

MAX_BYTES=8*1024*1024
MAX_CHARS=2_000_000
MAX_FINDINGS=300
MAX_MIXED=100
ENCODINGS=("utf-8","utf-16","utf-16-le","utf-16-be","cp1251","windows-1252")
BIDI={0x061C,0x200E,0x200F,*range(0x202A,0x202F),*range(0x2066,0x2070)}
ZERO_WIDTH={0x200B,0x200C,0x200D,0x2060,0xFEFF,0x180E}
INVISIBLE_MARKS={0x034F,0x115F,0x1160,0x17B4,0x17B5,0x3164,0xFFA0}
SCRIPTS=("LATIN","CYRILLIC","GREEK","ARABIC","HEBREW","ARMENIAN","GEORGIAN","DEVANAGARI",
         "BENGALI","GURMUKHI","GUJARATI","ORIYA","ODIA","TAMIL","TELUGU","KANNADA","MALAYALAM",
         "SINHALA","THAI","LAO","TIBETAN","MYANMAR","HANGUL","HIRAGANA","KATAKANA","ETHIOPIC",
         "CHEROKEE","CANADIAN SYLLABICS","KHMER","MONGOLIAN")
FORMAT_WARNING="Metadata evidence only. Invisible characters and mixed scripts can be meaningful; do not remove them automatically."
@dataclass(frozen=True)
class Cleanup:
    normalization:str="none"
    line_endings:str="preserve"
    remove_bidi:bool=False
    remove_zero_width:bool=False
    remove_controls:bool=False
    normalize_nbsp:bool=False
    def __post_init__(self):
        if self.normalization not in ("none","NFC","NFKC"):raise ValueError("Invalid normalization")
        if self.line_endings not in ("preserve","lf","crlf"):raise ValueError("Invalid line-ending mode")

def check_size(text:str):
    if len(text)>MAX_CHARS:raise ValueError("Text exceeds 2 million code points")
def load_text(path:Path,encoding:str="utf-8")->tuple[str,dict]:
    if encoding not in ENCODINGS:raise ValueError("Unsupported text encoding")
    with path.open("rb") as f:raw=f.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:raise ValueError("Text file exceeds 8 MiB input limit")
    text=raw.decode(encoding,errors="strict")
    check_size(text)
    bom="UTF-8" if raw.startswith(b"\xef\xbb\xbf") else ("UTF-16 LE" if raw.startswith(b"\xff\xfe") else "UTF-16 BE" if raw.startswith(b"\xfe\xff") else None)
    return text,{"encoding":encoding,"byte_length":len(raw),"input_bom":bom}
def from_bytes(raw:bytes,encoding:str="utf-8")->tuple[str,dict]:
    if len(raw)>MAX_BYTES:raise ValueError("Input exceeds 8 MiB")
    if encoding not in ENCODINGS:raise ValueError("Unsupported text encoding")
    text=raw.decode(encoding,errors="strict");check_size(text)
    bom="UTF-8" if raw.startswith(b"\xef\xbb\xbf") else ("UTF-16 LE" if raw.startswith(b"\xff\xfe") else "UTF-16 BE" if raw.startswith(b"\xfe\xff") else None)
    return text,{"encoding":encoding,"byte_length":len(raw),"input_bom":bom}
def script_of(ch:str)->str|None:
    if not ud.category(ch).startswith("L"):return None
    name=ud.name(ch,"")
    if name.startswith(("CJK UNIFIED IDEOGRAPH","CJK COMPATIBILITY IDEOGRAPH","IDEOGRAPHIC")):return "Han"
    for script in SCRIPTS:
        if name.startswith(script+" ") or (" "+script+" " in " "+name+" " and name.startswith(("MATHEMATICAL ","MODIFIER LETTER","COMBINING "))):
            return script.title()
    return "Other/unclassified"

def char_types(ch:str)->set[str]:
    cp=ord(ch);cat=ud.category(ch);kinds=set()
    if cp in BIDI:kinds.add("bidi-control")
    if cp in ZERO_WIDTH:kinds.add("zero-width")
    if cp==0xFEFF:kinds.add("bom-codepoint")
    if cat=="Cf":kinds.add("format")
    if cat=="Cc" and ch not in "\r\n\t":kinds.add("control")
    if cat in {"Zs","Zl","Zp"} and ch!=" ":kinds.add("unusual-space")
    if 0xFE00<=cp<=0xFE0F or 0xE0100<=cp<=0xE01EF:kinds.add("variation-selector")
    if cp in INVISIBLE_MARKS:kinds.add("invisible-mark")
    if cp==0x00AD:kinds.add("soft-hyphen")
    if cat in {"Cs","Cn"}:kinds.add("surrogate-or-unassigned")
    return kinds

def analyze(text:str,source:dict|None=None)->dict:
    check_size(text)
    # Code-point positions, not grapheme-cluster positions.
    findings=[];counts=Counter();scripts=Counter();mixed=[];mixed_total=0;finding_total=0
    endings=Counter();line=1;column=1;token_start=None;token_scripts=set();previous_cr=False
    def flush():
        nonlocal token_start,token_scripts,mixed_total
        if token_start is not None and len(token_scripts)>1:
            mixed_total+=1
            if len(mixed)<MAX_MIXED:
                idx,ln,col=token_start
                mixed.append({"index":idx,"line":ln,"column":col,"scripts":sorted(token_scripts)})
        token_start=None;token_scripts=set()
    for idx,ch in enumerate(text):
        cat=ud.category(ch);sc=script_of(ch)
        if sc and sc!="Other/unclassified":scripts[sc]+=1
        elif sc:scripts[sc]+=1
        if cat.startswith(("L","M","N")) or cat=="Pc":
            if token_start is None:token_start=(idx,line,column)
            if sc and sc!="Other/unclassified":token_scripts.add(sc)
        else:flush()
        kinds=char_types(ch)
        if kinds:
            counts.update(kinds);finding_total+=1
            if len(findings)<MAX_FINDINGS:
                findings.append({"index":idx,"line":line,"column":column,"codepoint":f"U+{ord(ch):04X}",
                                 "unicode_name":ud.name(ch,"UNNAMED"),"category":cat,"kinds":sorted(kinds)})
        if ch=="\r":
            if idx+1<len(text) and text[idx+1]=="\n":endings["CRLF"]+=1
            else:endings["CR"]+=1
            line+=1;column=1;previous_cr=True
        elif ch=="\n":
            if not previous_cr:endings["LF"]+=1;line+=1;column=1
            previous_cr=False
        else:
            previous_cr=False
            if ch in "\u0085\u2028\u2029":
                endings[{"\u0085":"NEL","\u2028":"LS","\u2029":"PS"}[ch]]+=1;line+=1;column=1
            else:column+=1
    flush()
    nfc=ud.normalize("NFC",text);nfkc=ud.normalize("NFKC",text)
    report={"schema":1,"unicode_version":ud.unidata_version,"codepoints":len(text),"utf8_bytes":len(text.encode("utf-8",errors="surrogatepass")),
            "line_endings":{k:endings[k] for k in ("CRLF","LF","CR","NEL","LS","PS")},
            "character_categories":dict(sorted(counts.items())),"findings":findings,
            "findings_truncated":finding_total>len(findings),"finding_codepoints":finding_total,
            "scripts":dict(sorted(scripts.items())),"mixed_script_tokens":mixed_total,"mixed_token_positions":mixed,
            "mixed_positions_truncated":mixed_total>len(mixed),
            "normalization":{"NFC":{"changes":nfc!=text,"codepoints":len(nfc)},"NFKC":{"changes":nfkc!=text,"codepoints":len(nfkc)}},
            "warning":FORMAT_WARNING}
    if source:
        # Only technical intake fields, never filename, path or source text.
        report["source"]={k:source[k] for k in ("encoding","byte_length","input_bom") if k in source}
    return report

def cleanup(text:str,options:Cleanup)->str:
    check_size(text)
    out=[]
    for ch in text:
        cp=ord(ch)
        if options.remove_bidi and cp in BIDI:continue
        if options.remove_zero_width and cp in ZERO_WIDTH:continue
        if options.remove_controls and ud.category(ch)=="Cc" and ch not in "\n\r\t":continue
        if options.normalize_nbsp and ch in "\u00a0\u202f":ch=" "
        out.append(ch)
    result="".join(out)
    if options.line_endings!="preserve":
        result=result.replace("\r\n","\n").replace("\r","\n")
        if options.line_endings=="crlf":result=result.replace("\n","\r\n")
    if options.normalization!="none":result=ud.normalize(options.normalization,result)
    check_size(result)
    return result

def render(report:dict)->str:
    lines=[f"TextLens | Unicode {report['unicode_version']}",f"Code points: {report['codepoints']:,} | UTF-8 bytes: {report['utf8_bytes']:,}",
           "Line endings: "+", ".join(f"{k}={v}" for k,v in report["line_endings"].items()),
           "Character indicators: "+(", ".join(f"{k}={v}" for k,v in report["character_categories"].items()) or "none"),
           "Letter scripts: "+(", ".join(f"{k}={v}" for k,v in report["scripts"].items()) or "none"),
           f"Mixed-script tokens: {report['mixed_script_tokens']} (heuristic evidence only)"]
    for form,result in report["normalization"].items():
        lines.append(f"{form}: {'changes text' if result['changes'] else 'already normalized'}; {result['codepoints']} code points")
    for f in report["findings"]:
        lines.append(f"L{f['line']}:{f['column']} {f['codepoint']} {f['unicode_name']} [{', '.join(f['kinds'])}]")
    for mixed in report["mixed_token_positions"]:
        lines.append(f"L{mixed['line']}:{mixed['column']} mixed token: {', '.join(mixed['scripts'])}")
    if report["findings_truncated"] or report["mixed_positions_truncated"]:lines.append("Detailed positions capped; aggregate counts include the full input.")
    lines.append(report["warning"])
    return "\n".join(lines)+"\n"

def save_bytes(data:bytes,path:Path):
    if len(data)>MAX_BYTES*2:raise ValueError("Output exceeds 16 MiB limit")
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,"wb") as file:file.write(data)
    except BaseException:
        path.unlink(missing_ok=True);raise

def save_report(report,path):
    data=(json.dumps(report,ensure_ascii=True,indent=2,allow_nan=False)+"\n").encode("utf-8")
    save_bytes(data,path)
def save_cleaned(text,path):
    save_bytes(text.encode("utf-8",errors="strict"),path)
