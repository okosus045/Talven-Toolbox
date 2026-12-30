"""Offline timezone conversion and bounded working-hour intersection."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date,datetime,time,timedelta,timezone
from pathlib import Path
import re
from zoneinfo import ZoneInfo,ZoneInfoNotFoundError,available_timezones

UTC=timezone.utc

def zones():
    try:return sorted(available_timezones()|{"UTC"})
    except OSError:return ["UTC"]


def get_zone(name):
    if not isinstance(name,str) or not name or len(name)>100:raise ValueError("invalid IANA timezone")
    if name=="UTC":return UTC
    try:return ZoneInfo(name)
    except (ZoneInfoNotFoundError,ValueError) as exc:raise ValueError(f"IANA zone unavailable: {name}. Install local tzdata if missing.") from exc


def parse_date(value):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}",value):raise ValueError("date must be YYYY-MM-DD")
    try:d=date.fromisoformat(value)
    except ValueError as exc:raise ValueError("invalid calendar date") from exc
    if not 1900<=d.year<=2100:raise ValueError("date year must be 1900..2100")
    return d


def parse_clock(value):
    if not re.fullmatch(r"[0-9]{2}:[0-9]{2}",value):raise ValueError("time must be HH:MM")
    try:return time.fromisoformat(value)
    except ValueError as exc:raise ValueError("invalid 24-hour time") from exc


def resolve_local(local,zone):
    """Return all valid UTC instants for naive local wall time, sorted."""
    if local.tzinfo is not None:raise ValueError("expected naive local wall time")
    candidates=[]
    for fold in (0,1):
        instant=local.replace(tzinfo=zone,fold=fold).astimezone(UTC)
        if instant.astimezone(zone).replace(tzinfo=None)==local and instant not in candidates:
            candidates.append(instant)
    return tuple(sorted(candidates))


def iso(instant):
    return instant.isoformat(timespec="seconds")


def convert(source,day,clock,targets,choice=None):
    if choice not in (None,"earlier","later"):raise ValueError("choice must be earlier or later")
    if isinstance(day,str):day=parse_date(day)
    if isinstance(clock,str):clock=parse_clock(clock)
    source_zone=get_zone(source)
    if not targets or len(targets)>30:raise ValueError("select 1..30 target zones")
    names=list(dict.fromkeys([source,*targets]))
    resolved_zones={n:get_zone(n) for n in names}
    local=datetime.combine(day,clock)
    candidates=resolve_local(local,source_zone)
    result={"kind":"conversion","source":source,"requested_local":local.isoformat(timespec="minutes"),
            "status":"nonexistent" if not candidates else ("ambiguous" if len(candidates)>1 and choice is None else "resolved"),
            "message":"","choices":[],"selected":None}
    for idx,instant in enumerate(candidates):
        row={"choice":"earlier" if idx==0 else "later","utc":iso(instant),
             "zones":[{"zone":n,"local":iso(instant.astimezone(resolved_zones[n]))}
                      for n in names]}
        result["choices"].append(row)
    if not candidates:result["message"]="This local time does not exist due to a timezone transition. Select another time."
    elif len(candidates)>1 and choice is None:result["message"]="This local time occurs twice. Select earlier or later before choosing a single instant."
    else:
        result["selected"]=result["choices"][-1 if choice=="later" else 0]
        if len(candidates)==1:result["message"]="One UTC instant."
        else:result["message"]="Ambiguous time explicitly resolved using selected occurrence."
    return result


@dataclass(frozen=True)
class WorkingHours:
    zone:str
    start:time
    end:time
    weekdays_only:bool=False

    def __post_init__(self):
        if self.start==self.end:raise ValueError("work start and end must differ")
        if self.start.tzinfo or self.end.tzinfo:raise ValueError("work hours must be local wall times")
        get_zone(self.zone)


def parse_rule(value,weekdays_only=False):
    if "=" not in value:raise ValueError("work rule must be Zone=HH:MM-HH:MM")
    name,times=value.split("=",1)
    if times.count("-")!=1:raise ValueError("work rule must be Zone=HH:MM-HH:MM")
    a,b=times.split("-")
    return WorkingHours(name.strip(),parse_clock(a.strip()),parse_clock(b.strip()),weekdays_only)


def local_boundary(day,clock,zone):
    return resolve_local(datetime.combine(day,clock),zone)


def merged(intervals):
    result=[]
    for begin,end in sorted(intervals):
        if begin>=end:continue
        if result and begin<=result[-1][1]:
            result[-1]=(result[-1][0],max(result[-1][1],end))
        else:result.append((begin,end))
    return result


def intersect(a,b):
    result=[];i=j=0
    while i<len(a) and j<len(b):
        begin=max(a[i][0],b[j][0]);end=min(a[i][1],b[j][1])
        if begin<end:result.append((begin,end))
        if a[i][1]<=b[j][1]:i+=1
        else:j+=1
    return merged(result)


def overlap(source,day,rules,minimum_minutes=30):
    if isinstance(day,str):day=parse_date(day)
    if not 1<=len(rules)<=30:raise ValueError("select 1..30 work-hour rules")
    if type(minimum_minutes) is not int or not 1<=minimum_minutes<=1440:raise ValueError("minimum meeting length must be 1..1440 minutes")
    if len({r.zone for r in rules})!=len(rules):raise ValueError("each work rule must have a distinct timezone")
    src=get_zone(source)
    nextday=day+timedelta(days=1)
    starts=local_boundary(day,time(0),src);ends=local_boundary(nextday,time(0),src)
    result={"kind":"work_overlap","source":source,"date":day.isoformat(),"minimum_minutes":minimum_minutes,
            "coverage_complete":True,"utc_window":None,"windows":[],"warnings":[],
            "rules":[{"zone":r.zone,"start":r.start.isoformat(timespec="minutes"),
                      "end":r.end.isoformat(timespec="minutes"),"weekdays_only":r.weekdays_only} for r in rules]}
    if len(starts)!=1 or len(ends)!=1 or starts[0]>=ends[0]:
        result["coverage_complete"]=False
        result["warnings"].append("Source local day boundary is ambiguous or nonexistent; no overlap inferred.")
        return result
    begin,end=starts[0],ends[0]
    result["utc_window"]=[iso(begin),iso(end)]
    common=[(begin,end)]
    for rule in rules:
        zone=get_zone(rule.zone)
        # Overnight windows can start on preceding local day.
        first=begin.astimezone(zone).date()-timedelta(days=1)
        last=end.astimezone(zone).date()
        if (last-first).days>5:raise ValueError("unexpected timezone date range")
        intervals=[]
        current=first
        while current<=last:
            if not rule.weekdays_only or current.weekday()<5:
                stop_day=current+timedelta(days=1) if rule.end<rule.start else current
                sa=local_boundary(current,rule.start,zone)
                ea=local_boundary(stop_day,rule.end,zone)
                if len(sa)!=1 or len(ea)!=1:
                    # For a gap, fold-based assignments are not valid instants.
                    # They are used only to conservatively skip entirely out-of-day
                    # work windows, never to propose meeting slots.
                    def rough(d,c,valid):
                        n=datetime.combine(d,c)
                        return valid or tuple(n.replace(tzinfo=zone,fold=f).astimezone(UTC) for f in (0,1))
                    if min(rough(current,rule.start,sa))<end and max(rough(stop_day,rule.end,ea))>begin:
                        result["coverage_complete"]=False
                        result["warnings"].append(f"{rule.zone}, {current.isoformat()}: work boundary ambiguous/nonexistent; window omitted.")
                elif sa[0]>=ea[0]:
                    result["coverage_complete"]=False
                    result["warnings"].append(f"{rule.zone}, {current.isoformat()}: work interval resolves to nonpositive length; omitted.")
                else:
                    a=max(begin,sa[0]);b=min(end,ea[0])
                    if a<b:intervals.append((a,b))
            current+=timedelta(days=1)
        common=intersect(common,merged(intervals))
    for a,b in common:
        minutes=(b-a).total_seconds()/60
        if minutes<minimum_minutes:continue
        result["windows"].append({"utc_start":iso(a),"utc_end":iso(b),"minutes":minutes,
            "local":[{"zone":r.zone,"start":iso(a.astimezone(get_zone(r.zone))),
                      "end":iso(b.astimezone(get_zone(r.zone)))} for r in rules]})
    return result


def conversion_text(r):
    lines=[f'Conversion: {r["requested_local"]} in {r["source"]}',r["message"]]
    if r["selected"]:
        rows=[r["selected"]]
    else:rows=r["choices"]
    for row in rows:
        lines.append(f'{row["choice"].upper()}: UTC {row["utc"]}')
        lines.extend(f'  {x["zone"]}: {x["local"]}' for x in row["zones"])
    return "\n".join(lines)


def overlap_text(r):
    lines=[f'Work overlap for {r["date"]} in {r["source"]}',
           f'Complete boundary coverage: {"yes" if r["coverage_complete"] else "NO"}',
           "Rules: "+", ".join(f'{x["zone"]} {x["start"]}–{x["end"]}'+(" weekday starts only" if x["weekdays_only"] else " daily") for x in r["rules"])]
    if r["utc_window"]:lines.append("Source day in UTC: "+" → ".join(r["utc_window"]))
    for i,w in enumerate(r["windows"],1):
        lines.append(f'{i}. UTC {w["utc_start"]} → {w["utc_end"]} ({w["minutes"]:g} minutes)')
        lines.extend(f'   {q["zone"]}: {q["start"]} → {q["end"]}' for q in w["local"])
    if not r["windows"]:lines.append("No qualifying resolved windows."+(" Coverage is incomplete; absence is not confirmed." if not r["coverage_complete"] else ""))
    lines.extend("WARNING: "+s for s in r["warnings"])
    return "\n".join(lines)


def write_text(value,path):
    with Path(path).open("x",encoding="utf-8",newline="\n") as f:f.write(value+"\n")
