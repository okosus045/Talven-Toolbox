"""Conservative interval math for local cumulative interface counters."""
from __future__ import annotations

from dataclasses import dataclass,field
from datetime import datetime,timezone
import csv
import io
import json
import math
import os
import stat
from pathlib import Path
import re
import threading
import time
from typing import Callable

UINT64_MAX=2**64-1
MAX_LIVE_SAMPLES=240
MAX_CSV_SAMPLES=1000
MAX_CSV_BYTES=256*1024


@dataclass(frozen=True)
class Counter:
    status:str
    rx:int|None=None
    tx:int|None=None
    identity:str|None=None
    bits:int|None=None


@dataclass(frozen=True)
class Sample:
    seconds:float
    captured_utc:str|None
    counter:Counter


@dataclass(frozen=True)
class Interval:
    seconds:float
    duration:float|None
    status:str
    rx_bytes:int|None=None
    tx_bytes:int|None=None
    rx_bps:float|None=None
    tx_bps:float|None=None
    rx_event:str|None=None
    tx_event:str|None=None
    rx_possible_wrap_bytes:int|None=None
    tx_possible_wrap_bytes:int|None=None


def valid_counter(value)->bool:return type(value)==int and 0<=value<=UINT64_MAX


def valid_bits(bits):return bits in (None,32,64)


def checked(counter:Counter)->Counter:
    if counter.status!='ok':return Counter(counter.status if counter.status in ('missing','unavailable','permission_denied','read_error') else 'read_error')
    if not valid_counter(counter.rx) or not valid_counter(counter.tx) or not valid_bits(counter.bits):return Counter('read_error')
    if counter.bits and (counter.rx>=2**counter.bits or counter.tx>=2**counter.bits):return Counter('read_error')
    return counter


def decrease_event(old:int,new:int,bits:int|None)->tuple[str|None,int|None]:
    if new>=old:return None,None
    if bits in (32,64):
        modulus=2**bits
        # A near-boundary decrease is only a possible wrap, never proof. Avoid floats
        # at UInt64 scale by using integer ratios. Candidate excluded from totals.
        if old*100>=modulus*95 and new*100<=modulus*5:return f'possible_wrap_{bits}',modulus-old+new
    return 'counter_decrease_reset_or_wrap_unknown',None


def compare(prev:Sample,cur:Sample)->Interval:
    a,b=checked(prev.counter),checked(cur.counter);dt=cur.seconds-prev.seconds
    if not math.isfinite(dt) or dt<=0:return Interval(cur.seconds,None,'invalid_time')
    if b.status!='ok':return Interval(cur.seconds,dt,'observation_gap')
    if a.status!='ok':return Interval(cur.seconds,dt,'baseline_reestablished')
    if a.identity!=b.identity:
        return Interval(cur.seconds,dt,'interface_changed' if a.identity is not None and b.identity is not None else 'identity_visibility_changed')
    if a.bits!=b.bits:return Interval(cur.seconds,dt,'counter_width_changed')
    revent,rwrap=decrease_event(a.rx,b.rx,b.bits);tevent,twrap=decrease_event(a.tx,b.tx,b.bits)
    if revent or tevent:
        return Interval(cur.seconds,dt,'counter_discontinuity',rx_event=revent,tx_event=tevent,rx_possible_wrap_bytes=rwrap,tx_possible_wrap_bytes=twrap)
    rx=b.rx-a.rx;tx=b.tx-a.tx
    try:rx_rate=rx/dt;tx_rate=tx/dt
    except OverflowError:return Interval(cur.seconds,dt,'invalid_time')
    if not math.isfinite(rx_rate) or not math.isfinite(tx_rate):return Interval(cur.seconds,dt,'invalid_time')
    return Interval(cur.seconds,dt,'observed' if b.identity is not None else 'observed_identity_unknown',rx,tx,rx_rate,tx_rate)


@dataclass
class Session:
    backend:str
    interface:str
    samples:list[Sample]=field(default_factory=list)
    intervals:list[Interval]=field(default_factory=list)

    def add(self,sample:Sample):
        if len(self.samples)>=MAX_CSV_SAMPLES:raise ValueError('Session sample bound reached')
        if self.samples:self.intervals.append(compare(self.samples[-1],sample))
        self.samples.append(sample)

    def totals(self)->dict:
        valid=[x for x in self.intervals if x.status.startswith('observed')]
        return {'observed_rx_bytes':sum(x.rx_bytes for x in valid),'observed_tx_bytes':sum(x.tx_bytes for x in valid),'observed_seconds':sum(x.duration for x in valid),
            'observed_intervals':len(valid),'excluded_intervals':len(self.intervals)-len(valid),'identity_unknown_intervals':sum(x.status=='observed_identity_unknown' for x in valid)}

    def public(self)->dict:
        # Never output the interface name/index, IPs, remote addresses or counter identity.
        samples=[]
        for s in self.samples:
            c=checked(s.counter);samples.append({'seconds':s.seconds,'captured_utc':s.captured_utc,'status':c.status,'rx_counter':c.rx,'tx_counter':c.tx,'counter_bits':c.bits,'identity_available':c.identity is not None})
        intervals=[{'seconds':i.seconds,'duration':i.duration,'status':i.status,'rx_bytes':i.rx_bytes,'tx_bytes':i.tx_bytes,'rx_bytes_per_second':i.rx_bps,'tx_bytes_per_second':i.tx_bps,'rx_event':i.rx_event,'tx_event':i.tx_event,'rx_possible_wrap_bytes':i.rx_possible_wrap_bytes,'tx_possible_wrap_bytes':i.tx_possible_wrap_bytes} for i in self.intervals]
        return {'schema':1,'backend':self.backend,'interface':'selected-interface','samples':samples,'intervals':intervals,'totals':self.totals(),'note':'Totals cover only observed valid intervals, not metered billing. Interface identity may be incomplete. Possible wraps/reset/gaps excluded.'}

    def to_json(self)->str:return json.dumps(self.public(),indent=2,ensure_ascii=False,allow_nan=False)


def validate_session(interval:float,samples:int)->None:
    if not 1<=interval<=3600:raise ValueError('Interval must be 1–3600 seconds')
    if type(samples)!=int or not 1<=samples<=MAX_LIVE_SAMPLES:raise ValueError(f'Samples must be 1–{MAX_LIVE_SAMPLES}')


def monitor(backend,interface:str,interval:float=5,samples:int=12,stop:threading.Event|None=None,on_sample:Callable[[Sample],None]=lambda s:None,clock:Callable[[],float]=time.monotonic)->Session:
    validate_session(interval,samples);stop=stop or threading.Event();session=Session(backend.label,interface);started=clock()
    for i in range(samples):
        if stop.is_set():break
        try:counter=checked(backend.read(interface))
        except (OSError,ValueError,RuntimeError):counter=Counter('read_error')
        if stop.is_set():break
        sample=Sample(max(0.,clock()-started),datetime.now(timezone.utc).isoformat(),counter)
        session.add(sample);on_sample(sample)
        if i+1<samples and stop.wait(interval):break
    return session


def import_csv(path:Path|str,bits:int|None=None)->Session:
    if not valid_bits(bits):raise ValueError('Counter width must be 32 or 64')
    path=Path(path);info=path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info,'st_file_attributes',0)&0x400 or not stat.S_ISREG(info.st_mode):raise ValueError('CSV must be a regular non-linked file')
    fd=os.open(path,os.O_RDONLY|getattr(os,'O_BINARY',0)|getattr(os,'O_NOFOLLOW',0))
    with os.fdopen(fd,'rb',buffering=0) as handle:
        actual=os.fstat(handle.fileno())
        if not stat.S_ISREG(actual.st_mode) or (info.st_ino,info.st_dev)!=(actual.st_ino,actual.st_dev):raise ValueError('CSV file identity changed')
        if actual.st_size>MAX_CSV_BYTES:raise ValueError('CSV too large')
        chunks=[];remaining=MAX_CSV_BYTES+1
        while remaining:
            chunk=handle.read(min(8192,remaining))
            if not chunk:break
            chunks.append(chunk);remaining-=len(chunk)
        raw=b''.join(chunks);after=os.fstat(handle.fileno())
        if actual.st_size!=after.st_size or actual.st_mtime_ns!=after.st_mtime_ns:raise ValueError('CSV changed during read')
    if len(raw)>MAX_CSV_BYTES:raise ValueError('CSV too large')
    try:text=raw.decode('utf-8-sig');reader=csv.DictReader(io.StringIO(text),strict=True)
    except UnicodeError as exc:raise ValueError('CSV must be UTF-8') from exc
    if reader.fieldnames not in (['seconds','rx_bytes','tx_bytes'],['seconds','rx_bytes','tx_bytes','identity']):raise ValueError('CSV requires seconds,rx_bytes,tx_bytes[,identity] columns in this order')
    session=Session('manual-csv','manual');previous=None
    try:
        for row in reader:
            if None in row or not all(isinstance(v,str) for v in row.values()):raise ValueError('Malformed CSV row')
            if len(session.samples)>=MAX_CSV_SAMPLES:raise ValueError('CSV sample limit exceeded')
            elapsed=float(row['seconds']);rx_s=row['rx_bytes'];tx_s=row['tx_bytes']
            if not math.isfinite(elapsed) or elapsed<0 or elapsed>10**12 or previous is not None and elapsed<=previous:raise ValueError('CSV seconds must be finite, nonnegative and strictly increasing')
            if not re.fullmatch(r'\d{1,20}',rx_s) or not re.fullmatch(r'\d{1,20}',tx_s):raise ValueError('CSV counters must be nonnegative integers')
            identity=row.get('identity') or None
            if identity is not None and (len(identity)>128 or any(ord(c)<32 for c in identity)):raise ValueError('Invalid identity field')
            counter=checked(Counter('ok',int(rx_s),int(tx_s),identity,bits))
            if counter.status!='ok':raise ValueError('CSV counters exceed supported width')
            session.add(Sample(elapsed,None,counter));previous=elapsed
    except csv.Error as exc:raise ValueError('Malformed CSV') from exc
    if not session.samples:raise ValueError('CSV contains no samples')
    return session
