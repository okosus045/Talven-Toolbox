"""Bounded direct-process application comparison; no shell or system tuning."""
from __future__ import annotations

from dataclasses import dataclass,asdict
from datetime import datetime,timezone
import json
import math
import os
from pathlib import Path
import statistics
import subprocess
import time
from typing import Callable,Sequence

import psutil


@dataclass(frozen=True)
class Command:
    path: Path
    args: tuple[str,...]=()
    def validated(self):
        if not self.path.is_absolute():raise ValueError("use an absolute executable path")
        resolved=self.path.resolve(strict=True)
        if not resolved.is_file():raise ValueError("not a file")
        if os.name=="nt" and resolved.suffix.lower()!=".exe":
            raise ValueError("Windows requires a directly executable .exe, not a batch/script file")
        if os.name!="nt" and not os.access(resolved,os.X_OK):
            raise ValueError("file not executable")
        if len(self.args)>100 or any(not isinstance(a,str) or "\x00" in a or len(a)>8192 for a in self.args):
            raise ValueError("invalid or excessive arguments")
        return Command(resolved,tuple(self.args))


@dataclass
class Run:
    label:str
    round:int
    status:str
    exit_code:int|None
    process_create_ms:float|None
    elapsed_ms:float|None
    termination_ms:float|None
    samples:int
    sampled_peak_rss_bytes:int|None
    sampled_cpu_seconds_lower_bound:float|None
    sampled_peak_machine_cpu_percent:float|None
    detail:str=""


def time_limits(rounds,timeout,interval):
    if type(rounds) is not int or not 1<=rounds<=5:raise ValueError("rounds must be 1..5")
    if not math.isfinite(timeout) or not .1<=timeout<=60:raise ValueError("timeout must be 0.1..60 seconds")
    if not math.isfinite(interval) or not .04<=interval<=1:raise ValueError("sample interval must be 0.04..1 seconds")
    if rounds*2*timeout>300:raise ValueError("total requested run budget must be <=300 seconds")


def stop_child(p):
    """Stop only the Popen-owned direct child. No process-tree/global killing."""
    if p.poll() is not None:return
    try:p.terminate()
    except ProcessLookupError:return
    try:p.wait(timeout=.5)
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait(timeout=2)


def run(command:Command,label,round_,timeout=10,interval=.1,cancel=lambda:False,*,trusted=False)->Run:
    if trusted is not True:raise PermissionError("explicit trusted executable approval required")
    time_limits(1,timeout,interval)
    command=command.validated()
    if cancel():return Run(label,round_,"cancelled",None,None,None,None,0,None,None,None,"cancelled before launch")

    start=time.perf_counter()
    # No shell, output capture, hidden background helper or admin. Explicit executable and arguments.
    # Inherit the normal environment and execute from the application directory.
    try:
        p=subprocess.Popen([str(command.path),*command.args],cwd=str(command.path.parent),stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,shell=False)
    except OSError as exc:
        # Avoid including user's filenames or arguments in export.
        return Run(label,round_,"launch_error",None,None,None,None,0,None,None,None,type(exc).__name__)
    created=time.perf_counter()
    proc=None
    try:proc=psutil.Process(p.pid)
    except psutil.Error:pass
    count=0;peak_rss=None;last_cpu=None;peak_cpu=None;prev_cpu=None;prev_t=None
    status="unknown";detail="";ended=created;termination_ms=None
    cores=psutil.cpu_count(logical=True) or 1
    try:
        while True:
            # poll first; very short commands may have no sample, which is not zero.
            now=time.perf_counter()
            if p.poll() is not None:
                ended=now
                status="completed" if p.returncode==0 else "nonzero_exit"
                break
            if cancel():
                status="cancelled";ended=now;break
            if now-created>=timeout:
                status="timeout";ended=now;break
            if proc is not None:
                try:
                    with proc.oneshot():
                        mem=proc.memory_info().rss
                        c=proc.cpu_times()
                        cpu=c.user+c.system
                    sample_time=time.perf_counter()
                    if proc.is_running():
                        count+=1
                        peak_rss=mem if peak_rss is None else max(peak_rss,mem)
                        if math.isfinite(cpu) and cpu>=0:
                            last_cpu=cpu if last_cpu is None else max(last_cpu,cpu)
                            if prev_cpu is not None and cpu>=prev_cpu and sample_time>prev_t:
                                observed=min(100,(cpu-prev_cpu)/(sample_time-prev_t)/cores*100)
                                peak_cpu=observed if peak_cpu is None else max(peak_cpu,observed)
                            prev_cpu=cpu;prev_t=sample_time
                except (psutil.Error,OSError):
                    proc=None
            # A bounded sleep reduces observer overhead. Poll/cancel at 40–1000 ms cadence.
            wait=max(0,min(interval,timeout-(time.perf_counter()-created)))
            try:
                p.wait(timeout=wait)
            except subprocess.TimeoutExpired:
                pass
    finally:
        if p.poll() is None:
            ts=time.perf_counter()
            try:stop_child(p)
            except (OSError,subprocess.TimeoutExpired) as exc:detail="direct child termination not confirmed: "+type(exc).__name__
            termination_ms=(time.perf_counter()-ts)*1000
    return Run(label,round_,status,p.poll(),(created-start)*1000,(ended-created)*1000,termination_ms,
               count,peak_rss,last_cpu,peak_cpu,detail)


def median(values):
    nums=[v for v in values if v is not None]
    return statistics.median(nums) if nums else None


def summarize(rows):
    completed=[x for x in rows if x.status=="completed"]
    states={}
    for x in rows:states[x.status]=states.get(x.status,0)+1
    return {"runs":len(rows),"completed":len(completed),"outcomes":states,
            "median_process_create_ms":median(x.process_create_ms for x in rows),
            "median_completed_elapsed_ms":median(x.elapsed_ms for x in completed),
            "median_sampled_peak_rss_bytes":median(x.sampled_peak_rss_bytes for x in rows),
            "median_observed_cpu_seconds_lower_bound":median(x.sampled_cpu_seconds_lower_bound for x in rows),
            "median_sampled_peak_machine_cpu_percent":median(x.sampled_peak_machine_cpu_percent for x in rows),
            "runs_with_samples":sum(x.samples>0 for x in rows)}


def change(a,b):
    if a is None or b is None:return None
    return {"absolute":b-a,"percent":None if a==0 else (b-a)/a*100}


def compare(a:Command,b:Command,*,rounds=3,timeout=10,interval=.1,trusted=False,cancel=lambda:False,progress=lambda _:None):
    if trusted is not True:raise PermissionError("explicit trusted executable approval required")
    time_limits(rounds,timeout,interval)
    a=a.validated();b=b.validated()
    rows=[]
    for n in range(1,rounds+1):
        order=(("before",a),("after",b)) if n%2 else (("after",b),("before",a))
        for label,cmd in order:
            if cancel():break
            result=run(cmd,label,n,timeout,interval,cancel,trusted=True)
            rows.append(result)
            progress(result)
            if result.detail.startswith("direct child termination not confirmed"):
                # Do not keep starting new apps if a previous direct child is still alive.
                break
        if cancel() or (rows and rows[-1].detail.startswith("direct child termination not confirmed")):break
    old=summarize([x for x in rows if x.label=="before"])
    new=summarize([x for x in rows if x.label=="after"])
    balanced=(old["runs"]==new["runs"]==rounds and old["outcomes"]==new["outcomes"])
    complete_pairs=balanced and old["completed"]==new["completed"]==rounds
    # Duration delta requires every paired run completed successfully. Other sampled
    # deltas require balanced run conditions, all runs sampled; still only observations.
    deltas={}
    for key in ("median_process_create_ms","median_completed_elapsed_ms","median_sampled_peak_rss_bytes","median_observed_cpu_seconds_lower_bound","median_sampled_peak_machine_cpu_percent"):
        allowed=complete_pairs if key=="median_completed_elapsed_ms" else balanced
        if key.startswith("median_sampled") or key=="median_observed_cpu_seconds_lower_bound":
            allowed=allowed and old["runs_with_samples"]==new["runs_with_samples"]==rounds
        deltas[key]=change(old[key],new[key]) if allowed else None
    return {"schema":1,"kind":"comparison","utc":datetime.now(timezone.utc).isoformat(),"rounds_requested":rounds,
            "timeout_seconds":timeout,"sampling_seconds":interval,"before_name":a.path.name,"after_name":b.path.name,
            "before":old,"after":new,"balanced_outcomes":balanced,"all_completed":complete_pairs,
            "observed_deltas":deltas,"runs":[asdict(x) for x in rows],
            "notes":["Only direct child processes measured; descendants and sandbox/helper services are not tracked or stopped.",
                     "Process-create latency = elapsed Popen call, not the time until a GUI is ready.",
                     "Elapsed runtime = creation return to observed exit/timeout/cancel; polling adds uncertainty. Completed runtime delta only when all runs completed successfully.",
                     "RSS/CPU are sampled direct-process observations; short runs may have null metrics and CPU seconds are a lower bound before exit.",
                     "100% CPU equals machine logical-core capacity. Memory may include shared resident pages.",
                     "Timeout/cancel terminates the owned direct child only; detached application processes may continue.",
                     "Trusted executables run with your privileges and normal environment; they may modify files or use network. Do not run installers, updaters or untrusted programs.",
                     "No input replay, UI readiness metric, cache flushing, thermal stress, I/O/GPU attribution or universal speed conclusions."]}


def write_report(data,path):
    with Path(path).open("x",encoding="utf-8") as f:json.dump(data,f,indent=2,ensure_ascii=False,allow_nan=False);f.write("\n")


def fnum(v,unit=""):
    return "n/a" if v is None else f"{v:.2f}{unit}"


def rss(v):
    return "n/a" if v is None else f"{v/1024**2:.2f} MiB"


def describe(report):
    a=report["before"];b=report["after"]
    lines=[f'Before: {report["before_name"]} / {a["outcomes"]}',
           f'After:  {report["after_name"]} / {b["outcomes"]}']
    for label,key,fmt in (
        ("Process creation (not GUI ready)","median_process_create_ms",lambda v:fnum(v," ms")),
        ("Completed runtime","median_completed_elapsed_ms",lambda v:fnum(v," ms")),
        ("Sampled peak RSS","median_sampled_peak_rss_bytes",rss),
        ("Observed CPU seconds lower bound","median_observed_cpu_seconds_lower_bound",lambda v:fnum(v," s")),
        ("Sampled peak machine CPU","median_sampled_peak_machine_cpu_percent",lambda v:fnum(v,"%"))):
        d=report["observed_deltas"].get(key)
        suffix=f" | delta {fnum(d['percent'],'%')}" if d and d["percent"] is not None else " | delta unavailable"
        lines.append(f"{label}: {fmt(a[key])} → {fmt(b[key])}{suffix}")
    lines.append("Observations only; verify workload equivalence and app behavior yourself.")
    return "\n".join(lines)
