"""Read-only battery/sleep observations. No power settings are changed."""
from __future__ import annotations
from datetime import datetime,timezone
import json
import math
import os
from pathlib import Path
import platform
import subprocess
import time
import xml.etree.ElementTree as ET

import psutil


def now():
    return datetime.now(timezone.utc).isoformat()


def text_file(path:Path):
    try:return path.read_text(encoding="utf-8").strip()
    except (OSError,UnicodeError):return None


def number(path:Path):
    try:
        n=int(text_file(path))
        return n if n>=0 else None
    except (ValueError,TypeError):return None


def valid_percent(v):
    return type(v) in (int,float) and math.isfinite(v) and 0<=v<=100


def linux_batteries(root=Path("/sys/class/power_supply")):
    """Read kernel sysfs attributes; fixture root may be substituted in tests."""
    batteries=[]
    line=[]
    errors=[]
    try: supplies=sorted(root.iterdir())
    except OSError as exc: return [],None,[f"power_supply unavailable ({exc.errno})"]
    for p in supplies:
        typ=text_file(p/"type")
        if typ=="Battery":
            if number(p/"present")==0:continue
            cap=number(p/"capacity")
            energy=[number(p/k) for k in ("energy_now","energy_full","energy_full_design","power_now")]
            charge_full=number(p/"charge_full");charge_design=number(p/"charge_full_design")
            health=(energy[1]/energy[2]*100 if energy[1] is not None and energy[2] else
                    charge_full/charge_design*100 if charge_full is not None and charge_design else None)
            batteries.append(dict(name=p.name,status=text_file(p/"status"),percent=cap if valid_percent(cap) else None,
                            energy_now_mwh=energy[0]/1000 if energy[0] is not None else None,
                            energy_full_mwh=energy[1]/1000 if energy[1] is not None else None,
                            energy_design_mwh=energy[2]/1000 if energy[2] is not None else None,
                            power_mw=energy[3]/1000 if energy[3] is not None else None,health_percent=health))
        elif typ and typ.lower() not in ("unknown","battery"):
            online=number(p/"online")
            if online in (0,1):line.append(bool(online))
    return batteries,any(line) if line else None,errors


def aggregate(values,key):
    nums=[v.get(key) for v in values]
    return sum(nums) if nums and all(n is not None for n in nums) else None


def snapshot(*,system=None,sysfs=None,psutil_reader=psutil.sensors_battery):
    system=system or platform.system()
    result={"schema":1,"kind":"battery_snapshot","utc":now(),"platform":system,"source":"psutil",
            "batteries":[],"battery_present":None,"percent":None,"plugged":None,
            "energy_now_mwh":None,"energy_full_mwh":None,"energy_design_mwh":None,"power_mw":None,
            "health_percent":None,"errors":[]}
    if system=="Linux":
        items,plugged,errors=linux_batteries(Path(sysfs) if sysfs is not None else Path("/sys/class/power_supply"))
        result["source"]="Linux power_supply sysfs"
        result["batteries"]=items;result["plugged"]=plugged;result["errors"]=errors
        if items:
            result["battery_present"]=True
            for key in ("energy_now_mwh","energy_full_mwh","energy_design_mwh","power_mw"):
                result[key]=aggregate(items,key)
            en=result["energy_now_mwh"];full=result["energy_full_mwh"];design=result["energy_design_mwh"]
            if en is not None and full and valid_percent(en/full*100):result["percent"]=en/full*100
            elif len(items)==1:result["percent"]=items[0]["percent"]
            if full is not None and design:result["health_percent"]=full/design*100
            elif len(items)==1:result["health_percent"]=items[0]["health_percent"]
        elif not errors:result["battery_present"]=False
        if sysfs is not None:return result
    try:
        b=psutil_reader()
    except (OSError,NotImplementedError,psutil.Error) as exc:
        result["errors"].append("OS battery status unavailable: "+type(exc).__name__)
        b=None
    if b is not None:
        result["battery_present"]=True
        if result["percent"] is None and valid_percent(b.percent):result["percent"]=b.percent
        if result["plugged"] is None and type(b.power_plugged) is bool:result["plugged"]=b.power_plugged
        if not result["batteries"]:result["source"]="psutil OS battery status"
    elif result["battery_present"] is None:
        result["errors"].append("No battery information exposed by the OS.")
    return result


def finite_number(n):
    return type(n) in (int,float) and math.isfinite(n)


def parse_time(s):
    if not isinstance(s,str):raise ValueError("invalid timestamp")
    x=datetime.fromisoformat(s)
    if x.tzinfo is None:raise ValueError("timestamp needs timezone")
    return x


def compare(before,after):
    for snap in (before,after):validate_snapshot(snap)
    hours=(parse_time(after["utc"])-parse_time(before["utc"])).total_seconds()/3600
    if hours<=0:raise ValueError("after snapshot must be later")
    if before["platform"]!=after["platform"]:raise ValueError("platforms differ")
    bnames=sorted(x["name"] for x in before["batteries"]);anames=sorted(x["name"] for x in after["batteries"])
    compatible=((not bnames and not anames) or bnames==anames) and before["battery_present"] is not False and after["battery_present"] is not False
    start=before["percent"];end=after["percent"]
    drop=start-end if compatible and start is not None and end is not None else None
    mwh1=before["energy_now_mwh"];mwh2=after["energy_now_mwh"]
    energy=mwh1-mwh2 if compatible and mwh1 is not None and mwh2 is not None else None
    return {"schema":1,"kind":"interval_report","before_utc":before["utc"],"after_utc":after["utc"],
            "elapsed_hours":hours,"start_percent":start,"end_percent":end,
            "net_drop_percentage_points":drop,"net_energy_drop_mwh":energy,
            "net_drop_pp_per_hour":drop/hours if drop is not None else None,
            "net_energy_drop_mwh_per_hour":energy/hours if energy is not None else None,
            "plugged_at_start":before["plugged"],"plugged_at_end":after["plugged"],
            "battery_identity_compatible":compatible,"continuous_sleep_verified":False,
            "cause":"unknown","notes":[
                "Endpoint comparison only; the laptop may have woken, been used, or charged in between.",
                "Positive drop means net battery loss; negative means net gain.",
                "Wall-clock elapsed time can be distorted by manual clock changes.",
                "Battery names are not unique hardware identifiers; a battery replacement may invalidate comparison.",
                "No process energy attribution. OS wake/request evidence is separate."
            ]}


def validate_snapshot(doc):
    if not isinstance(doc,dict) or doc.get("schema")!=1 or doc.get("kind")!="battery_snapshot":raise ValueError("invalid snapshot")
    parse_time(doc.get("utc"))
    if not isinstance(doc.get("platform"),str) or not isinstance(doc.get("batteries"),list):raise ValueError("invalid platform/batteries")
    for item in doc["batteries"]:
        if not isinstance(item,dict) or not isinstance(item.get("name"),str):raise ValueError("invalid battery")
    for name in ("battery_present","plugged"):
        if doc.get(name) is not None and type(doc[name]) is not bool:raise ValueError("invalid "+name)
    if doc.get("percent") is not None and not valid_percent(doc["percent"]):raise ValueError("invalid percent")
    for name in ("energy_now_mwh","energy_full_mwh","energy_design_mwh","power_mw","health_percent"):
        value=doc.get(name)
        if value is not None and (not finite_number(value) or value<0):raise ValueError("invalid "+name)
    # Mandatory fields for UI/comparison.
    for name in ("percent","plugged","battery_present","energy_now_mwh"):
        if name not in doc:raise ValueError("missing "+name)
    return doc


def read_snapshot(path):
    with Path(path).open("r",encoding="utf-8") as f:doc=json.load(f)
    return validate_snapshot(doc)


def write_json(doc,path):
    with Path(path).open("x",encoding="utf-8") as f:json.dump(doc,f,indent=2,ensure_ascii=False,allow_nan=False);f.write("\n")


# Fixed read-only command whitelist. Do not expose arbitrary arguments or shell.
WINDOWS_ARGS={"lastwake":("/lastwake",),"requests":("/requests",),"waketimers":("/waketimers",),
              "sleepstates":("/availablesleepstates",),"wakearmed":("/devicequery","wake_armed")}


def windows_executable():
    root=os.environ.get("SystemRoot",r"C:\Windows")
    path=Path(root)/"System32"/"powercfg.exe"
    return str(path)


def decode_output(raw):
    if isinstance(raw,str):return raw
    if raw.startswith((b"\xff\xfe",b"\xfe\xff")):return raw.decode("utf-16",errors="replace")
    try:return raw.decode("utf-8")
    except UnicodeError:
        # Windows console often uses OEM rather than process ANSI encoding.
        return raw.decode("oem" if os.name=="nt" else "latin-1",errors="replace")


def safe_run(args,cancel=lambda:False,timeout=12):
    if cancel():return {"ok":False,"error":"cancelled","output":""}
    try:
        p=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                           creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0) if os.name=="nt" else 0)
    except OSError as exc:return {"ok":False,"error":str(exc),"output":""}
    limit=time.monotonic()+timeout
    try:
        while True:
            # communicate reads the child output while waiting, avoids full pipe deadlock.
            try:
                raw,_=p.communicate(timeout=.2)
                return {"ok":p.returncode==0,"exit_code":p.returncode,
                        "output":decode_output(raw)[:16000]}
            except subprocess.TimeoutExpired:
                if cancel() or time.monotonic()>=limit:
                    p.kill();p.communicate()
                    return {"ok":False,"error":"cancelled or timed out","output":""}
    finally:
        if p.poll() is None:p.kill();p.communicate()


def evidence(*,system=None,cancel=lambda:False,runner=safe_run):
    system=system or platform.system()
    out={"schema":1,"kind":"sleep_evidence","utc":now(),"platform":system,"cause":"unknown","checks":{},
         "notes":["Raw OS-reported evidence, not proof of the cause or continuous sleep.",
                  "Power requests can prevent idle sleep; wake armed/timers indicate possible wake sources, not proof of a past wake.",
                  "A command error or empty result means unavailable, not no wake or requests."]}
    if system=="Windows":
        for key,args in WINDOWS_ARGS.items():
            if cancel():break
            out["checks"][key]=runner([windows_executable(),*args],cancel=cancel)
    elif system=="Linux":
        for key,path in (("sleep_states","/sys/power/state"),("sleep_mode","/sys/power/mem_sleep")):
            s=text_file(Path(path));out["checks"][key]={"ok":s is not None,"output":s or ""}
        # No root, no service changes. Request only matching kernel suspend lines.
        exe="/usr/bin/journalctl"
        if Path(exe).is_file() and not cancel():
            out["checks"]["kernel_sleep_events"]=runner([exe,"-k","--since","24 hours ago","--no-pager","-o","short-iso","-g","PM: suspend (entry|exit)|PM: hibernation"],cancel=cancel)
    else:
        out["checks"]["unsupported"]={"ok":False,"output":"","error":"No platform-specific sleep evidence"}
    return out


def parse_battery_report(path):
    """Import battery capacity fields from an existing powercfg XML report.

    Report schema varies; do not infer missing values or parse display localized HTML.
    """
    cap=16*1024*1024
    with Path(path).open("rb") as f:data=f.read(cap+1)
    if len(data)>cap:raise ValueError("XML report exceeds 16 MiB")
    try:
        if data.startswith((b"\xff\xfe",b"\xfe\xff")):content=data.decode("utf-16")
        elif data.startswith(b"<\x00"):content=data.decode("utf-16-le")
        elif data.startswith(b"\x00<"):content=data.decode("utf-16-be")
        else:content=data.decode("utf-8-sig")
    except UnicodeError as exc:raise ValueError("unsupported XML encoding") from exc
    check=content.upper()
    if "<!DOCTYPE" in check or "<!ENTITY" in check:raise ValueError("DTD or entity declarations prohibited")
    tree=ET.fromstring(content)
    def local(tag):return tag.rsplit("}",1)[-1].lower()
    if local(tree.tag)!="batteryreport":raise ValueError("expected a batteryreport XML root")
    records=[]
    for node in tree.iter():
        if local(node.tag)!="battery":continue
        fields={local(child.tag):(child.text or "").strip() for child in node}
        attrs={local(k):v for k,v in node.attrib.items()}
        attrs.update(fields)
        def n(k):
            try:
                v=int(attrs.get(k,""))
                return v if v>=0 else None
            except ValueError:return None
        design=n("designcapacity");full=n("fullchargecapacity");cycles=n("cyclecount")
        if design is not None or full is not None:
            records.append({"battery_index":len(records)+1,"design_capacity_mwh":design,"full_charge_capacity_mwh":full,
                            "cycle_count":cycles,"health_percent":full/design*100 if full is not None and design else None})
    return {"schema":1,"kind":"imported_battery_report","utc":now(),"batteries":records,
            "notes":["Only recognized integer capacity fields extracted; missing fields remain null.",
                     "Health is full charge capacity divided by design capacity, not a medical/safety judgment.",
                     "Battery serial numbers, report machine/user names and arbitrary XML text are not included."]}
