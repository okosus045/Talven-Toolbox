"""Bounded offline Netscape bookmark parsing; never render or open URLs."""
from __future__ import annotations
from dataclasses import dataclass,field
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
import ipaddress,json,os,re,stat,threading,unicodedata
from urllib.parse import urlsplit

MAX_FILE=4*1024*1024
MAX_ROWS=5000
MAX_FOLDERS=5000
MAX_DEPTH=64
MAX_URL=4096
MAX_TITLE=300
class StopParsing(Exception):pass
@dataclass(frozen=True)
class Bookmark:
    title:str
    url:str
    folders:tuple[str,...]
    hints:tuple[str,...]
    duplicate_key:str|None
@dataclass
class Audit:
    bookmarks:list[Bookmark]=field(default_factory=list)
    folder_count:int=0
    deepest_folder:int=0
    status:str='complete'
    skipped:dict[str,int]=field(default_factory=dict)
    recognized:bool=False
    def count(self,key):self.skipped[key]=self.skipped.get(key,0)+1
    @property
    def duplicate_counts(self):return Counter(b.duplicate_key for b in self.bookmarks if b.duplicate_key is not None)
    def report(self):
        titles=Counter(b.title for b in self.bookmarks if b.title.strip())
        duplicate_sizes=sorted((n for n in self.duplicate_counts.values() if n>1),reverse=True)
        return {'format':1,'status':self.status,'recognized_netscape':self.recognized,'bookmark_count':len(self.bookmarks),'folder_count':self.folder_count,'deepest_folder':self.deepest_folder,'nonempty_titles':sum(titles.values()),'unique_nonempty_titles':len(titles),'missing_titles':len(self.bookmarks)-sum(titles.values()),'duplicate_title_groups':sum(n>1 for n in titles.values()),'duplicate_url_groups':len(duplicate_sizes),'duplicate_url_members':sum(duplicate_sizes),'duplicate_url_extra_rows':sum(n-1 for n in duplicate_sizes),'duplicate_group_sizes':duplicate_sizes,'structure_hints':dict(Counter(h for b in self.bookmarks for h in b.hints)),'skipped':dict(self.skipped)}
def terminal_text(s):
    return ''.join(f'\\u{ord(c):04x}' if unicodedata.category(c) in ('Cc','Cf','Cs') else c for c in s)
def analyze_url(url):
    # Browsers may reinterpret malformed syntax; do not make a reputation verdict.
    hints=[]
    if not url:return ('missing_url',),None
    if any(unicodedata.category(c) in ('Cc','Cf','Cs') or c.isspace() for c in url):
        return ('whitespace_or_control',),None
    try:
        split=urlsplit(url)
        scheme=split.scheme.lower()
        if scheme not in ('http','https'):return ('non_http_scheme' if scheme else 'relative_or_missing_scheme',),None
        if scheme=='http':hints.append('http_plaintext_scheme')
        hostname=split.hostname
        port=split.port
        if not hostname or not split.netloc:raise ValueError()
        if '@' in split.netloc:hints.append('userinfo_present')
        if any(label.lower().startswith('xn--') for label in hostname.split('.')):hints.append('punycode_hostname')
        if not hostname.isascii():hints.append('non_ascii_hostname')
        if '\\' in url or '%' in hostname or split.netloc.endswith(':'):
            hints.append('unusual_authority');return tuple(hints),None
        if ':' in hostname:
            ipaddress.IPv6Address(hostname)
        elif hostname.isascii():
            # Do not silently normalize ambiguous, non-DNS-shaped host syntax.
            if not re.fullmatch(r'[A-Za-z0-9._-]+',hostname):
                hints.append('unusual_authority');return tuple(hints),None
        # Cautious normalization: exact raw for userinfo, Unicode, numeric ambiguity,
        # explicit empty query/fragment delimiters, and unusual non-standard syntax.
        # Preserve path percent encoding, query order, fragment and trailing dots.
        if '@' in split.netloc or not hostname.isascii() or not url.lower().startswith(scheme+'://'):
            return tuple(hints),'exact:'+url
        if split.netloc.startswith('['):
            if not re.fullmatch(r'\[[^\]]+\](?::[0-9]+)?',split.netloc):
                hints.append('unusual_authority');return tuple(hints),None
            host='['+hostname.lower()+']'
        else:host=hostname.lower()
        if port is not None and not ((scheme=='http' and port==80) or (scheme=='https' and port==443)):host+=':'+str(port)
        # Keep absent vs explicitly empty delimiters distinct (urlunsplit loses them).
        key=scheme+'://'+host+(split.path or '/')
        before_fragment=url.partition('#')[0]
        if '?' in before_fragment:key+='?'+split.query
        if '#' in url:key+='#'+split.fragment
        return tuple(hints),key
    except (ValueError,UnicodeError):
        return tuple(dict.fromkeys([*hints,'malformed_url'])),None

class NetscapeParser(HTMLParser):
    def __init__(self,result,cancel):
        super().__init__(convert_charrefs=True);self.r=result;self.cancel=cancel;self.stack=[];self.pending=None;self.capture=None;self.parts=[];self.nchars=0;self.url=None;self.bad_url=False;self.ignored=[]
    def check(self):
        if self.cancel.is_set():self.r.status='cancelled';raise StopParsing()
    def handle_decl(self,decl):
        self.check()
        if decl.strip().upper()=='DOCTYPE NETSCAPE-BOOKMARK-FILE-1':self.r.recognized=True
    def reset_capture(self):self.capture=None;self.parts=[];self.nchars=0;self.url=None;self.bad_url=False
    def start_capture(self,tag,attrs):
        if self.capture:self.r.count('unfinished_element');self.reset_capture()
        self.capture=tag
        if tag=='a':
            hrefs=[v for k,v in attrs if k=='href']
            if len(hrefs)!=1 or hrefs[0] is None or len(hrefs[0])>MAX_URL:self.bad_url=True
            else:self.url=hrefs[0]
    def handle_starttag(self,tag,attrs):
        self.check()
        if self.ignored:
            if tag in ('script','style','iframe','object','template'):
                if len(self.ignored)>=MAX_DEPTH:self.r.status='depth_limit';raise StopParsing()
                self.ignored.append(tag)
            return
        if tag in ('script','style','iframe','object','template'):self.ignored.append(tag);return
        if tag in ('a','h3'):
            if not self.r.recognized:return
            if tag=='a':self.pending=None
            self.start_capture(tag,attrs)
        elif tag=='dt':self.pending=None
        elif tag=='dl':
            if len(self.stack)>=MAX_DEPTH:self.r.status='depth_limit';raise StopParsing()
            self.stack.append(self.pending);self.pending=None
            self.r.deepest_folder=max(self.r.deepest_folder,sum(x is not None for x in self.stack))
    def handle_endtag(self,tag):
        self.check()
        if self.ignored:
            if tag==self.ignored[-1]:self.ignored.pop()
            return
        if tag==self.capture:
            title=''.join(self.parts).strip()
            if tag=='h3':
                if self.r.folder_count>=MAX_FOLDERS:self.r.status='folder_limit';raise StopParsing()
                self.r.folder_count+=1;self.pending=title
            elif tag=='a':
                if self.bad_url:self.r.count('missing_or_oversized_href')
                else:
                    if len(self.r.bookmarks)>=MAX_ROWS:self.r.status='row_limit';raise StopParsing()
                    hints,key=analyze_url(self.url)
                    self.r.bookmarks.append(Bookmark(title,self.url,tuple(x for x in self.stack if x is not None),hints,key))
            self.reset_capture()
        elif tag=='dl':
            if self.stack:self.stack.pop()
            else:self.r.count('unmatched_folder_end')
            self.pending=None
    def handle_data(self,data):
        self.check()
        if self.capture and not self.ignored:
            remaining=MAX_TITLE-self.nchars
            if remaining>0:
                piece=data[:remaining];self.parts.append(piece);self.nchars+=len(piece)
            if len(data)>remaining:self.r.count('truncated_title_chunks')
    def handle_comment(self,data):self.check()
    def handle_startendtag(self,tag,attrs):self.check() # bookmark anchors must have an explicit body
def audit_bytes(raw,cancel=None):
    if len(raw)>MAX_FILE:raise ValueError('bookmark export exceeds 4 MiB')
    try:text=raw.decode('utf-8-sig')
    except UnicodeError as e:raise ValueError('bookmark export must be UTF-8') from e
    result=Audit();cancel=cancel or threading.Event();parser=NetscapeParser(result,cancel)
    try:
        for i in range(0,len(text),32768):parser.check();parser.feed(text[i:i+32768])
        parser.check();parser.close()
        if parser.capture:result.count('unfinished_element')
        if parser.stack:result.count('unclosed_folder_blocks')
        if result.skipped:result.status='partial'
    except StopParsing:pass
    except (AssertionError,RecursionError) as e:raise ValueError('malformed exported HTML') from e
    if not result.recognized and result.status!='cancelled':raise ValueError('missing Netscape bookmark export declaration')
    return result
def audit_file(path,cancel=None):
    if os.name=="nt" and os.fspath(path).startswith(("\\\\","//")):raise ValueError("Remote paths unsupported")
    p=Path(path);s=p.lstat()
    if not stat.S_ISREG(s.st_mode) or s.st_nlink!=1 or getattr(s,'st_file_attributes',0)&0x400 or s.st_size>MAX_FILE:raise ValueError('select a small ordinary exported HTML file')
    cancel=cancel or threading.Event();data=[]
    fd=os.open(p,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_BINARY',0)|getattr(os,'O_NONBLOCK',0))
    with os.fdopen(fd,'rb',buffering=0) as f:
        opened=os.fstat(f.fileno())
        def stamp(x):return (x.st_dev,x.st_ino,x.st_size,x.st_mtime_ns,x.st_ctime_ns,x.st_nlink)
        if not stat.S_ISREG(opened.st_mode) or stamp(opened)!=stamp(s):raise ValueError('file changed before reading')
        count=0
        while count<=MAX_FILE:
            if cancel.is_set():return Audit(status='cancelled')
            raw=f.read(min(65536,MAX_FILE+1-count))
            if not raw:break
            data.append(raw);count+=len(raw)
        after=os.fstat(f.fileno())
        if stamp(opened)!=stamp(after) or count!=after.st_size:raise ValueError('file changed while reading')
    return audit_bytes(b''.join(data),cancel)
def export_new(audit,path):
    if os.name=="nt" and os.fspath(path).startswith(("\\\\","//")):raise ValueError("Remote paths unsupported")
    with open(path,'x',encoding='utf-8') as f:json.dump(audit.report(),f,ensure_ascii=False,indent=2);f.write('\n')
