"""Bounded local literal search. No persistent index or network."""
from __future__ import annotations
from dataclasses import dataclass,asdict,field
from pathlib import Path
import codecs,json,os,stat,threading,unicodedata

EXTENSIONS=frozenset(".txt .md .markdown .rst .csv .tsv .json .jsonl .yaml .yml .toml .xml .html .htm .css .js .jsx .ts .tsx .py .rs .c .h .cpp .hpp .cc .cs .java .kt .kts .go .rb .php .lua .sh .ps1 .bat .cmd .sql .ini .conf .cfg .properties .gradle .tvn .log .vue .svelte .tex .adoc .diff .patch".split())
NAMES=frozenset(("readme","license","licence","makefile","dockerfile","cmakelists.txt","changelog","authors","notice"))
SECRET_WORDS=frozenset(("secret","secrets","password","passwords","passwd","credential","credentials","token","tokens","key","keys","private","auth","apikey","api_key","api-key","id_rsa","id_ed25519","wallet","session","sessions","keystore","cookie","cookies"))
PRIVATE_NAMES=frozenset(("node_modules","vendor","__pycache__","target","dist","build","venv","env","private","secrets","credentials"))
SECRET_EXT=frozenset((".pem",".key",".pfx",".p12",".kdbx",".env",".jks",".crt"))
@dataclass(frozen=True)
class Limits:
    file_bytes:int=1024*1024
    total_bytes:int=32*1024*1024
    rows:int=500
    entries:int=20000
    depth:int=32
    def validate(self):
        for name,lo,hi in [('file_bytes',1,4*1024*1024),('total_bytes',1,128*1024*1024),('rows',1,5000),('entries',1,100000),('depth',1,64)]:
            v=getattr(self,name)
            if type(v) is not int or not lo<=v<=hi:raise ValueError(f"{name} must be {lo}..{hi}")
@dataclass(frozen=True)
class Match:
    path:str
    line:int
    snippet:str|None=None
@dataclass
class Report:
    results:list[Match]=field(default_factory=list)
    scanned:int=0
    bytes_read:int=0
    entries_seen:int=0
    skip:dict[str,int]=field(default_factory=dict)
    stop:str="complete"
    def count(self,key):self.skip[key]=self.skip.get(key,0)+1
    def metadata(self):
        return {'format':1,'scanned':self.scanned,'bytes_read':self.bytes_read,'entries_seen':self.entries_seen,'skip':self.skip.copy(),'stop':self.stop,'matches':[{'path':m.path,'line':m.line} for m in self.results]}

def linked(st):
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st,'st_file_attributes',0)&0x400)
def identity(st):return (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns,st.st_nlink)
def ordinary_root(root):
    if os.name=="nt" and os.fspath(root).startswith(("\\\\","//")):raise ValueError("Remote paths unsupported")
    p=Path(os.path.abspath(os.fspath(root)))
    for i in [*reversed(p.parents),p]:
        s=i.lstat()
        if linked(s) or not stat.S_ISDIR(s.st_mode):raise ValueError("Selected folder and its ancestors must be ordinary directories")
    return p
def secret_name(name):
    import re
    n=name.casefold()
    # Recognized provider-token prefixes in names are sensitive even without a label.
    if re.search(r'(?:^|[^a-z0-9])(?:gh[pousr]_[a-z0-9_]{12,}|github_pat_[a-z0-9_]{12,}|sk-[a-z0-9_-]{16,}|(?:akia|asia)[a-z0-9]{16})(?:[^a-z0-9_]|$)',n):return True
    return n.startswith('.') or n in PRIVATE_NAMES or Path(n).suffix in SECRET_EXT or bool(set(re.split(r"[^a-z0-9]+",n))&SECRET_WORDS) or any(t in n for t in ('apikey','api_key','api-key','access_token','accesstoken','id_rsa','id_ed25519'))
def supported(name):
    return name.casefold() in NAMES or Path(name.casefold()).suffix in EXTENSIONS
def clean_display(s):
    # Avoid invisible control/bidi escapes in CLI/GUI and newlines in path table.
    return ''.join(f'\\u{ord(c):04x}' if unicodedata.category(c) in ('Cc','Cf','Cs') else c for c in s)
def preview(line,needle,ignore_case):
    hay=line.casefold() if ignore_case else line
    at=hay.find(needle)
    if ignore_case:
        pos=0
        for i,char in enumerate(line):
            pos+=len(char.casefold())
            if pos>at:at=i;break
    start=max(0,at-70)
    end=min(len(line),at+130)
    return ('…' if start else '')+clean_display(line[start:end])+('…' if end<len(line) else '')
def decode(raw):
    try:
        if raw.startswith((codecs.BOM_UTF32_LE,codecs.BOM_UTF32_BE)):return None
        if raw.startswith((codecs.BOM_UTF16_LE,codecs.BOM_UTF16_BE)):s=raw.decode('utf-16')
        else:s=raw.decode('utf-8-sig')
        return s if '\x00' not in s else None
    except UnicodeError:return None

def search(root,query,ignore_case=False,snippets=False,limits=Limits(),cancel=None):
    if not isinstance(query,str) or not query or len(query)>256 or any(c in query for c in '\r\n\x00'):raise ValueError("Query must be 1..256 characters and a single line")
    limits.validate()
    root=ordinary_root(root)
    cancel=cancel or threading.Event()
    needle=query.casefold() if ignore_case else query
    result=Report()
    def stopped():
        if cancel.is_set():result.stop='cancelled';return True
        if len(result.results)>=limits.rows:result.stop='row_limit';return True
        if result.entries_seen>=limits.entries:result.stop='entry_limit';return True
        if result.bytes_read>=limits.total_bytes:result.stop='byte_limit';return True
        return False
    def inspect_file(p,st):
        if linked(st) or not stat.S_ISREG(st.st_mode) or st.st_nlink!=1:result.count('link_or_special');return
        if st.st_size>limits.file_bytes:result.count('large_file');return
        if st.st_size>limits.total_bytes-result.bytes_read:result.count('remaining_budget');return
        try:
            fd=os.open(p,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_BINARY',0)|getattr(os,'O_NONBLOCK',0))
            with os.fdopen(fd,'rb',buffering=0) as f:
                opened=os.fstat(f.fileno())
                if not stat.S_ISREG(opened.st_mode) or identity(opened)!=identity(st):result.count('changed');return
                sections=[]
                remaining=st.st_size
                while remaining:
                    if cancel.is_set():result.stop='cancelled';return
                    raw=f.read(min(remaining,65536))
                    if not raw:break
                    remaining-=len(raw);result.bytes_read+=len(raw);sections.append(raw)
                after=os.fstat(f.fileno());path_after=p.lstat()
                if remaining or linked(path_after) or identity(opened)!=identity(after) or identity(after)!=identity(path_after):result.count('changed');return
        except OSError:result.count('unreadable');return
        decoded=decode(b''.join(sections))
        if decoded is None:result.count('unsupported_encoding_or_binary');return
        result.scanned+=1
        path=clean_display(p.relative_to(root).as_posix())
        for line_num,line in enumerate(decoded.splitlines(),1):
            if cancel.is_set():result.stop='cancelled';return
            if needle in (line.casefold() if ignore_case else line):
                result.results.append(Match(path,line_num,preview(line,needle,ignore_case) if snippets else None))
                if len(result.results)>=limits.rows:result.stop='row_limit';return
    def walk(folder,depth):
        try:
            st=folder.lstat()
            if linked(st) or not stat.S_ISDIR(st.st_mode):result.count('link_or_special');return
            with os.scandir(folder) as entries:
                for entry in entries:
                    if stopped():return
                    result.entries_seen+=1
                    if secret_name(entry.name):result.count('excluded_name');continue
                    try:s=entry.stat(follow_symlinks=False)
                    except OSError:result.count('unreadable');continue
                    if linked(s):result.count('link_or_special');continue
                    if stat.S_ISDIR(s.st_mode):
                        if depth>=limits.depth:result.count('depth_limit')
                        else:walk(Path(entry.path),depth+1)
                    elif stat.S_ISREG(s.st_mode) and supported(entry.name):inspect_file(Path(entry.path),s)
                    else:result.count('unsupported_type')
                    if result.stop!='complete':return
        except OSError:result.count('unreadable_directory')
    if not stopped():walk(root,0)
    if cancel.is_set():result.stop='cancelled'
    return result

def export_new(report,path):
    if os.name=='nt' and os.fspath(path).startswith(('\\\\','//')):raise ValueError('Remote paths unsupported')
    with open(path,'x',encoding='utf-8') as f:json.dump(report.metadata(),f,ensure_ascii=False,indent=2);f.write('\n')
