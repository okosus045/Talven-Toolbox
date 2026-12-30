"""Explicit local UTF-8 literal replacement; originals never opened writable."""
import os,stat,hashlib,unicodedata,difflib
from dataclasses import dataclass
from pathlib import Path
MAX_FILE=4*1024*1024
MAX_TOTAL=32*1024*1024
MAX_FILES=128
class Cancelled(Exception):pass
class ExportError(OSError):pass
def check(cancel):
    if cancel and cancel.is_set():raise Cancelled("Cancelled")
def ident(s):return (s.st_dev,s.st_ino)
def signature(s):return (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
def reparse(s):return bool(getattr(s,"st_file_attributes",0)&getattr(stat,"FILE_ATTRIBUTE_REPARSE_POINT",0x400))
def valid_name(name):
    if not name or name in (".","..") or name[-1] in ("."," ") or any(ord(x)<32 or x in '<>:"/\\|?*' for x in name):
        raise ValueError("Unsafe output basename")
    if name.split(".")[0].rstrip(" ").upper() in {"CON","PRN","AUX","NUL",*(f"COM{i}" for i in "123456789¹²³"),*(f"LPT{i}" for i in "123456789¹²³")}:
        raise ValueError("Reserved output basename")
def folder_check(p):
    if str(p).startswith(("\\\\","//")):raise ValueError("UNC paths are not supported")
    for parent in (p,*p.parents):
        s=parent.lstat()
        if not stat.S_ISDIR(s.st_mode) or reparse(s):raise ValueError("Export path must be real directories, without links/reparse points")
    return p.stat()
def read_regular(path):
    folder_check(path.parent)
    before=path.lstat()
    if not stat.S_ISREG(before.st_mode) or reparse(before):raise ValueError("Select regular non-link text files")
    if before.st_size>MAX_FILE:raise ValueError("Input file exceeds 4 MiB")
    flags=os.O_RDONLY|getattr(os,"O_BINARY",0)|getattr(os,"O_NOFOLLOW",0)|getattr(os,"O_NONBLOCK",0)
    fd=os.open(path,flags)
    with os.fdopen(fd,"rb") as f:
        opened=os.fstat(f.fileno())
        if not stat.S_ISREG(opened.st_mode) or reparse(opened) or signature(opened)!=signature(before):raise ValueError("File changed before read")
        raw=f.read(MAX_FILE+1);after=os.fstat(f.fileno());final=path.lstat()
    if len(raw)>MAX_FILE:raise ValueError("Input too large")
    if not stat.S_ISREG(final.st_mode) or reparse(final) or signature(opened)!=signature(after) or signature(after)!=signature(final) or len(raw)!=after.st_size:
        raise ValueError("File changed during read")
    return raw,ident(opened)
def decode(raw):
    bom=raw.startswith(b"\xef\xbb\xbf")
    try:text=raw[3:].decode("utf-8") if bom else raw.decode("utf-8")
    except UnicodeError:raise ValueError("Only unambiguous UTF-8/UTF-8 BOM accepted") from None
    if any(ord(c)<32 and c not in "\r\n\t" for c in text):raise ValueError("Binary/control characters not accepted")
    return text,bom
@dataclass(frozen=True)
class Edit:
    path:Path
    filename:str
    identity:tuple
    digest:str
    old:bytes
    new:bytes
    count:int
    bom:bool
def preview(paths,find,replace,cancel=None):
    if not find:raise ValueError("Find text cannot be empty")
    if len(find)>65536 or len(replace)>65536:raise ValueError("Find/replace limit 65,536 characters")
    for s in (find,replace):
        if any(ord(c)<32 and c not in "\r\n\t" for c in s):raise ValueError("Control characters not accepted")
        s.encode("utf-8")
    paths=list(paths)
    if not 1<=len(paths)<=MAX_FILES:raise ValueError("Select 1–128 files")
    names=set();ids=set();edits=[];read_bytes=written_bytes=0
    for path in paths:
        check(cancel)
        p=Path(os.path.abspath(os.fspath(path)));name=p.name;valid_name(name)
        key=unicodedata.normalize("NFC",name).casefold()
        if key in names:raise ValueError("Output basename collision (case/Unicode insensitive)")
        names.add(key)
        raw,identity=read_regular(p)
        if identity in ids:raise ValueError("Duplicate input file identity")
        ids.add(identity);read_bytes+=len(raw)
        if read_bytes>MAX_TOTAL:raise ValueError("Input batch exceeds 32 MiB")
        text,bom=decode(raw);count=text.count(find)
        estimated=len(raw)+count*(len(replace.encode("utf-8"))-len(find.encode("utf-8")))
        if estimated>MAX_FILE or written_bytes+estimated>MAX_TOTAL:raise ValueError("Output size limit exceeded")
        new=(b"\xef\xbb\xbf" if bom else b"")+text.replace(find,replace).encode("utf-8")
        written_bytes+=len(new)
        edits.append(Edit(p,name,identity,hashlib.sha256(raw).hexdigest(),raw,new,count,bom))
    return edits
def counts(edits):
    return dict(schema=1,files=len(edits),total_matches=sum(e.count for e in edits),
        items=[dict(file=i,matches=e.count,changed=e.old!=e.new,input_bytes=len(e.old),output_bytes=len(e.new),utf8_bom=e.bom) for i,e in enumerate(edits,1)])
def local_diff(edit):
    if max(len(edit.old),len(edit.new))>65536:return "Diff omitted: file exceeds 64 KiB preview limit. Counts remain valid."
    a,_=decode(edit.old);b,_=decode(edit.new)
    aa=a.splitlines(keepends=True);bb=b.splitlines(keepends=True)
    if max(len(aa),len(bb))>1000:return "Diff omitted: file exceeds 1,000-line preview limit."
    def shown(line):
        return line.replace("\r","␍").replace("\n","␊")+"\n"
    diff="".join(difflib.unified_diff(list(map(shown,aa)),list(map(shown,bb)),fromfile="original",tofile="preview",n=2))
    return diff[:20000]+("\n[Diff truncated]" if len(diff)>20000 else "") if diff else "No changes."
def export(edits,directory,cancel=None):
    if not edits:raise ValueError("Preview required")
    # Validate all originals against the approved preview before any export.
    for e in edits:
        check(cancel)
        raw,identity=read_regular(e.path)
        if identity!=e.identity or hashlib.sha256(raw).hexdigest()!=e.digest:raise ValueError("Input changed since preview; review again")
    p=Path(os.path.abspath(directory));before=folder_check(p)
    if any(p.iterdir()):raise ValueError("Export directory must be empty")
    dfd=None;created=0
    try:
        # POSIX pins directory identity; no symlink-follow and exclusive basenames.
        if os.name!="nt" and os.open in os.supports_dir_fd:
            dfd=os.open(p,os.O_RDONLY|getattr(os,"O_DIRECTORY",0)|getattr(os,"O_NOFOLLOW",0))
            if ident(os.fstat(dfd))!=ident(before):raise ValueError("Export directory identity changed")
            if os.listdir(dfd):raise ValueError("Export directory must be empty")
        for e in edits:
            check(cancel);valid_name(e.filename)
            if ident(folder_check(p))!=ident(before):raise ValueError("Export directory identity changed")
            flags=os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_NOFOLLOW",0)|getattr(os,"O_BINARY",0)
            fd=os.open(e.filename,flags,0o600,dir_fd=dfd) if dfd is not None else os.open(p/e.filename,flags,0o600)
            # Never remove any path even on failure; avoid racing unlink and foreign-file loss.
            created+=1
            with os.fdopen(fd,"wb") as f:f.write(e.new);f.flush();os.fsync(f.fileno())
        return counts(edits)
    except (OSError,ValueError,Cancelled) as exc:
        if created:raise ExportError(f"Export incomplete; {created} new file(s) may remain. No automatic deletion; review contents before using.") from exc
        raise
    finally:
        if dfd is not None:os.close(dfd)
