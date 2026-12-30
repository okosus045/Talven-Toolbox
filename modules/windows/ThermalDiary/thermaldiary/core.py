"""Bounded offline CSV interpretation. Never accesses hardware or executes input."""
import csv, io, math, re, json
from datetime import datetime
from pathlib import Path
from dataclasses import dataclass

MAX_BYTES=32*1024*1024
MAX_ROWS=200_000
MAX_COLS=256
MAX_CELLS=4_000_000
class Cancelled(Exception): pass
def check(cancel):
    if cancel and cancel.is_set(): raise Cancelled("Cancelled")
@dataclass
class Log:
    columns:list
    rows:list
    clock_width:int
    delimiter:str
    date_order:str

def timestamp(value, order):
    v=value.strip()
    # ISO first; ordinary naive local wall time only. Explicit offset retains absolute ordering.
    try:
        if re.match(r"^\d{4}-\d{2}-\d{2}[ T]",v): return datetime.fromisoformat(v)
    except ValueError: pass
    v=re.sub(r"(\d{2}:\d{2}:\d{2}),(\d+)$",r"\1.\2",v)
    for fmt in ("%Y/%m/%d","%Y.%m.%d", "%d.%m.%Y" if order!="mdy" else "%m.%d.%Y",
                "%d/%m/%Y" if order=="dmy" else "%m/%d/%Y" if order=="mdy" else "%Y-%m-%d"):
        for clock in ("%H:%M:%S.%f","%H:%M:%S","%H:%M","%I:%M:%S %p","%I:%M %p"):
            try:return datetime.strptime(v,f"{fmt} {clock}")
            except ValueError: pass
    raise ValueError("Unrecognized timestamp; use ISO or select DMY/MDY for slash dates.")

def load(path,date_order="auto",cancel=None):
    if date_order not in ("auto","dmy","mdy"):raise ValueError("Invalid date order")
    p=Path(path)
    if not p.is_file():raise ValueError("Select a regular CSV file")
    with p.open("rb") as f:raw=f.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:raise ValueError("CSV exceeds 32 MiB")
    check(cancel)
    try:
        s=raw.decode("utf-16" if raw.startswith((b"\xff\xfe",b"\xfe\xff")) else "utf-8-sig")
    except UnicodeError:s=raw.decode("cp1252")
    if "\x00" in s:raise ValueError("Unsupported text encoding")
    first=s.partition("\n")[0].rstrip("\r")
    if not first:raise ValueError("Empty log")
    # Quote-aware choose dialect, require recognizable timestamp header.
    choices=[]
    for delim in (";",",","\t"):
        try:
            h=next(csv.reader([first],delimiter=delim,strict=True))
            if len(h)>1 and h[0].strip().lower() in ("date","time","timestamp","datetime","date time","date/time",""):choices.append((len(h),delim))
        except csv.Error:pass
    if not choices:raise ValueError("CSV must start with Date/Time, Timestamp, or LHM Time/blank header")
    delim=max(choices)[1]
    reader=csv.reader(io.StringIO(s,newline=""),delimiter=delim,strict=True)
    try:
        header=next(reader)
        while header and not header[-1].strip():header.pop()
        if not 2<=len(header)<=MAX_COLS:raise ValueError("Unsupported column count")
        width=2 if len(header)>2 and header[0].strip().lower()=="date" and header[1].strip().lower()=="time" else 1
        rows=[]; previous=None
        names=header[width:]
        for line,row in enumerate(reader,2):
            check(cancel)
            if line>MAX_ROWS+3 or line*len(header)>MAX_CELLS:raise ValueError("CSV row/cell limit exceeded")
            if not any(x.strip() for x in row):continue
            if len(row)>len(header) and all(not x.strip() for x in row[len(header):]):row=row[:len(header)]
            if len(row)!=len(header):raise ValueError(f"Incorrect width at row {line}")
            try:t=timestamp(" ".join(row[:width]),date_order)
            except ValueError:
                # LHM two-header form: second row contains sensor display names, not timestamp.
                if line==2 and all(x.startswith("/") for x in names) and all(row[width:]):
                    names=row[width:];continue
                raise ValueError(f"Invalid timestamp at row {line}; choose DMY/MDY if applicable")
            if previous is not None:
                try:d=(t-previous).total_seconds()
                except TypeError:raise ValueError("Mixed offset-aware and naive timestamps") from None
                if d<=0:raise ValueError(f"Non-increasing time at row {line}; split logs at clock resets or duplicate timestamps")
            previous=t;rows.append((t,row[width:]))
        if not rows:raise ValueError("No sample rows")
        return Log(names,rows,width,delim,date_order)
    except csv.Error as e:raise ValueError("Malformed CSV") from e

def number(cell,unit):
    v=cell.strip()
    if not v:return None
    v=v.replace(",",".")
    if not re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)",v):return None
    n=float(v)
    if not math.isfinite(n):return None
    if unit=="F":n=(n-32)*5/9
    return n if -273.15<=n<=1000 else None

def analyze(log,columns,threshold=80.0,max_gap=10.0,unit="C",cancel=None):
    if not math.isfinite(threshold) or not -273.15<=threshold<=1000:raise ValueError("Threshold must be finite Celsius")
    if not math.isfinite(max_gap) or not 0<max_gap<=3600:raise ValueError("Gap limit must be >0 and <=3600 s")
    if unit not in ("C","F"):raise ValueError("Unknown input unit")
    columns=list(dict.fromkeys(columns))
    if not columns or len(columns)>32 or any(not 1<=i<=len(log.columns) for i in columns):raise ValueError("Choose 1–32 valid temperature column numbers")
    start=log.rows[0][0]; span=(log.rows[-1][0]-start).total_seconds()
    result=[]
    for i in columns:
        check(cancel)
        vals=[];prior=None;known=above=0.;bins={}
        for t,row in log.rows:
            check(cancel)
            v=number(row[i-1],unit);offset=(t-start).total_seconds()
            if v is not None:
                vals.append(v)
                b=min(119,int(offset/span*120)) if span else 0
                low,high,count=bins.get(b,(v,v,0));bins[b]=(min(low,v),max(high,v),count+1)
            if prior is not None:
                ptime,pval=prior;dt=offset-ptime
                if pval is not None and v is not None and 0<dt<=max_gap:
                    known+=dt
                    if pval>threshold:above+=dt
            prior=(offset,v)
        vals.sort()
        result.append(dict(column=i,samples=len(vals),missing=len(log.rows)-len(vals),peak_c=round(vals[-1],3) if vals else None,
            p95_c=round(vals[math.ceil(.95*len(vals))-1],3) if vals else None,known_seconds=round(known,3),
            above_seconds=round(above,3),unknown_seconds=round(max(0,span-known),3),
            bins=[dict(index=b,min_c=round(x[0],3),max_c=round(x[1],3),samples=x[2]) for b,x in sorted(bins.items())]))
    return dict(schema=1,span_seconds=round(span,3),threshold_c=threshold,max_gap_seconds=max_gap,
        interval_method="left-sample estimate; both endpoints valid, gap bounded; no extrapolation",unit=unit,columns=result,
        caveat="Recorded values only; not live measurements or hardware safety assessment.")
def write_report(path,report):
    with open(path,"x",encoding="utf-8") as f:json.dump(report,f,indent=2,allow_nan=False)
