"""Route table normalization and privacy-aware export. No networking."""
from __future__ import annotations
from dataclasses import dataclass,asdict
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
import ipaddress,json,os,stat,unicodedata

MAX_ROUTES=5000
MAX_INPUT=4*1024*1024
MAX_METRIC=2**32-1
class Cancelled(Exception):pass
@dataclass(frozen=True)
class Route:
    destination:str
    gateway:str|None
    interface:str|None
    metric:int|None
    table:str|None
    kind:str|None
    weight:int|None=None
    interface_metric:int|None=None
    @property
    def network(self):return ipaddress.ip_network(self.destination)
    @property
    def is_default(self):return self.network.prefixlen==0
@dataclass(frozen=True)
class Snapshot:
    captured:str
    backend:str
    coverage:tuple[str,...]
    status:str
    routes:tuple[Route,...]
    notes:tuple[str,...]=()
@dataclass(frozen=True)
class Comparison:
    before:Snapshot
    after:Snapshot
    added:tuple[Route,...]
    removed:tuple[Route,...]
    common:int
    comparable:bool

def text_field(s,limit=120):
    if s is None:return None
    if not isinstance(s,(str,int)) or isinstance(s,bool):raise ValueError('invalid route text field')
    s=str(s)
    if not s or len(s)>limit or any(unicodedata.category(c) in ('Cc','Cf','Cs') for c in s):raise ValueError('invalid route text field')
    return s
def bounded_int(value):
    if value is None:return None
    if isinstance(value,bool) or not isinstance(value,(int,str)):raise ValueError('invalid numeric route field')
    if isinstance(value,str) and (len(value)>10 or not value.isascii() or not value.isdigit()):raise ValueError('invalid numeric route field')
    n=int(value)
    if n<0 or n>MAX_METRIC:raise ValueError('numeric route field out of range')
    return n
def normalize(destination,gateway=None,interface=None,metric=None,table=None,kind=None,weight=None,interface_metric=None,*,family=None):
    if destination=='default':
        if family not in (4,6):raise ValueError('default route family required')
        destination='0.0.0.0/0' if family==4 else '::/0'
    if not isinstance(destination,str) or len(destination)>80:raise ValueError('invalid route destination')
    net=ipaddress.ip_network(destination,strict=False)
    if family and net.version!=family:raise ValueError('route family mismatch')
    if gateway not in (None,''):
        if not isinstance(gateway,str) or len(gateway)>120:raise ValueError('invalid gateway')
        # Preserve numeric scope as part of a link-local address if present.
        addr=ipaddress.ip_address(gateway)
        if addr.version!=net.version:raise ValueError('gateway family mismatch')
        if not addr.is_unspecified:gateway=str(addr);text_field(gateway)
        else:gateway=None
    else:gateway=None
    return Route(str(net),gateway,text_field(interface),bounded_int(metric),text_field(table),text_field(kind),bounded_int(weight),bounded_int(interface_metric))

def snapshot(backend,routes,coverage,status='complete',notes=()):
    if len(routes)>MAX_ROUTES:raise ValueError('too many route rows')
    return Snapshot(datetime.now(timezone.utc).isoformat(timespec='seconds'),backend,tuple(coverage),status,tuple(routes),tuple(notes))
def consistent(s):
    allowed={"IPv4","IPv6"}
    families=set(s.coverage)
    if len(families)!=len(s.coverage) or not families<=allowed:return False
    if any(f"IPv{r.network.version}" not in families for r in s.routes):return False
    if s.backend not in ("linux-ip","linux-proc-ipv4","windows-netroute","unsupported"):return False
    if s.backend=="unsupported" and (families or s.routes or s.status not in ("unavailable","cancelled")):return False
    if s.backend=="linux-proc-ipv4" and ("IPv6" in families or s.status=="complete"):return False
    if s.status in ("unavailable","permission_denied") and (families or s.routes):return False
    if s.status=="complete" and (s.backend not in ("linux-ip","windows-netroute") or families!=allowed or s.notes):return False
    return True

def compare(before,after):
    a=Counter(before.routes);b=Counter(after.routes)
    # Exact normalized multiset. No best-path decision.
    return Comparison(before,after,tuple((b-a).elements()),tuple((a-b).elements()),sum((a&b).values()),bool(consistent(before) and consistent(after) and before.status==after.status=='complete' and before.backend==after.backend and set(before.coverage)==set(after.coverage)))
def public_snapshot(s,*,identifiers=False,aliases=None):
    aliases=aliases if aliases is not None else {}
    def alias(value,typ):
        if value is None:return None
        key=(typ,value)
        if key not in aliases:
            counter=('count',typ);aliases[counter]=aliases.get(counter,0)+1;aliases[key]=f'{typ}-{aliases[counter]}'
        return aliases[key]
    def row(r):
        if identifiers:return asdict(r)
        net=r.network
        return {'destination':f'{alias(r.destination,"prefix")}/{net.prefixlen}','family':net.version,'default':r.is_default,'gateway':alias(r.gateway,'gateway'),'interface':alias(r.interface,'interface'),'metric':r.metric,'table':alias(r.table,'table'),'kind':alias(r.kind,'kind'),'weight':r.weight,'interface_metric':r.interface_metric}
    return {'format':1,'identifiers':identifiers,'captured':s.captured,'backend':s.backend,'coverage':list(s.coverage),'status':s.status,'notes':list(s.notes),'routes':[row(r) for r in s.routes]}
def public_comparison(c,identifiers=False):
    a={}
    before=public_snapshot(c.before,identifiers=identifiers,aliases=a)
    after=public_snapshot(c.after,identifiers=identifiers,aliases=a)
    def rows(r):return public_snapshot(Snapshot('',c.before.backend,(),'',r),identifiers=identifiers,aliases=a)['routes']
    return {'format':1,'type':'comparison','identifiers':identifiers,'comparable':c.comparable,'common':c.common,'before':before,'after':after,'added':rows(c.added),'removed':rows(c.removed)}
def export_new(document,path):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_BINARY',0),0o600)
    with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(document,f,ensure_ascii=False,indent=2);f.write('\n')
def load_snapshot(path):
    p=Path(path);s=p.lstat()
    if not stat.S_ISREG(s.st_mode) or s.st_nlink!=1 or getattr(s,'st_file_attributes',0)&0x400 or s.st_size>MAX_INPUT:raise ValueError('snapshot must be a small ordinary file')
    with p.open('rb') as f:raw=f.read(MAX_INPUT+1)
    if len(raw)>MAX_INPUT:raise ValueError('snapshot too large')
    try:d=json.loads(raw)
    except (ValueError,RecursionError) as e:raise ValueError('invalid snapshot JSON') from e
    if not isinstance(d,dict) or d.get('format')!=1 or d.get('identifiers') is not True:raise ValueError('comparison requires an explicitly saved identifier-bearing snapshot, not an anonymized report')
    rows=d.get('routes')
    if not isinstance(rows,list) or len(rows)>MAX_ROUTES:raise ValueError('invalid route rows')
    try:
        routes=tuple(normalize(**r) for r in rows)
        captured=text_field(d['captured']);datetime.fromisoformat(captured)
        backend=text_field(d['backend'])
        coverage=d['coverage'];notes=d.get('notes',[]);status=d['status']
        if not isinstance(coverage,list) or not 0<=len(coverage)<=2 or any(x not in ('IPv4','IPv6') for x in coverage):raise ValueError('invalid coverage')
        if status not in ('complete','partial','unavailable','permission_denied','cancelled'):raise ValueError('invalid status')
        if backend not in ('linux-ip','linux-proc-ipv4','windows-netroute','unsupported'):raise ValueError('invalid backend')
        # Saved raw snapshots can carry only known evidence codes, never arbitrary notes.
        if not isinstance(notes,list) or len(notes)>16 or any(n not in ('malformed_rows','route_limit','ipv4_unavailable','ipv6_unavailable','ipv6_not_covered','backend_unavailable','permission_denied','cancelled','command_timeout','command_failed','output_limit','parse_error') for n in notes):raise ValueError('invalid notes')
        s=Snapshot(captured,backend,tuple(coverage),status,routes,tuple(notes))
        if not consistent(s):raise ValueError("Inconsistent route snapshot evidence")
        return s
    except (TypeError,KeyError,ValueError,RecursionError) as e:raise ValueError('invalid snapshot fields') from e
