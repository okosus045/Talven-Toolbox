"""Metadata-only folder organization proposals; no move/copy/delete API."""
from __future__ import annotations

import fnmatch
import json
import ntpath
import os
import re
import stat
import threading
import unicodedata
from collections import Counter,defaultdict
from dataclasses import dataclass
from datetime import datetime,timezone
from pathlib import Path
from typing import Any

MAX_ENTRIES=50_000
MAX_DEPTH=32
MAX_RULES=50
MAX_REPORT=64*1024*1024
RESERVED=re.compile(r"^(CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])(?:\..*)?$",re.I)
EXTENSION=re.compile(r"^\.[A-Za-z0-9_+-]{1,24}$")
PLACEHOLDER=re.compile(r"\{([a-z]+)\}")
ALLOWED_FIELDS={"year","month","extension","category"}
GROUPS={
 "Images":{".png",".jpg",".jpeg",".gif",".webp",".bmp",".tif",".tiff",".svg",".heic",".raw",".ico"},
 "Videos":{".mp4",".mkv",".mov",".avi",".webm",".m4v",".wmv",".mpeg",".mpg"},
 "Audio":{".mp3",".wav",".flac",".ogg",".opus",".aac",".m4a",".wma"},
 "Documents":{".txt",".md",".pdf",".doc",".docx",".xls",".xlsx",".ppt",".pptx",".csv",".rtf",".odt",".ods"},
 "Archives":{".zip",".7z",".rar",".tar",".gz",".xz",".bz2",".iso"},
 "Code":{".py",".c",".cpp",".h",".rs",".js",".ts",".java",".cs",".go",".html",".css",".json",".xml",".yaml",".yml",".toml",".lua",".tvn"},
 "Programs":{".exe",".dll",".msi",".so",".dylib",".apk",".jar",".bat",".cmd",".ps1"},
}
EXT_GROUP={ext:group for group,exts in GROUPS.items() for ext in exts}
class Cancelled(RuntimeError):pass

def cancel_check(event):
    if event is not None and event.is_set():raise Cancelled("Preview cancelled")
def reparse(st):return bool(getattr(st,"st_file_attributes",0)&getattr(stat,"FILE_ATTRIBUTE_REPARSE_POINT",0x400))
def clean_display(value:str):return "".join(c if c.isprintable() else "�" for c in value[:4096])
def portable_key(value:str)->str:
    return "/".join(unicodedata.normalize("NFC",part).casefold().rstrip(". ") for part in value.split("/"))
def safe_relative(value:str)->bool:
    if not value or len(value)>4096 or value.startswith(("/","\\")) or ntpath.splitdrive(value)[0] or "\\" in value:return False
    parts=value.split("/")
    return all(part not in {"",".",".."} and len(part)<=255 and not part.endswith(("."," ")) and not RESERVED.fullmatch(part)
               and not any(ch in '<>:"|?*' or not ch.isprintable() for ch in part) for part in parts)
def extension_of(name:str):return Path(name).suffix.lower()
def group_of(name:str):
    ext=extension_of(name)
    return EXT_GROUP.get(ext,"Other" if ext else "No extension")

@dataclass(frozen=True)
class Rule:
    kind:str
    pattern:str
    folder:str
    def validate(self):
        if self.kind not in {"glob","extension","date"}:raise ValueError("Rule kind must be glob, extension or date")
        if not isinstance(self.pattern,str) or not self.pattern or len(self.pattern)>512 or any(not c.isprintable() for c in self.pattern):
            raise ValueError("Invalid rule pattern")
        if self.kind=="glob" and (self.pattern.startswith(("/","\\")) or ntpath.splitdrive(self.pattern)[0] or "\\" in self.pattern or ".." in self.pattern.split("/")):
            raise ValueError("Glob must match a relative path using forward slashes")
        if self.kind=="date":
            if not re.fullmatch(r"\d{4}(?:-\d{2}(?:-\d{2})?)?",self.pattern):raise ValueError("Date match must be YYYY, YYYY-MM or YYYY-MM-DD")
            try:datetime.fromisoformat(self.pattern+("-01-01" if len(self.pattern)==4 else "-01" if len(self.pattern)==7 else ""))
            except ValueError as exc:raise ValueError("Invalid date rule") from exc
        if self.kind=="extension":
            parts=[p.strip().lower() for p in self.pattern.split(",")]
            if not parts or any(p!="none" and not EXTENSION.fullmatch(p) for p in parts):raise ValueError("Extension rule must use .ext[, .ext] or none")
        if not isinstance(self.folder,str) or len(self.folder)>512:raise ValueError("Invalid destination template")
        placeholders=PLACEHOLDER.findall(self.folder)
        if any(field not in ALLOWED_FIELDS for field in placeholders):raise ValueError("Unknown placeholder in destination")
        test=PLACEHOLDER.sub("Value",self.folder)
        if "{" in test or "}" in test or not safe_relative(test) or len(test.split("/"))>16:
            raise ValueError("Destination must be a relative portable folder path")
        return self
    def matches(self,relative:str,name:str,modified:float|None=None)->bool:
        if self.kind=="glob":return fnmatch.fnmatchcase(relative.casefold(),self.pattern.casefold())
        if self.kind=="date":
            try:return datetime.fromtimestamp(modified,timezone.utc).date().isoformat().startswith(self.pattern)
            except (ValueError,OSError,OverflowError,TypeError):return False
        ext=extension_of(name)
        return (ext or "none") in {p.strip().lower() for p in self.pattern.split(",")}
    def destination(self,name:str,modified:float):
        date=datetime.fromtimestamp(modified,timezone.utc)
        ext=extension_of(name)
        if ext and not EXTENSION.fullmatch(ext):ext="Other"
        values={"year":f"{date.year:04d}","month":f"{date.month:02d}","extension":ext.lstrip(".") or "No extension","category":group_of(name)}
        folder=PLACEHOLDER.sub(lambda m:values[m.group(1)],self.folder)
        if not safe_relative(folder):raise ValueError("Expanded destination is not portable")
        return folder+"/"+name

def builtin(name:str)->list[Rule]:
    choices={"type":[Rule("glob","*","{category}")],
             "date":[Rule("glob","*","By date/{year}/{month}")],
             "extension":[Rule("glob","*","By extension/{extension}")]}
    if name not in choices:raise ValueError("Unknown recipe")
    return choices[name]
def parse_rules(text:str)->list[Rule]:
    lines=[]
    for number,line in enumerate(text.splitlines(),1):
        if not line.strip() or line.lstrip().startswith("#"):continue
        parts=[p.strip() for p in line.split("|")]
        if len(parts)!=3:raise ValueError(f"Rule line {number}: use kind|pattern|folder")
        lines.append(Rule(*parts).validate())
    if not 1<=len(lines)<=MAX_RULES:raise ValueError("Choose 1–50 prioritized rules")
    return lines
def rules_text(rules):return "\n".join(f"{r.kind}|{r.pattern}|{r.folder}" for r in rules)

@dataclass
class Entry:
    path:str
    name:str
    kind:str
    modified:float|None
def safe_root(path:Path)->Path:
    selected=Path(os.path.abspath(path))
    st=selected.lstat()
    if not stat.S_ISDIR(st.st_mode) or stat.S_ISLNK(st.st_mode) or reparse(st):raise ValueError("Select an actual directory, not a link/reparse point")
    for ancestor in selected.parents:
        a=ancestor.lstat()
        if stat.S_ISLNK(a.st_mode) or reparse(a):raise ValueError("Selected folder is under a link/reparse path")
    return selected

def inventory(root:Path,event=None,progress=None,max_entries=MAX_ENTRIES,max_depth=MAX_DEPTH):
    if not 1<=max_entries<=MAX_ENTRIES or not 1<=max_depth<=MAX_DEPTH:raise ValueError("Invalid scan bounds")
    entries={};issues=[];complete=True;issue_count=0;queue=[(root,0)]
    def issue(code,relative):
        nonlocal complete,issue_count
        complete=False;issue_count+=1
        if len(issues)<1000:issues.append({"code":code,"path":relative})
    while queue:
        cancel_check(event)
        directory,depth=queue.pop()
        relative=directory.relative_to(root).as_posix()
        if depth>=max_depth:issue("depth-limit",relative);continue
        try:
            st=directory.lstat()
            if stat.S_ISLNK(st.st_mode) or reparse(st) or not stat.S_ISDIR(st.st_mode):
                issue("changed-directory",relative);continue
            with os.scandir(directory) as scan:
                for item in scan:
                    cancel_check(event)
                    if len(entries)>=max_entries:issue("entry-limit",relative);queue.clear();break
                    local=Path(item.path);rel=local.relative_to(root).as_posix()
                    try:s=item.stat(follow_symlinks=False)
                    except OSError:
                        entries[rel]=Entry(rel,item.name,"unknown",None);issue("unreadable",rel);continue
                    if stat.S_ISLNK(s.st_mode) or reparse(s):kind="link"
                    elif stat.S_ISDIR(s.st_mode):kind="directory";queue.append((local,depth+1))
                    elif stat.S_ISREG(s.st_mode):kind="file"
                    else:kind="special"
                    entries[rel]=Entry(rel,item.name,kind,s.st_mtime if kind=="file" else None)
                    if kind=="link":
                        # Link is observed and skipped; do not pretend its target is in scope.
                        # It is considered a blockage for destinations through that path.
                        if len(issues)<1000:issues.append({"code":"link-skipped","path":rel})
                        issue_count+=1
                    elif kind=="special":
                        if len(issues)<1000:issues.append({"code":"special-skipped","path":rel})
                        issue_count+=1
                    if progress and len(entries)%100==0:progress(len(entries))
        except OSError:issue("unreadable-directory",relative)
    if progress:progress(len(entries))
    return entries,complete,issues,issue_count

def build_plan(entries:dict[str,Entry],rules:list[Rule],recursive=False,complete=True,issues=None,issue_count=0,event=None)->dict[str,Any]:
    if not 1<=len(rules)<=MAX_RULES:raise ValueError("Choose 1–50 prioritized rules")
    for rule in rules:rule.validate()
    existing=defaultdict(list)
    for entry in entries.values():existing[portable_key(entry.path)].append(entry)
    rows=[];proposed=defaultdict(list)
    for name in sorted(entries,key=lambda x:(x.casefold(),x)):
        cancel_check(event)
        entry=entries[name]
        if entry.kind!="file" or (not recursive and "/" in entry.path):continue
        matched=None
        for index,rule in enumerate(rules):
            if rule.matches(entry.path,entry.name,entry.modified):matched=(index,rule);break
        row={"source":entry.path,"destination":None,"rule":None,"status":"unmatched","reasons":[]}
        if matched is None:rows.append(row);continue
        index,rule=matched;row["rule"]=index+1
        try:
            if not safe_relative(entry.path):raise ValueError("Source path is not portable")
            destination=rule.destination(entry.name,entry.modified)
            if not safe_relative(destination):raise ValueError("Destination path is not portable")
            row["destination"]=destination
        except (ValueError,OSError,OverflowError,TypeError):
            row["status"]="conflict";row["reasons"].append("invalid-source-or-destination");rows.append(row);continue
        if destination==entry.path:
            row["status"]="already-in-place";rows.append(row);continue
        row["status"]="proposed"
        key=portable_key(destination);proposed[key].append(row)
        occupied=existing.get(key,[])
        if occupied:
            row["reasons"].append("destination-occupied" if any(o.path==destination for o in occupied) else "portable-name-collision")
        parts=destination.split("/")
        for n in range(1,len(parts)):
            parent="/".join(parts[:n]);parent_matches=existing.get(portable_key(parent),[])
            if any(o.kind!="directory" for o in parent_matches):
                row["reasons"].append("destination-parent-blocked");break
            if len(parent_matches)>1 or any(o.path!=parent for o in parent_matches):
                row["reasons"].append("portable-parent-name-collision");break
        rows.append(row)
    for key,group in proposed.items():
        cancel_check(event)
        if len(group)>1:
            for row in group:row["reasons"].append("multiple-sources-same-destination")
        parts=key.split("/")
        for n in range(1,len(parts)):
            parent="/".join(parts[:n])
            if parent in proposed:
                for row in group:row["reasons"].append("planned-parent-is-file")
                for row in proposed[parent]:row["reasons"].append("planned-file-is-parent")
    for row in rows:
        row["reasons"]=sorted(set(row["reasons"]))
        if row["reasons"]:row["status"]="conflict"
        elif row["status"]=="proposed" and not complete:
            row["status"]="unknown";row["reasons"].append("inventory-incomplete")
    counts=Counter(r["status"] for r in rows)
    return {"schema":1,"preview_only":True,"recursive_sources":recursive,"inventory_complete":complete,"observed_entries":len(entries),
            "rules":[{"kind":r.kind,"pattern":r.pattern,"folder":r.folder} for r in rules],
            "counts":dict(sorted(counts.items())),"issue_count":issue_count,"issues":issues or [],"proposals":rows,
            "warning":"Preview only. No operations will be executed. Existing paths are observed at scan time; apparent free destinations are not reservations."}
def plan(root:Path,rules:list[Rule],recursive=False,event=None,progress=None,max_entries=MAX_ENTRIES,max_depth=MAX_DEPTH):
    if not 1<=len(rules)<=MAX_RULES:raise ValueError("Choose 1–50 rules")
    for rule in rules:rule.validate()
    selected=safe_root(root)
    entries,complete,issues,count=inventory(selected,event,progress,max_entries,max_depth)
    cancel_check(event)
    return build_plan(entries,rules,recursive,complete,issues,count,event)

def render(report):
    lines=["FolderRecipes | PREVIEW ONLY",f"Observed entries: {report['observed_entries']:,} | Inventory {'complete' if report['inventory_complete'] else 'PARTIAL'}",
           "Counts: "+(", ".join(f"{k}={v}" for k,v in report["counts"].items()) or "none")]
    for row in report["proposals"][:1000]:
        lines.append(f"[{row['status']}] {clean_display(row['source'])} -> {clean_display(row['destination'] or '—')}"+(" ("+", ".join(row["reasons"])+")" if row["reasons"] else ""))
    if len(report["proposals"])>1000:lines.append("Console detail capped at 1000 proposals; JSON includes all observed proposals.")
    lines.append(report["warning"])
    return "\n".join(lines)+"\n"

def save_report(report,path:Path):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        total=0;encoder=json.JSONEncoder(ensure_ascii=True,indent=2,allow_nan=False)
        with os.fdopen(fd,"wb") as file:
            for fragment in encoder.iterencode(report):
                data=fragment.encode("utf-8");total+=len(data)
                if total+1>MAX_REPORT:raise ValueError("Report exceeds 64 MiB limit")
                file.write(data)
            file.write(b"\n")
    except BaseException:
        # Never unlink a destination pathname after failure; it may now refer
        # to a different file. A partial explicitly-created report may remain.
        raise
