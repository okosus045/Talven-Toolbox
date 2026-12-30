"""Read-only local storage health evidence. No tests, writes or elevation."""
from __future__ import annotations

from datetime import datetime,timezone
import json
import math
import os
from pathlib import Path
import platform
import re
import stat
import subprocess
import time

MAX_DISKS=32
MAX_OUTPUT=2*1024*1024

# Fixed query; only explicit fields emitted. No DeviceId, UniqueId, serial,
# friendly name, model, mount path or arbitrary CIM data.
WINDOWS_SCRIPT=r"""
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$disks=@(Get-PhysicalDisk -ErrorAction Stop)
$items=@()
foreach ($d in ($disks | Select-Object -First 32)) {
    $counter=$null
    $state='unavailable'
    try {
        $counter=Get-StorageReliabilityCounter -PhysicalDisk $d -ErrorAction Stop | Select-Object -First 1
        if ($null -ne $counter) { $state='reported' }
    } catch { $state='unavailable' }
    $items+= [pscustomobject]@{
        size_bytes=$d.Size
        media_type=[string]$d.MediaType
        bus_type=[string]$d.BusType
        health=[string]$d.HealthStatus
        operational=@($d.OperationalStatus | ForEach-Object {[string]$_})
        reliability_status=$state
        temperature_c=$counter.Temperature
        wear_percent_used=$counter.Wear
        power_on_hours=$counter.PowerOnHours
        read_errors_uncorrected=$counter.ReadErrorsUncorrected
        write_errors_uncorrected=$counter.WriteErrorsUncorrected
    }
}
[pscustomobject]@{ disks=@($items); truncated=($disks.Count -gt 32) } | ConvertTo-Json -Compress -Depth 4
""".strip()

BUS={"sata":"SATA","ata":"ATA","sas":"SAS","scsi":"SCSI","nvme":"NVMe","usb":"USB","raid":"RAID",
     "virtual":"Virtual","file backed virtual":"File-backed virtual","filebackedvirtual":"File-backed virtual",
     "storage spaces":"Storage Spaces","spaces":"Storage Spaces","iscsi":"iSCSI","virtio":"VirtIO",
     "mmc":"MMC","sd":"SD","fc":"Fibre Channel","fibre channel":"Fibre Channel","atapi":"ATAPI"}
MEDIA={"ssd":"SSD","hdd":"HDD","scm":"SCM"}
HEALTH={"healthy":"Healthy","warning":"Warning","unhealthy":"Unhealthy","unknown":"Unknown"}
OPS={x.casefold():x for x in ("OK","Degraded","Predictive Failure","Error","Stressed","Non-Recoverable Error",
                             "Starting","Stopping","Stopped","In Service","No Contact","Lost Communication",
                             "Supporting Entity in Error","Completed","Power Mode","Unknown","Running","Online","Offline")}


class Cancelled(Exception):pass


def utc():return datetime.now(timezone.utc).isoformat()


def fixed_exe(names):
    for name in names:
        if Path(name).is_file() and os.access(name,os.X_OK):return name
    return None


def windows_command():
    base=r"C:\Windows\System32"
    if os.name=="nt":
        try:
            import ctypes
            buffer=ctypes.create_unicode_buffer(32768)
            n=ctypes.windll.kernel32.GetSystemDirectoryW(buffer,len(buffer))
            if n and n<len(buffer):base=buffer.value
        except (OSError,AttributeError):pass
    exe=str(Path(base)/"WindowsPowerShell"/"v1.0"/"powershell.exe")
    return [exe,"-NoLogo","-NoProfile","-NonInteractive","-Command",WINDOWS_SCRIPT]


def query(args,cancel=lambda:False,timeout=12):
    if cancel():return None,None,"cancelled"
    env=dict(os.environ);env["LC_ALL"]="C"
    try:
        p=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                           env=env,shell=False,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0) if os.name=="nt" else 0)
    except OSError:return None,None,"query unavailable"
    deadline=time.monotonic()+timeout
    try:
        while True:
            try:
                raw,_=p.communicate(timeout=.2)
                if len(raw)>MAX_OUTPUT:return None,p.returncode,"query output limit exceeded"
                return raw,p.returncode,None
            except subprocess.TimeoutExpired:
                if cancel() or time.monotonic()>=deadline:
                    p.kill();p.communicate();return None,None,"cancelled or timed out"
    finally:
        if p.poll() is None:p.kill();p.communicate()


def numeric(value,lo=0,hi=2**64-1):
    if isinstance(value,str):
        if not re.fullmatch(r"-?\d+(?:\.\d+)?",value.strip()) or len(value)>25:return None
        try:value=float(value) if "." in value else int(value)
        except (ValueError,OverflowError):return None
    if type(value) not in (int,float) or not lo<=value<=hi:return None
    if isinstance(value,float) and not math.isfinite(value):return None
    return value


def enum(value,allowed):
    return allowed.get(value.strip().casefold(),"Unknown") if isinstance(value,str) else "Unknown"


def empty_disk(index):
    return {"disk":f"Disk {index}","size_bytes":None,"media_type":"Unknown","bus_type":"Unknown",
            "health":"Unknown","health_source":None,"operational":[],"temperature_c":None,"temperature_source":None,
            "wear_percent_used":None,"power_on_hours":None,"read_errors_uncorrected":None,"write_errors_uncorrected":None,
            "nvme_media_errors":None,"nvme_critical_warning":None,"reliability_status":"unavailable"}


def parse_windows(raw):
    obj=json.loads(raw)
    if not isinstance(obj,dict) or not isinstance(obj.get("disks"),list):raise ValueError("invalid inventory output")
    disks=[]
    for i,d in enumerate(obj["disks"][:MAX_DISKS],1):
        if not isinstance(d,dict):continue
        row=empty_disk(i)
        row["size_bytes"]=numeric(d.get("size_bytes"))
        row["media_type"]=enum(d.get("media_type"),MEDIA)
        row["bus_type"]=enum(d.get("bus_type"),BUS)
        row["health"]=enum(d.get("health"),HEALTH)
        if row["health"]!="Unknown":row["health_source"]="Windows PhysicalDisk"
        ops=d.get("operational",[])
        if isinstance(ops,list):row["operational"]=[enum(s,OPS) for s in ops[:10]]
        row["reliability_status"]="reported" if d.get("reliability_status")=="reported" else "unavailable"
        if row["reliability_status"]=="reported":
            row["temperature_c"]=numeric(d.get("temperature_c"),-40,125)
            if row["temperature_c"] is not None:row["temperature_source"]="Windows StorageReliabilityCounter"
            row["wear_percent_used"]=numeric(d.get("wear_percent_used"),0,100)
            for key in ("power_on_hours","read_errors_uncorrected","write_errors_uncorrected"):
                row[key]=numeric(d.get(key))
        disks.append(row)
    return disks,bool(obj.get("truncated")) or len(obj["disks"])>MAX_DISKS


def read_text(path):
    try:return path.read_text(encoding="ascii").strip()
    except (OSError,UnicodeError):return None


def kernel_name(value):
    return isinstance(value,str) and re.fullmatch(r"[A-Za-z0-9._-]{1,64}",value) is not None and value not in (".","..")


def sysfs_temperature(root,name):
    if not kernel_name(name):return None
    # Only sensor drivers specifically representing disks; never choose a generic CPU/GPU sensor.
    for pattern in ("device/hwmon/hwmon*","hwmon/hwmon*"):
        try:paths=sorted((root/name).glob(pattern))[:8]
        except OSError:continue
        for sensor in paths:
            if read_text(sensor/"name") not in ("drivetemp","nvme"):continue
            val=numeric(read_text(sensor/"temp1_input"),-40000,125000)
            if val is not None:return val/1000
    return None


def parse_lsblk(raw,sysfs=Path("/sys/class/block")):
    obj=json.loads(raw)
    if not isinstance(obj,dict) or not isinstance(obj.get("blockdevices"),list):raise ValueError("invalid lsblk output")
    disks=[];names=[];total=0
    for d in obj["blockdevices"]:
        if not isinstance(d,dict) or d.get("type")!="disk" or not kernel_name(d.get("name")):continue
        total+=1
        if len(disks)>=MAX_DISKS:continue
        row=empty_disk(len(disks)+1);name=d["name"]
        row["size_bytes"]=numeric(d.get("size"))
        rota=d.get("rota")
        if rota in (True,1,"1"):row["media_type"]="HDD (rotational flag)"
        elif rota in (False,0,"0"):row["media_type"]="Non-rotational (reported flag)"
        row["bus_type"]=enum(d.get("tran"),BUS)
        state=read_text(sysfs/name/"device/state")
        if state:row["operational"]=[enum(state,OPS)] # not health
        row["temperature_c"]=sysfs_temperature(sysfs,name)
        if row["temperature_c"] is not None:row["temperature_source"]="Linux disk hwmon"
        disks.append(row);names.append(name)
    return disks,names,total>MAX_DISKS


def sysfs_inventory(root=Path("/sys/class/block")):
    """Fallback for ordinary kernel disk names; do not infer physical health."""
    disks=[];names=[];total=0
    try:entries=sorted(root.iterdir())
    except OSError:return disks,names,False
    for p in entries:
        name=p.name
        # Exclude partitions and virtual loop/RAM/mapper devices. VirtIO and
        # similar disk names may still be virtual, and are not assumed physical.
        if not re.fullmatch(r"(?:sd[a-z]+|hd[a-z]+|vd[a-z]+|xvd[a-z]+|nvme[0-9]+n[0-9]+|mmcblk[0-9]+)",name):
            continue
        if (p/"partition").exists():continue
        total+=1
        if len(disks)>=MAX_DISKS:continue
        row=empty_disk(len(disks)+1)
        sectors=numeric(read_text(p/"size"),0,(2**64-1)//512)
        row["size_bytes"]=sectors*512 if sectors is not None else None
        rota=read_text(p/"queue/rotational")
        if rota=="1":row["media_type"]="HDD (rotational flag)"
        elif rota=="0":row["media_type"]="Non-rotational (reported flag)"
        state=read_text(p/"device/state")
        if state:row["operational"]=[enum(state,OPS)]
        row["temperature_c"]=sysfs_temperature(root,name)
        if row["temperature_c"] is not None:row["temperature_source"]="Linux disk hwmon"
        disks.append(row);names.append(name)
    return disks,names,total>MAX_DISKS


def smart_command(exe,name):
    if not kernel_name(name):raise ValueError("invalid kernel device name")
    # Explicit read-only health/attributes, standby guard. No self-tests.
    return [exe,"-n","standby","-H","-A","-j","/dev/"+name]


def parse_smart(raw,exit_code):
    obj=json.loads(raw)
    if not isinstance(obj,dict):raise ValueError("invalid SMART output")
    def get(group,key):
        value=obj.get(group)
        return value.get(key) if isinstance(value,dict) else None
    passed=get("smart_status","passed")
    health="SMART passed (reported)" if passed is True else "SMART failed (reported)" if passed is False else "Unknown"
    temperature=numeric(get("temperature","current"),-40,125)
    if temperature is None:temperature=numeric(get("nvme_smart_health_information_log","temperature"),-40,125)
    hours=numeric(get("power_on_time","hours"))
    if hours is None:hours=numeric(get("nvme_smart_health_information_log","power_on_hours"))
    data={"health":health,"temperature_c":temperature,"power_on_hours":hours,
          "wear_percent_used":numeric(get("nvme_smart_health_information_log","percentage_used"),0,255),
          "nvme_media_errors":numeric(get("nvme_smart_health_information_log","media_errors")),
          "nvme_critical_warning":numeric(get("nvme_smart_health_information_log","critical_warning"),0,255)}
    known=health!="Unknown" or any(v is not None for k,v in data.items() if k!="health")
    # smartctl bitmask: bits 0..2 indicate query/device/SMART command
    # problems. Nonzero health bits can coexist with actual valid fields.
    partial=exit_code is None or exit_code<0 or bool(exit_code&7)
    return data,("reported partial" if partial and known else "reported" if known else "unavailable")


def inventory(*,system=None,smart=False,cancel=lambda:False,runner=query,sysfs=Path("/sys/class/block")):
    system=system or platform.system()
    report={"schema":1,"kind":"drive_health_evidence","captured_utc":utc(),"platform":system,"disks":[],
            "truncated":False,"errors":[],"smart_requested":bool(smart),
            "notes":["OS/controller-reported evidence only; no predictive guarantee or pass/fail derived from missing data.",
                     "Disk labels are report-local indexes, not stable hardware IDs. No serials, mount paths, device paths, models or friendly names exported.",
                     "Linux lsblk disk inventory may include virtual devices; rotational flag does not prove SSD technology.",
                     "Windows wear and NVMe percentage used are reported usage estimates, not remaining lifespan.",
                     "No self-tests, stress tests, raw writes, repair, elevation or background monitoring.",
                     "Temperature/health unavailable means unknown; a seemingly healthy result does not guarantee future safety."]}
    if system=="Windows":
        if smart:report["errors"].append("Optional smartctl query is Linux-only; Windows uses StorageReliabilityCounter.")
        raw,status,error=runner(windows_command(),cancel=cancel,timeout=35)
        if error or status!=0:report["errors"].append(error or f"Storage query exit code {status}")
        else:
            try:report["disks"],report["truncated"]=parse_windows(raw)
            except (ValueError,TypeError):report["errors"].append("Storage output unavailable or invalid")
    elif system=="Linux":
        lsblk=fixed_exe(("/usr/bin/lsblk","/bin/lsblk"))
        fallback=False
        if not lsblk:
            report["errors"].append("lsblk unavailable; using bounded sysfs fallback");fallback=True
        else:
            raw,status,error=runner([lsblk,"-J","-b","-d","-o","NAME,TYPE,SIZE,ROTA,TRAN"],cancel=cancel,timeout=12)
            if error or status!=0:
                report["errors"].append((error or f"lsblk exit code {status}")+"; using sysfs fallback");fallback=True
            else:
                try:report["disks"],names,report["truncated"]=parse_lsblk(raw,sysfs)
                except (ValueError,TypeError):
                    report["errors"].append("lsblk output invalid; using sysfs fallback");fallback=True
        if fallback:
            report["disks"],names,report["truncated"]=sysfs_inventory(sysfs)
            report["notes"].append("Linux sysfs fallback uses recognizable whole-disk names and 512-byte sector count; bus and physical status may be unknown.")
        if cancel():raise Cancelled("inventory cancelled")
        if smart:
            smartctl=fixed_exe(("/usr/sbin/smartctl","/usr/bin/smartctl","/sbin/smartctl"))
            if not smartctl:report["errors"].append("smartctl unavailable; no installation attempted")
            else:
                report["notes"].append("Opt-in smartctl uses standby guard; hardware may still wake if unsupported. Nonzero health bitmask may contain reported evidence.")
                deadline=time.monotonic()+60
                for disk,name in zip(report["disks"],names):
                    if cancel():raise Cancelled("inventory cancelled")
                    if time.monotonic()>=deadline:
                        disk["reliability_status"]="not queried (budget limit)";continue
                    try:st=Path("/dev",name).lstat()
                    except OSError:disk["reliability_status"]="device node unavailable";continue
                    if not stat.S_ISBLK(st.st_mode):disk["reliability_status"]="device node not a local block device";continue
                    raw,code,error=runner(smart_command(smartctl,name),cancel=cancel,timeout=min(5,max(.2,deadline-time.monotonic())))
                    if error or raw is None:
                        disk["reliability_status"]="SMART unavailable";continue
                    try:data,rs=parse_smart(raw,code)
                    except (ValueError,TypeError):disk["reliability_status"]="SMART unavailable";continue
                    disk["reliability_status"]=rs
                    if data["health"]!="Unknown":
                        disk["health"]=data["health"];disk["health_source"]="smartctl report"
                    if data["temperature_c"] is not None:
                        disk["temperature_c"]=data["temperature_c"];disk["temperature_source"]="smartctl report"
                    for key in ("power_on_hours","wear_percent_used","nvme_media_errors","nvme_critical_warning"):
                        disk[key]=data[key]
    else:report["errors"].append("platform unsupported")
    if cancel():raise Cancelled("inventory cancelled")
    if not report["disks"]:report["errors"].append("No visible supported disk records.")
    return report


def value(v,suffix=""):
    return "unknown" if v is None else f"{v:g}{suffix}"


def capacity(n):
    return "unknown" if n is None else f"{n/(1024**3):.2f} GiB"


def describe(report):
    lines=[f'{report["platform"]}: {len(report["disks"])} observed disks'+(" (truncated)" if report["truncated"] else "")]
    for d in report["disks"]:
        lines.append(f'{d["disk"]} | {capacity(d["size_bytes"])} | {d["media_type"]} | {d["bus_type"]}\n'
                     f'  Health: {d["health"]}; temperature {value(d["temperature_c"]," °C")}; wear used {value(d["wear_percent_used"],"%")}; reliability {d["reliability_status"]}')
    lines.extend("UNAVAILABLE: "+x for x in report["errors"])
    lines.append("Reported evidence only, not a remaining-life prediction.")
    return "\n".join(lines)


def write_report(data,path):
    with Path(path).open("x",encoding="utf-8") as f:json.dump(data,f,ensure_ascii=False,indent=2,allow_nan=False);f.write("\n")
