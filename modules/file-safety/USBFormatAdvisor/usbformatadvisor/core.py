"""File metadata and user-supplied target constraints, never device operations."""
from __future__ import annotations

import json
import math
import ntpath
import os
import re
import stat
import threading
import unicodedata
from collections import Counter,defaultdict
from dataclasses import dataclass
from decimal import Decimal,InvalidOperation
from pathlib import Path

FILESYSTEMS=("FAT32","exFAT","NTFS","other")
FAT32_MAX_FILE=2**32-1
MAX_ENTRIES=50_000
MAX_DEPTH=32
MAX_DETAILS=2000
MAX_REPORT=16*1024*1024
RESERVED=re.compile(r"^(CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])(?:\..*)?$",re.I)
UNITS={"bytes":1,"MiB":1024**2,"GiB":1024**3,"TiB":1024**4}
class Cancelled(RuntimeError):pass

def check_cancel(event):
    if event is not None and event.is_set():raise Cancelled("Estimate cancelled")
def reparse(s):return bool(getattr(s,"st_file_attributes",0)&getattr(stat,"FILE_ATTRIBUTE_REPARSE_POINT",0x400))
def clean_path(value):return "".join(c if c.isprintable() else "�" for c in value[:4096])
def portable_key(value):
    return "/".join(unicodedata.normalize("NFC",part).casefold().rstrip(". ") for part in value.split("/"))
def utf16_units(value):
    return len(value.encode("utf-16-le","surrogatepass"))//2
def path_issues(value):
    problems=set()
    parts=value.split("/")
    if not value or value.startswith(("/","\\")) or ntpath.splitdrive(value)[0] or "\\" in value:
        problems.add("nonportable-path")
    for part in parts:
        if part in {"",".",".."} or part.endswith(("."," ")) or RESERVED.fullmatch(part):
            problems.add("windows-reserved-name")
        if any(ch in '<>:"|?*' or ord(ch)<32 for ch in part):
            problems.add("windows-invalid-character")
        if utf16_units(part)>255:problems.add("long-component")
    if utf16_units(value)>240:problems.add("long-relative-path")
    return problems

def capacity_bytes(value,unit="bytes")->int:
    if unit not in UNITS:raise ValueError("Unknown capacity unit")
    try:
        v=Decimal(str(value))
        if not v.is_finite() or v<0 or v>Decimal(2**63-1)/UNITS[unit]:raise ValueError("Capacity outside supported range")
        result=v*UNITS[unit]
        if unit=="bytes" and result!=result.to_integral_value():raise ValueError("Bytes must be an integer")
        return int(result)
    except InvalidOperation as exc:raise ValueError("Invalid capacity") from exc

def cluster_bytes(kib:int)->int:
    if type(kib) is not int or kib<1 or kib>4096 or kib&(kib-1):
        raise ValueError("Assumed allocation unit must be a power of two, 1–4096 KiB")
    return kib*1024

@dataclass(frozen=True)
class Entry:
    path:str
    kind:str
    size:int=0
@dataclass
class Inventory:
    entries:list[Entry]
    complete:bool
    source_kind:str
    issues:list[dict]
    issue_count:int
@dataclass
class Advice:
    summary:dict
    issues:list[dict]
    def report(self,include_paths=False):
        result=dict(self.summary)
        result["relative_paths_included"]=bool(include_paths)
        result["issues"]=[dict(row) if include_paths else {k:v for k,v in row.items() if k!="path"} for row in self.issues]
        return result

def safe_selected(path:Path):
    selected=Path(os.path.abspath(path));st=selected.lstat()
    if stat.S_ISLNK(st.st_mode) or reparse(st) or not (stat.S_ISDIR(st.st_mode) or stat.S_ISREG(st.st_mode)):
        raise ValueError("Choose a regular file or directory; links and devices are not supported")
    for p in selected.parents:
        a=p.lstat()
        if stat.S_ISLNK(a.st_mode) or reparse(a):raise ValueError("Selected path is under a link/reparse point")
    return selected,st
def scan(path:Path,event:threading.Event|None=None,progress=None,max_entries=MAX_ENTRIES,max_depth=MAX_DEPTH)->Inventory:
    if not 1<=max_entries<=MAX_ENTRIES or not 1<=max_depth<=MAX_DEPTH:raise ValueError("Invalid scan bounds")
    check_cancel(event);selected,st=safe_selected(path)
    if stat.S_ISREG(st.st_mode):return Inventory([Entry(selected.name,"file",max(0,st.st_size))],True,"file",[],0)
    entries=[];issues=[];complete=True;issue_count=0;pending=[(selected,0)];observed_bytes=0
    def issue(code,relative):
        nonlocal complete,issue_count
        complete=False;issue_count+=1
        if len(issues)<MAX_DETAILS:issues.append({"code":code,"severity":"warning","path":relative})
    while pending:
        check_cancel(event)
        directory,depth=pending.pop();relative=directory.relative_to(selected).as_posix()
        if depth>=max_depth:issue("depth-limit",relative);continue
        try:
            d=directory.lstat()
            if stat.S_ISLNK(d.st_mode) or reparse(d) or not stat.S_ISDIR(d.st_mode):issue("changed-directory",relative);continue
            with os.scandir(directory) as listing:
                for item in listing:
                    check_cancel(event)
                    if len(entries)>=max_entries:issue("entry-limit",relative);pending.clear();break
                    local=Path(item.path);rel=local.relative_to(selected).as_posix()
                    try:s=item.stat(follow_symlinks=False)
                    except OSError:
                        entries.append(Entry(rel,"unknown"));issue("unreadable",rel);continue
                    if stat.S_ISLNK(s.st_mode) or reparse(s):
                        entries.append(Entry(rel,"link"));issue("link-skipped",rel);continue
                    if stat.S_ISDIR(s.st_mode):
                        entries.append(Entry(rel,"directory"));pending.append((local,depth+1))
                    elif stat.S_ISREG(s.st_mode):
                        size=max(0,s.st_size);entries.append(Entry(rel,"file",size));observed_bytes+=size
                    else:
                        entries.append(Entry(rel,"special"));issue("special-skipped",rel)
                    if progress and len(entries)%100==0:progress(len(entries),observed_bytes)
        except OSError:issue("unreadable-directory",relative)
    if progress:progress(len(entries),observed_bytes)
    return Inventory(entries,complete,"folder",issues,issue_count)
def assess(inventory:Inventory,filesystem:str,free_bytes:int,assumed_cluster_kib:int=32,event=None)->Advice:
    if filesystem not in FILESYSTEMS:raise ValueError("Choose FAT32, exFAT, NTFS or other")
    if type(free_bytes) is not int or not 0<=free_bytes<=2**63-1:raise ValueError("Free bytes must be a nonnegative integer")
    cluster=cluster_bytes(assumed_cluster_kib)
    findings=list(inventory.issues);counts=Counter(row["code"] for row in inventory.issues)
    total_issues=inventory.issue_count;risk_count=0
    def add(code,severity,path=None,size=None):
        nonlocal total_issues,risk_count
        total_issues+=1;counts[code]+=1
        if severity=="risk":risk_count+=1
        if len(findings)<MAX_DETAILS:
            row={"code":code,"severity":severity}
            if path is not None:row["path"]=path
            if size is not None:row["logical_bytes"]=size
            findings.append(row)
    logical=estimated=largest=files=dirs=0;oversize=0;path_count=0
    existing=defaultdict(list)
    for entry in inventory.entries:
        check_cancel(event)
        if entry.kind in {"file","directory"}:
            existing[portable_key(entry.path)].append(entry)
            problems=path_issues(entry.path)
            if problems:path_count+=1
            for code in sorted(problems):add(code,"warning",entry.path)
        if entry.kind=="directory":dirs+=1;continue
        if entry.kind!="file":continue
        files+=1;logical+=entry.size
        estimated+=((entry.size+cluster-1)//cluster)*cluster
        largest=max(largest,entry.size)
        if filesystem=="FAT32" and entry.size>FAT32_MAX_FILE:
            oversize+=1;add("fat32-file-too-large","risk",entry.path,entry.size)
    collisions=0
    for group in existing.values():
        check_cancel(event)
        if len(group)>1:
            collisions+=1
            for entry in group:add("portable-name-collision","warning",entry.path)
    if logical>free_bytes:
        capacity_status="observed-logical-exceeds-free"
        add("logical-capacity","risk")
    elif estimated>free_bytes:
        capacity_status="estimated-allocation-exceeds-free"
        add("estimated-capacity","warning")
    elif not inventory.complete:
        capacity_status="unknown-partial-inventory"
        add("partial-capacity","warning")
    else:
        capacity_status="estimated-fit-only"
    if oversize:assessment="fat32-file-limit-exceeded"
    elif logical>free_bytes:assessment="observed-capacity-exceeds"
    elif not inventory.complete:assessment="partial-inventory"
    elif path_count or collisions:assessment="review-path-portability"
    elif estimated>free_bytes:assessment="estimated-capacity-warning"
    else:assessment="no-checked-blocker-not-guarantee"
    summary={"schema":1,"source_kind":inventory.source_kind,"target_filesystem":filesystem,
             "provided_free_bytes":free_bytes,"assumed_cluster_bytes":cluster,"inventory_complete":inventory.complete,
             "observed_entries":len(inventory.entries),"files":files,"directories":dirs,
             "logical_bytes":logical,"estimated_file_allocation_bytes":estimated,
             "estimated_cluster_overhead_bytes":estimated-logical,"largest_file_bytes":largest,
             "fat32_max_file_bytes":FAT32_MAX_FILE if filesystem=="FAT32" else None,
             "fat32_oversize_files":oversize,"path_indicator_entries":path_count,"portable_collision_groups":collisions,
             "capacity_status":capacity_status,"assessment":assessment,"risk_count":risk_count,"inventory_issue_count":inventory.issue_count,"recorded_issue_counts":dict(sorted(counts.items())),
             "issue_count":total_issues,"issue_details_truncated":total_issues>len(findings),
             "warning":"Estimate only. User-supplied free space and allocation unit, no device/volume inspection. FAT32 single-file limit is exact; other filesystem/device limits not verified. Directory metadata, compression, sparse allocation and actual formatting overhead are not measured."}
    return Advice(summary,findings)

def advise(path:Path,filesystem:str,free_bytes:int,cluster_kib:int=32,event=None,progress=None,max_entries=MAX_ENTRIES,max_depth=MAX_DEPTH)->Advice:
    cluster_bytes(cluster_kib)
    if filesystem not in FILESYSTEMS:raise ValueError("Invalid filesystem")
    if type(free_bytes) is not int or not 0<=free_bytes<=2**63-1:raise ValueError("Invalid free space")
    inventory=scan(path,event,progress,max_entries,max_depth)
    return assess(inventory,filesystem,free_bytes,cluster_kib,event)

def human(value):
    if value is None:return "not evaluated"
    n=float(value)
    for unit in ("B","KiB","MiB","GiB","TiB","PiB"):
        if n<1024 or unit=="PiB":return f"{n:.0f} {unit}" if unit=="B" else f"{n:.2f} {unit}"
        n/=1024
    return str(value)
def render(advice:Advice,include_paths=True):
    r=advice.summary
    lines=[f"USBFormatAdvisor | {r['target_filesystem']} | {'complete' if r['inventory_complete'] else 'PARTIAL'}",
           f"Logical: {human(r['logical_bytes'])} | Estimated file allocation: {human(r['estimated_file_allocation_bytes'])} | Supplied free: {human(r['provided_free_bytes'])}",
           f"Files: {r['files']:,} | Largest: {human(r['largest_file_bytes'])} | Assumed allocation unit: {human(r['assumed_cluster_bytes'])}",
           f"Assessment: {r['assessment']} | Capacity: {r['capacity_status']} | FAT32 oversize files: {r['fat32_oversize_files']}"]
    for row in advice.issues:
        lines.append(f"[{row['severity']}] {row['code']}"+(f" | {clean_path(row['path'])}" if include_paths and "path" in row else ""))
    lines.append(r["warning"]);return "\n".join(lines)+"\n"
def save_report(advice:Advice,path:Path,include_paths=False):
    data=(json.dumps(advice.report(include_paths),ensure_ascii=True,indent=2,allow_nan=False)+"\n").encode("utf-8")
    if len(data)>MAX_REPORT:raise ValueError("Report exceeds safe output size")
    # Exclusive creation; never unlink a potentially replaced pathname on failure.
    with path.open("xb") as file:
        if file.write(data)!=len(data):raise OSError("Incomplete report write; a new partial file may remain")
