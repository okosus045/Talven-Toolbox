"""Local process graph and individual resource sampling. No process control."""
from __future__ import annotations

import json
import math
import ntpath
import os
import statistics
import sys
import threading
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

MAX_PROCESSES=10_000
PASS_SECONDS=8.0
class Cancelled(RuntimeError):pass

def check_cancel(event):
    if event is not None and event.is_set():raise Cancelled("Sampling cancelled")
def safe_name(name)->str|None:
    if not isinstance(name,str):return None
    # Retain basename only, even if an OS/provider unexpectedly returns a path.
    base=ntpath.basename(name.replace("/","\\"))
    base="".join(ch if ch.isprintable() else "�" for ch in base[:120])
    return base or None
def valid_number(value,minimum=0):
    try:
        v=float(value)
        return v if math.isfinite(v) and v>=minimum else None
    except (ValueError,TypeError,OverflowError):return None

@dataclass(frozen=True)
class Sample:
    pid:int
    ppid:int|None
    name:str|None
    birth:float|None
    rss:int|None
    cpu_seconds:float|None
    observed:float
@dataclass
class Process:
    pid:int
    ppid:int|None
    name:str|None
    rss:int|None
    cpu_percent:float|None
    parent:int|None=None
    relation:str="root"
    sampling:str="unknown"
@dataclass
class ProcessMap:
    processes:dict[int,Process]
    children:dict[int,list[int]]
    roots:list[int]
    complete:bool
    first_count:int
    final_count:int
    interval:float
    def aggregate(self):
        rows=list(self.processes.values())
        rss=[p.rss for p in rows if p.rss is not None];cpu=[p.cpu_percent for p in rows if p.cpu_percent is not None]
        return {"schema":1,"complete":self.complete,"first_sample_count":self.first_count,"final_sample_count":self.final_count,
                "observed_processes":len(rows),"sample_target_seconds":self.interval,
                "name_available":sum(p.name is not None for p in rows),"rss_available":len(rss),"cpu_available":len(cpu),
                "relations":dict(sorted(Counter(p.relation for p in rows).items())),
                "sampling_states":dict(sorted(Counter(p.sampling for p in rows).items())),
                "individual_rss_bytes":{"median":statistics.median(rss) if rss else None,"max":max(rss) if rss else None},
                "individual_cpu_percent":{"median":statistics.median(cpu) if cpu else None,"max":max(cpu) if cpu else None},
                "warning":"Redacted aggregate: no PID, process basename, timestamps or individual rows. RSS is not summed; shared pages can overlap. CPU percentage is per one logical CPU and may exceed 100."}

def cpu_delta(before:Sample|None,after:Sample)->tuple[float|None,str]:
    if before is None:return None,"new-process"
    if before.birth is None or after.birth is None:return None,"identity-unknown"
    if before.birth!=after.birth:return None,"pid-reused"
    if before.cpu_seconds is None or after.cpu_seconds is None:return None,"cpu-unknown"
    elapsed=after.observed-before.observed;delta=after.cpu_seconds-before.cpu_seconds
    if elapsed<=0 or delta<0:return None,"counter-invalid"
    value=delta/elapsed*100
    return (value,"sampled") if math.isfinite(value) else (None,"counter-invalid")

def build(first:list[Sample],final:list[Sample],complete=True,interval=.5)->ProcessMap:
    before={s.pid:s for s in first};samples={s.pid:s for s in final}
    rows={}
    for pid,s in samples.items():
        cpu,state=cpu_delta(before.get(pid),s)
        row=Process(pid,s.ppid,safe_name(s.name),s.rss,cpu,sampling=state)
        if s.ppid is None:row.relation="parent-unknown"
        elif s.ppid==0:row.relation="root"
        elif s.ppid==pid:row.relation="cycle"
        elif s.ppid not in samples:row.relation="parent-not-observed"
        else:
            parent=samples[s.ppid]
            if s.birth is not None and parent.birth is not None and parent.birth>s.birth:
                row.relation="parent-newer-than-child"
            else:
                row.parent=s.ppid
                row.relation="linked" if s.birth is not None and parent.birth is not None else "linked-identity-uncertain"
        rows[pid]=row
    # Detect arbitrary cycles in parent pointers iteratively, detach every cycle member.
    done=set()
    for pid in sorted(rows):
        if pid in done:continue
        route=[];positions={};current=pid
        while current is not None and current not in done and current not in positions:
            positions[current]=len(route);route.append(current);current=rows[current].parent
        if current is not None and current in positions:
            for loop_pid in route[positions[current]:]:
                rows[loop_pid].parent=None;rows[loop_pid].relation="cycle"
        done.update(route)
    children={i:[] for i in rows};roots=[]
    for pid,row in rows.items():
        if row.parent is None:roots.append(pid)
        else:children[row.parent].append(pid)
    key=lambda pid:((rows[pid].name or "").casefold(),pid)
    roots.sort(key=key)
    for group in children.values():group.sort(key=key)
    return ProcessMap(rows,children,roots,complete,len(first),len(final),interval)

def windows_names()->dict[int,str|None]:
    """Toolhelp exposes szExeFile (basename); never request full executable paths."""
    if os.name!="nt":return {}
    try:
        import ctypes
        from ctypes import wintypes
        class PROCESSENTRY32W(ctypes.Structure):
            _fields_=[("dwSize",wintypes.DWORD),("cntUsage",wintypes.DWORD),("th32ProcessID",wintypes.DWORD),
                      ("th32DefaultHeapID",ctypes.c_size_t),("th32ModuleID",wintypes.DWORD),
                      ("cntThreads",wintypes.DWORD),("th32ParentProcessID",wintypes.DWORD),
                      ("pcPriClassBase",wintypes.LONG),("dwFlags",wintypes.DWORD),("szExeFile",wintypes.WCHAR*260)]
        dll=ctypes.WinDLL("kernel32",use_last_error=True)
        create=dll.CreateToolhelp32Snapshot;create.argtypes=[wintypes.DWORD,wintypes.DWORD];create.restype=wintypes.HANDLE
        first=dll.Process32FirstW;first.argtypes=[wintypes.HANDLE,ctypes.POINTER(PROCESSENTRY32W)];first.restype=wintypes.BOOL
        nxt=dll.Process32NextW;nxt.argtypes=first.argtypes;nxt.restype=wintypes.BOOL
        close=dll.CloseHandle;close.argtypes=[wintypes.HANDLE];close.restype=wintypes.BOOL
        snapshot=create(0x00000002,0)
        if snapshot in (None,ctypes.c_void_p(-1).value):return {}
        names={}
        try:
            entry=PROCESSENTRY32W();entry.dwSize=ctypes.sizeof(entry)
            ok=first(snapshot,ctypes.byref(entry))
            while ok and len(names)<MAX_PROCESSES:
                names[int(entry.th32ProcessID)]=safe_name(entry.szExeFile)
                ok=nxt(snapshot,ctypes.byref(entry))
        finally:close(snapshot)
        return names
    except (OSError,AttributeError,ValueError):return {}

def local_name(pid:int,windows:dict[int,str|None],birth:float|None,names_at:float)->str|None:
    if os.name=="nt":
        return windows.get(pid) if birth is None or birth<=names_at else None
    if sys.platform.startswith("linux"):
        # psutil.Process.name() can internally read cmdline to expand truncated names.
        # Read only procfs comm, which is an explicit process-name field.
        try:
            with open(f"/proc/{pid}/comm","rb") as file:
                return safe_name(file.read(256).decode("utf-8","replace").rstrip("\n"))
        except OSError:return None
    return None

def snapshot(psutil,event=None,full=True)->tuple[list[Sample],bool]:
    deadline=time.monotonic()+PASS_SECONDS;rows=[];complete=True
    names_at=time.time();names=windows_names() if full else {}
    all_pids=sorted(set(psutil.pids()))
    if len(all_pids)>MAX_PROCESSES:complete=False;all_pids=all_pids[:MAX_PROCESSES]
    for pid in all_pids:
        check_cancel(event)
        if time.monotonic()>=deadline:complete=False;break
        try:proc=psutil.Process(pid)
        except (psutil.NoSuchProcess,psutil.ZombieProcess):continue
        except psutil.AccessDenied:
            rows.append(Sample(pid,None,None,None,None,None,time.monotonic()));continue
        def call(fn):
            try:return fn()
            except (psutil.AccessDenied,psutil.NoSuchProcess,psutil.ZombieProcess,OSError,NotImplementedError):return None
        # ONLY these specific fields are queried. No cwd/exe/cmdline/environ/username/handles/window data.
        birth=valid_number(call(proc.create_time))
        ppid=call(proc.ppid) if full else None
        name=local_name(pid,names,birth,names_at) if full else None
        mem=call(proc.memory_info) if full else None
        rss=getattr(mem,"rss",None);rss=rss if type(rss) is int and rss>=0 else None
        times=call(proc.cpu_times);observed=time.monotonic()
        user=valid_number(getattr(times,"user",None));system=valid_number(getattr(times,"system",None))
        seconds=user+system if user is not None and system is not None else None
        # Verify the process identity again where permissions allow. A missing process is skipped.
        if birth is not None:
            alive=call(proc.is_running)
            if alive is False:continue
        rows.append(Sample(pid,ppid if type(ppid) is int and ppid>=0 else None,name,birth,rss,seconds,observed))
    return rows,complete

def sample(interval=.5,event:threading.Event|None=None,progress=None)->ProcessMap:
    if not math.isfinite(interval) or not .1<=interval<=3:raise ValueError("Sampling interval must be 0.1–3 seconds")
    try:import psutil
    except ImportError as exc:raise RuntimeError("Optional psutil is not installed; install the process dependency.") from exc
    check_cancel(event)
    if progress:progress("First sample")
    first,c1=snapshot(psutil,event,False)
    if event is not None:
        if event.wait(interval):raise Cancelled("Sampling cancelled")
    else:time.sleep(interval)
    if progress:progress("Reading current processes")
    final,c2=snapshot(psutil,event,True)
    check_cancel(event)
    return build(first,final,c1 and c2,interval)

def human_bytes(value):
    if value is None:return "unknown"
    n=float(value)
    for unit in ("B","KiB","MiB","GiB","TiB"):
        if n<1024 or unit=="TiB":return f"{n:.0f} {unit}" if unit=="B" else f"{n:.1f} {unit}"
        n/=1024
    return str(value)
def human_cpu(value):return "unknown" if value is None else f"{value:.1f}%"

def tree_text(mapping:ProcessMap,query:str="")->str:
    q=query.casefold().strip()
    visible=set(mapping.processes)
    if q:
        visible={pid for pid,p in mapping.processes.items() if q in (p.name or "").casefold() or q==str(pid)}
        for pid in list(visible):
            parent=mapping.processes[pid].parent
            while parent is not None and parent not in visible:
                visible.add(parent);parent=mapping.processes[parent].parent
    out=[f"ProcessMap | {len(mapping.processes):,} observed | {'complete' if mapping.complete else 'PARTIAL'}",
         "CPU is percent of one logical CPU; RSS is individual (not summed)."]
    stack=[(pid,0) for pid in reversed(mapping.roots)]
    while stack:
        pid,level=stack.pop()
        if pid not in visible:continue
        p=mapping.processes[pid]
        out.append("  "*min(level,30)+f"{p.pid} {p.name or '[unknown]'} | RSS {human_bytes(p.rss)} | CPU {human_cpu(p.cpu_percent)} | {p.relation}")
        stack.extend((child,level+1) for child in reversed(mapping.children[pid]))
    return "\n".join(out)+"\n"

def save_aggregate(mapping:ProcessMap,path:Path):
    content=(json.dumps(mapping.aggregate(),ensure_ascii=True,indent=2,allow_nan=False)+"\n").encode("utf-8")
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,"wb") as file:file.write(content)
    except BaseException:
        path.unlink(missing_ok=True);raise
