import csv, io, math, re, json, statistics
from pathlib import Path
from dataclasses import dataclass

MAX_BYTES=32*1024*1024
MAX_ROWS=300_000
MAX_COLS=256
MAX_CELLS=5_000_000
class Cancelled(Exception):pass
def check(cancel):
    if cancel and cancel.is_set():raise Cancelled("Cancelled")
@dataclass
class Log:
    columns:list
    rows:list

def load(path,delimiter="auto",cancel=None):
    p=Path(path)
    if not p.is_file():raise ValueError("Select a regular CSV file")
    with p.open("rb") as f:raw=f.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:raise ValueError("CSV exceeds 32 MiB")
    check(cancel)
    try:s=raw.decode("utf-16" if raw.startswith((b"\xff\xfe",b"\xfe\xff")) else "utf-8-sig")
    except UnicodeError:s=raw.decode("cp1252")
    if "\x00" in s:raise ValueError("Unsupported text encoding")
    if delimiter=="auto":
        first=s.partition("\n")[0]
        candidates=[]
        for d in (",",";","\t"):
            try:candidates.append((len(next(csv.reader([first],delimiter=d,strict=True))),d))
            except (csv.Error,StopIteration):pass
        if not candidates or max(candidates)[0]<=1:delimiter=","
        else:delimiter=max(candidates)[1]
    elif delimiter not in (",",";","\t"):raise ValueError("Unsupported delimiter")
    reader=csv.reader(io.StringIO(s,newline=""),delimiter=delimiter,strict=True)
    try:
        cols=next(reader,None)
        if not cols or not 1<=len(cols)<=MAX_COLS:raise ValueError("Invalid column count")
        rows=[]
        for i,r in enumerate(reader,2):
            check(cancel)
            if i>MAX_ROWS+1 or i*len(cols)>MAX_CELLS:raise ValueError("CSV row/cell limit exceeded")
            if not any(x.strip() for x in r):continue
            if len(r)!=len(cols):raise ValueError(f"Incorrect width at row {i}")
            rows.append((i,r))
        if not rows:raise ValueError("No frame rows")
        return Log(cols,rows)
    except csv.Error as e:raise ValueError("Malformed CSV") from e

def number(s):
    v=s.strip().replace(",",".")
    if not re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?",v):return None
    n=float(v)
    return n if math.isfinite(n) else None

def analyze(log,frame_col,time_col=None,unit="ms",time_unit="s",spike_ms=50.,cancel=None):
    factors={"ms":1.,"us":.001,"s":1000.}
    if unit not in factors or time_unit not in factors:raise ValueError("Choose ms, us or s")
    if not math.isfinite(spike_ms) or not 0<spike_ms<=100000:raise ValueError("Invalid spike threshold")
    if not 1<=frame_col<=len(log.columns):raise ValueError("Invalid frame-time column")
    if time_col is not None and (not 1<=time_col<=len(log.columns) or time_col==frame_col):raise ValueError("Invalid timestamp column")
    valid=[];missing=0;bad_time=0;start=None;previous=None;timed=[];spikes=0
    for row,r in log.rows:
        check(cancel)
        v=number(r[frame_col-1])
        if v is not None:v*=factors[unit]
        t=None
        if time_col is not None:
            t=number(r[time_col-1])
            if t is not None:t=t*factors[time_unit]/1000
            if t is None or not math.isfinite(t):bad_time+=1; t=None
            else:
                if previous is not None and t<previous:raise ValueError(f"Time decreases at row {row}; split/reset logs")
                if start is None:start=t
                previous=t
        if v is None or not 0<v<=100000:
            missing+=1;continue
        valid.append(v)
        if v>=spike_ms:spikes+=1
        if t is not None:
            offset=t-start
            if not math.isfinite(offset):raise ValueError("Timestamp span too large")
            timed.append((offset,v))
    if not valid:raise ValueError("No valid positive frame times")
    vals=sorted(valid);n=len(vals);mean=statistics.fmean(vals)
    slow=statistics.fmean(vals[-math.ceil(n*.01):])
    # Small positive IEEE subnormal inputs can cause infinite division; reject rather than emit bad data.
    fps=1000/mean;low=1000/slow
    if not math.isfinite(fps) or not math.isfinite(low):raise ValueError("Frame times too small for finite throughput")
    edges=(4,8,12,16.667,25,33.333,50,100,250,1000)
    hist=[0]*(len(edges)+1)
    from bisect import bisect_right
    for v in vals:hist[bisect_right(edges,v)]+=1
    bins={};series=timed if time_col is not None else list(enumerate(valid))
    span=series[-1][0] if series else 0
    for x,v in series:
        b=min(119,int(x/span*120)) if span else 0
        lo,hi,c=bins.get(b,(v,v,0));bins[b]=(min(lo,v),max(hi,v),c+1)
    def p(q):return vals[math.ceil(q*n)-1]
    return dict(schema=1,frames=n,invalid_frames=missing,invalid_timestamps=bad_time,mean_ms=mean,p50_ms=p(.50),p95_ms=p(.95),p99_ms=p(.99),peak_ms=vals[-1],
        average_fps=fps,one_percent_low_fps=low,slow_frame_count=math.ceil(n*.01),spike_threshold_ms=spike_ms,spikes=spikes,
        histogram_edges_ms=list(edges),histogram_counts=hist,axis="relative_seconds" if time_col is not None else "valid_frame_index",axis_span=span,
        plotted_samples=len(series),bins=[dict(index=b,min_ms=x[0],max_ms=x[1],samples=x[2]) for b,x in sorted(bins.items())],
        caveat="Sampled selected frames only. Average throughput = 1000/mean ms; 1%-low estimate = 1000/mean of slowest ceil(1% of valid frames).")
def compare(a,b):
    if a["spike_threshold_ms"]!=b["spike_threshold_ms"]:raise ValueError("Use same spike threshold on both runs")
    metrics=("mean_ms","p50_ms","p95_ms","p99_ms","average_fps","one_percent_low_fps")
    return dict(schema=1,a=a,b=b,b_minus_a={k:b[k]-a[k] for k in metrics},note="Descriptive comparison only; workload and recording configuration must be comparable.")
def write_report(path,report):
    with open(path,"x",encoding="utf-8") as f:json.dump(report,f,indent=2,allow_nan=False)
