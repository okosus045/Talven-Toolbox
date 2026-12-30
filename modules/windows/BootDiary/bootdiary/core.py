"""Read-only, bounded boot/shutdown evidence. No startup changes or raw logs."""
from __future__ import annotations

from datetime import datetime,timedelta,timezone
import json
import math
import os
from pathlib import Path
import platform
import re
import statistics
import subprocess
import time
import xml.etree.ElementTree as ET

CHANNEL="Microsoft-Windows-Diagnostics-Performance/Operational"
PROVIDER="Microsoft-Windows-Diagnostics-Performance"
MAX_XML=4*1024*1024


def now():
    return datetime.now(timezone.utc)


def utc_text(value):
    """Retain a valid UTC timestamp only, never arbitrary XML values."""
    if not isinstance(value,str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,9})?(?:Z|[+-][0-9]{2}:[0-9]{2})",value):
        return None
    try:return datetime.fromisoformat(value.replace("Z","+00:00")).astimezone(timezone.utc).isoformat()
    except (ValueError,OverflowError):return None


def number_ms(value,positive=False):
    if not isinstance(value,str) or not re.fullmatch(r"[0-9]{1,12}",value.strip()):return None
    n=int(value)
    return n if (n>0 if positive else n>=0) else None


def xml_text(data):
    if len(data)>MAX_XML:raise ValueError("event XML exceeds 4 MiB")
    try:
        if data.startswith((b"\xff\xfe",b"\xfe\xff")):s=data.decode("utf-16")
        elif data.startswith(b"<\x00"):s=data.decode("utf-16-le")
        elif data.startswith(b"\x00<"):s=data.decode("utf-16-be")
        else:s=data.decode("utf-8-sig")
    except UnicodeError as exc:raise ValueError("unsupported event XML encoding") from exc
    check=s.upper()
    if "<!DOCTYPE" in check or "<!ENTITY" in check:raise ValueError("DTD/entity declarations not permitted")
    return s


def parse_windows_events(data,limit=30):
    if type(limit) is not int or not 1<=limit<=50:raise ValueError("limit must be 1..50")
    tree=ET.fromstring(xml_text(data))
    def tag(t):return t.rsplit("}",1)[-1]
    result=[];filtered=0
    for event in tree.iter():
        if tag(event.tag)!="Event":continue
        system=next((x for x in event if tag(x.tag)=="System"),None)
        if system is None:filtered+=1;continue
        props={tag(x.tag):x for x in system}
        eventid=props.get("EventID")
        provider=props.get("Provider")
        channel=props.get("Channel")
        if (eventid is None or eventid.text not in ("100","200") or provider is None or provider.get("Name")!=PROVIDER
                or channel is None or channel.text!=CHANNEL):
            filtered+=1;continue
        eid=int(eventid.text)
        tc=props.get("TimeCreated")
        recorded=utc_text(tc.get("SystemTime")) if tc is not None else None
        values={}
        # Only recognized time fields are copied. Computer, UserID, paths,
        # executable names and unrelated event values are not retained.
        allowed={"BootTime","MainPathBootTime","BootPostBootTime","BootStartTime","BootEndTime"} if eid==100 else {"ShutdownTime","ShutdownStartTime","ShutdownEndTime"}
        for block in event:
            if tag(block.tag)!="EventData":continue
            for field in block:
                if tag(field.tag)=="Data" and field.get("Name") in allowed:
                    values[field.get("Name")]=field.text or ""
        if eid==100:
            duration=number_ms(values.get("BootTime"),positive=True)
            components={"main_path_ms":number_ms(values.get("MainPathBootTime")),
                        "post_boot_ms":number_ms(values.get("BootPostBootTime"))}
            start=utc_text(values.get("BootStartTime"));end=utc_text(values.get("BootEndTime"))
        else:
            duration=number_ms(values.get("ShutdownTime"),positive=True);components={}
            start=utc_text(values.get("ShutdownStartTime"));end=utc_text(values.get("ShutdownEndTime"))
        result.append({"kind":"boot" if eid==100 else "shutdown","event_id":eid,"source":"windows_diagnostics",
                       "recorded_utc":recorded,"phase_start_utc":start,"phase_end_utc":end,
                       "duration_ms":duration,"components":components})
        if len(result)>=limit:break
    # Newest recognized event first; unknown timestamps last.
    result.sort(key=lambda e:e["recorded_utc"] or "",reverse=True)
    return result,filtered


def windows_command(count):
    if type(count) is not int or not 1<=count<=50:raise ValueError("count must be 1..50")
    if os.name=="nt":
        try:
            import ctypes
            buffer=ctypes.create_unicode_buffer(32768)
            n=ctypes.windll.kernel32.GetSystemDirectoryW(buffer,len(buffer))
            exe=str(Path(buffer.value)/"wevtutil.exe") if n and n<len(buffer) else r"C:\Windows\System32\wevtutil.exe"
        except (OSError,AttributeError):exe=r"C:\Windows\System32\wevtutil.exe"
    else:exe=r"C:\Windows\System32\wevtutil.exe" # fixture command shape only
    return [exe,"qe",CHANNEL,"/q:*[System[(EventID=100 or EventID=200)]]","/rd:true",f"/c:{count}","/f:xml","/e:Events"]


def run_query(args,cancel=lambda:False,timeout=12):
    """Run fixed read-only command; never return stderr or raw output in reports."""
    if cancel():return None,"cancelled"
    env=dict(os.environ);env["LC_ALL"]="C"
    try:
        p=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                           env=env,shell=False,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0) if os.name=="nt" else 0)
    except OSError:return None,"query unavailable"
    deadline=time.monotonic()+timeout
    try:
        while True:
            try:
                raw,_=p.communicate(timeout=.2)
                if p.returncode!=0:return None,f"query exit code {p.returncode}"
                if len(raw)>MAX_XML:return None,"query output limit exceeded"
                return raw,None
            except subprocess.TimeoutExpired:
                if cancel() or time.monotonic()>=deadline:
                    p.kill();p.communicate()
                    return None,"cancelled or timed out"
    finally:
        if p.poll() is None:p.kill();p.communicate()


DURATION=re.compile(r"([0-9]+(?:\.[0-9]+)?)\s*(min|ms|us|µs|h|s)(?![A-Za-z])")


def duration_ms(text):
    """Parse only a complete systemd duration, not arbitrary text."""
    text=text.strip()
    if not text:return None
    pos=0;total=0.
    multipliers={"h":3600000,"min":60000,"s":1000,"ms":1,"us":.001,"µs":.001}
    for match in DURATION.finditer(text):
        if text[pos:match.start()].strip():return None
        try:total+=float(match.group(1))*multipliers[match.group(2)]
        except (ValueError,OverflowError):return None
        pos=match.end()
    if pos==0 or text[pos:].strip() or not math.isfinite(total) or total>10**12:return None
    return round(total,3)


def parse_systemd(text):
    line=next((x.strip() for x in text.splitlines() if x.startswith("Startup finished in ")),None)
    if not line:return None,{}
    body=line[len("Startup finished in "):]
    if "=" in body:
        lhs,total=body.rsplit("=",1)
        total_value=duration_ms(total)
    else:
        lhs=body;total_value=None
    components={}
    for token in lhs.split("+"):
        m=re.fullmatch(r"\s*(.*?)\s*\((firmware|loader|kernel|initrd|userspace)\)\s*",token)
        if m:
            val=duration_ms(m.group(1))
            if val is not None:components[m.group(2)+"_ms"]=val
    return total_value,components


def linux_uptime(path=Path("/proc/uptime"),clock=now):
    try:
        first=path.read_text(encoding="ascii").split()[0]
        if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?",first):return None,None
        sec=float(first)
        if not math.isfinite(sec) or sec<0 or sec>1000000000:return None,None
        return sec,(clock()-timedelta(seconds=sec)).isoformat()
    except (OSError,ValueError,IndexError,OverflowError):return None,None


def snapshot(*,system=None,count=30,cancel=lambda:False,query=run_query):
    if type(count) is not int or not 1<=count<=50:raise ValueError("count must be 1..50")
    system=system or platform.system()
    report={"schema":1,"kind":"boot_diary_snapshot","platform":system,"captured_utc":now().isoformat(),
            "events":[],"uptime_seconds":None,"estimated_boot_start_utc":None,"errors":[],
            "notes":["Durations are OS-reported fields, not power-button-to-ready stopwatch measurements.",
                     "Missing event fields, unavailable logs or commands are unknown, not zero.",
                     "No arbitrary logs, executable names, hostnames, user names, SIDs or raw event text exported.",
                     "Windows event 100/200 records are bounded; Linux systemd-analyze is current boot only, shutdown timing unavailable."]}
    if system=="Windows":
        raw,error=query(windows_command(count),cancel=cancel)
        if error:report["errors"].append(error)
        else:
            try:report["events"],filtered=parse_windows_events(raw,count)
            except (ValueError,ET.ParseError,TypeError):report["errors"].append("diagnostic XML could not be parsed")
            else:
                if filtered:report["errors"].append(f"{filtered} nonmatching records ignored")
                if not report["events"]:report["errors"].append("no matching diagnostics events exposed")
    elif system=="Linux":
        uptime,started=linux_uptime()
        report["uptime_seconds"]=uptime;report["estimated_boot_start_utc"]=started
        if uptime is None:report["errors"].append("uptime unavailable")
        executable=next((str(p) for p in (Path("/usr/bin/systemd-analyze"),Path("/bin/systemd-analyze")) if p.is_file()),None)
        if executable and not cancel():
            raw,error=query([executable,"time"],cancel=cancel)
            if error:report["errors"].append(error)
            else:
                dur,components=parse_systemd(raw.decode("utf-8",errors="replace"))
                if dur is None and not components:report["errors"].append("systemd-analyze duration unavailable")
                else:
                    report["events"].append({"kind":"boot","event_id":None,"source":"linux_systemd_analyze",
                        "recorded_utc":None,"phase_start_utc":started,"phase_end_utc":None,
                        "duration_ms":dur,"components":components})
        else:report["errors"].append("systemd-analyze unavailable or cancelled")
    else:report["errors"].append("platform not supported")
    return report


def valid_number(x):
    return type(x) in (int,float) and math.isfinite(x) and 0<=x<=10**12


def read_snapshot(path):
    with Path(path).open("rb") as f:data=f.read(MAX_XML+1)
    if len(data)>MAX_XML:raise ValueError("snapshot exceeds 4 MiB")
    raw=json.loads(data)
    if not isinstance(raw,dict):raise ValueError("invalid snapshot")
    if raw.get("schema")!=1 or raw.get("kind")!="boot_diary_snapshot":raise ValueError("not a supported snapshot")
    if raw.get("platform") not in ("Windows","Linux"):raise ValueError("unsupported platform")
    if not utc_text(raw.get("captured_utc")):raise ValueError("invalid capture timestamp")
    events=raw.get("events")
    if not isinstance(events,list) or len(events)>50:raise ValueError("invalid events")
    sanitized=[]
    allowed_components={"main_path_ms","post_boot_ms","firmware_ms","loader_ms","kernel_ms","initrd_ms","userspace_ms"}
    for e in events:
        if not isinstance(e,dict) or e.get("kind") not in ("boot","shutdown") or e.get("source") not in ("windows_diagnostics","linux_systemd_analyze"):
            raise ValueError("invalid event")
        if e["source"]=="windows_diagnostics" and (raw["platform"]!="Windows" or e.get("event_id")!=(100 if e["kind"]=="boot" else 200)):
            raise ValueError("mismatched Windows event")
        if e["source"]=="linux_systemd_analyze" and (raw["platform"]!="Linux" or e["kind"]!="boot" or e.get("event_id") is not None):
            raise ValueError("mismatched Linux event")
        value=e.get("duration_ms")
        if value is not None and not valid_number(value):raise ValueError("invalid duration")
        comp=e.get("components",{})
        if not isinstance(comp,dict):raise ValueError("invalid components")
        clean={}
        for key in allowed_components:
            if key in comp:
                v=comp[key]
                if v is not None and not valid_number(v):raise ValueError("invalid component duration")
                clean[key]=v
        sanitized.append({"kind":e["kind"],"source":e["source"],"event_id":e.get("event_id"),
                          "recorded_utc":utc_text(e.get("recorded_utc")),"phase_start_utc":utc_text(e.get("phase_start_utc")),
                          "phase_end_utc":utc_text(e.get("phase_end_utc")),"duration_ms":value,"components":clean})
    return {"schema":1,"kind":"boot_diary_snapshot","platform":raw["platform"],"captured_utc":utc_text(raw["captured_utc"]),
            "events":sanitized}


def latest(report,kind):
    rows=[x for x in report["events"] if x["kind"]==kind]
    return next(iter(sorted(rows,key=lambda x:x["recorded_utc"] or x["phase_start_utc"] or "",reverse=True)),None)


def summary(report,kind):
    rows=[e for e in report["events"] if e["kind"]==kind]
    vals=[e["duration_ms"] for e in rows if e["duration_ms"] is not None]
    return {"records":len(rows),"known_durations":len(vals),"latest_ms":latest(report,kind)["duration_ms"] if rows else None,
            "median_ms":statistics.median(vals) if vals else None}


def compare(before,after):
    if before["platform"]!=after["platform"]:raise ValueError("platforms differ")
    if datetime.fromisoformat(after["captured_utc"])<=datetime.fromisoformat(before["captured_utc"]):raise ValueError("after snapshot must be later")
    changes={}
    for kind in ("boot","shutdown"):
        a=latest(before,kind);b=latest(after,kind)
        if not a or not b:
            changes[kind]={"status":"unavailable","before_ms":a["duration_ms"] if a else None,
                           "after_ms":b["duration_ms"] if b else None,"delta_ms":None};continue
        same=None
        at=a["recorded_utc"] or a["phase_start_utc"];bt=b["recorded_utc"] or b["phase_start_utc"]
        if at and bt and a["source"]==b["source"]:
            diff=abs((datetime.fromisoformat(at)-datetime.fromisoformat(bt)).total_seconds())
            # Linux boot estimate from uptime/wallclock is approximate.
            same=diff<120 if a["source"]=="linux_systemd_analyze" else at==bt
        av=a["duration_ms"];bv=b["duration_ms"]
        status="same_event_possible" if same else "unavailable" if same is None or av is None or bv is None else "observed_difference"
        changes[kind]={"status":status,"before_ms":av,"after_ms":bv,
                       "delta_ms":bv-av if status=="observed_difference" else None,
                       "before_recorded_utc":at,"after_recorded_utc":bt}
    return {"schema":1,"kind":"boot_diary_comparison","platform":before["platform"],"changes":changes,
            "notes":["Observed different OS events only; same or unidentifiable records withhold deltas.",
                     "Linux timestamps are estimates from uptime and wall-clock; snapshots within 120s boot-start estimate may be the same boot.",
                     "Fast startup, cold boot, updates and different workload can change reported timing. No causality inferred."]}


def write_report(data,path):
    with Path(path).open("x",encoding="utf-8") as f:json.dump(data,f,indent=2,ensure_ascii=False,allow_nan=False);f.write("\n")


def fmt(v):
    return "unknown" if v is None else f"{v/1000:.3f}s"


def describe(report):
    if report["kind"]=="boot_diary_comparison":
        return "\n".join(f'{k}: {fmt(v["before_ms"])} → {fmt(v["after_ms"])} | {v["status"]} | delta {fmt(v["delta_ms"])}' for k,v in report["changes"].items())
    lines=[f'{report["platform"]} | {len(report["events"])} bounded records']
    for kind in ("boot","shutdown"):
        s=summary(report,kind)
        lines.append(f'{kind}: {s["records"]} records, {s["known_durations"]} known | latest {fmt(s["latest_ms"])} | median {fmt(s["median_ms"])}')
    for item in report.get("errors",[]):lines.append("UNAVAILABLE: "+item)
    lines.append("OS-reported evidence only; no startup changes.")
    return "\n".join(lines)
