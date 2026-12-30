"""Read-only comparison against an explicit desired-file checklist."""
from pathlib import Path,PurePosixPath
import hashlib
import json
import os
import re
import stat
import unicodedata

MAX_JSON=1024*1024
MAX_EXPECTED=3000
MAX_ENTRIES=20000
MAX_DEPTH=64
MAX_HASH_BYTES=256*1024*1024
TOTAL_HASH_BYTES=1024*1024*1024
RESERVED=re.compile(r"^(?:con|conin\$|conout\$|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])(?:\.|$)",re.I)

def safe_relative(value):
    if not isinstance(value,str) or not value or len(value)>1024:
        raise ValueError("Invalid relative filename")
    parts=value.split("/")
    if len(parts)>MAX_DEPTH or any(not p or p in {".",".."} or p.endswith((" ",".")) or RESERVED.match(p.split(".")[0].rstrip()) or any(c in '\\:*?"<>|' or ord(c)<32 or 0xD800<=ord(c)<=0xDFFF for c in p) for p in parts):
        raise ValueError("Unsafe or nonportable relative filename")
    return value

def _remote(path): return os.name=="nt" and str(path).startswith(("\\\\","//"))
def _link(st):
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st,"st_file_attributes",0)&getattr(stat,"FILE_ATTRIBUTE_REPARSE_POINT",0x400))
def _signature(st):
    return (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns)

def _pairs(pairs):
    out={}
    for k,v in pairs:
        if k in out: raise ValueError("Duplicate JSON key")
        out[k]=v
    return out

def validate(data):
    if not isinstance(data,dict) or set(data)-{"version","files","manual"} or type(data.get("version")) is not int or data["version"]!=1:
        raise ValueError("Checklist must use version 1")
    files=data.get("files",[]); manual=data.get("manual",[])
    if not isinstance(files,list) or not isinstance(manual,list) or len(files)>MAX_EXPECTED or len(manual)>MAX_EXPECTED:
        raise ValueError("Invalid or oversized checklist")
    clean_files=[]; keys=set()
    for entry in files:
        if not isinstance(entry,dict) or set(entry)-{"path","sha256"}: raise ValueError("Invalid file requirement")
        path=safe_relative(entry.get("path"))
        key=unicodedata.normalize("NFC",path).casefold()
        if key in keys: raise ValueError("Duplicate or case/Unicode-colliding file requirement")
        keys.add(key); item={"path":path}
        if "sha256" in entry:
            digest=entry["sha256"]
            if not isinstance(digest,str) or not re.fullmatch(r"[a-fA-F0-9]{64}",digest): raise ValueError("Invalid SHA-256 requirement")
            item["sha256"]=digest.lower()
        clean_files.append(item)
    for k in keys:
        parts=k.split("/")
        if any("/".join(parts[:i]) in keys for i in range(1,len(parts))):
            raise ValueError("A required file is also an ancestor of another")
    clean_manual=[]
    for item in manual:
        if not isinstance(item,dict) or set(item)-{"text","checked"} or not isinstance(item.get("text"),str) or not 1<=len(item["text"])<=1000 or type(item.get("checked",False)) is not bool:
            raise ValueError("Invalid manual checklist item")
        if any(ord(c)<32 or 0xD800<=ord(c)<=0xDFFF for c in item["text"]):raise ValueError("Unsupported manual text character")
        clean_manual.append({"text":item["text"],"checked":item.get("checked",False)})
    return {"version":1,"files":clean_files,"manual":clean_manual}

def load(path):
    p=Path(path)
    if _remote(p):raise ValueError("Remote paths unsupported")
    try:
        st=p.lstat()
        if _link(st) or not stat.S_ISREG(st.st_mode):raise ValueError("Select a regular local checklist")
        with p.open("rb") as f:raw=f.read(MAX_JSON+1)
    except OSError:raise ValueError("Unable to read checklist") from None
    if len(raw)>MAX_JSON:raise ValueError("Checklist exceeds 1 MiB")
    try:data=json.loads(raw.decode("utf-8-sig"),object_pairs_hook=_pairs)
    except (UnicodeError,json.JSONDecodeError,RecursionError):raise ValueError("Invalid UTF-8 JSON checklist") from None
    return validate(data)

def _inventory(root):
    entries={}; issues=[]; complete=True; count=0; stack=[(root,"",0)]
    while stack:
        folder,prefix,depth=stack.pop()
        try:
            if _link(folder.lstat()):raise OSError
            with os.scandir(folder) as it:
                for entry in it:
                    count+=1
                    if count>MAX_ENTRIES:
                        issues.append({"path":"","reason":"entry limit reached"})
                        return entries,issues,False
                    rel=prefix+entry.name
                    try:
                        info=entry.stat(follow_symlinks=False)
                        if _link(info): entries[rel]="link"; continue
                        if stat.S_ISDIR(info.st_mode):
                            entries[rel]="directory"
                            if depth+1>=MAX_DEPTH:
                                issues.append({"path":rel,"reason":"depth limit reached"});complete=False
                            else:stack.append((Path(entry.path),rel+"/",depth+1))
                        elif stat.S_ISREG(info.st_mode):entries[rel]="file"
                        else:entries[rel]="unsupported"
                    except OSError:entries[rel]="unreadable";complete=False
        except OSError:issues.append({"path":prefix.rstrip("/"),"reason":"directory unavailable"});complete=False
    return entries,issues,complete

def _hash(root,path,budget):
    target=root.joinpath(*path.split("/"))
    fd=None;used=0
    try:
        # Reject reparse points and links anywhere in the selected tree before read.
        current=root
        if _link(current.lstat()):return None,0,"link encountered"
        for part in path.split("/"):
            current=current/part;info=current.lstat()
            if _link(info):return None,0,"link encountered"
        before=target.lstat()
        if not stat.S_ISREG(before.st_mode):return None,0,"not a regular file"
        if before.st_size>min(MAX_HASH_BYTES,budget):return None,0,"hash byte limit"
        flags=os.O_RDONLY|getattr(os,"O_BINARY",0)|getattr(os,"O_NOFOLLOW",0)|getattr(os,"O_NONBLOCK",0)
        fd=os.open(target,flags); opened=os.fstat(fd)
        if not stat.S_ISREG(opened.st_mode) or _link(opened) or _signature(before)!=_signature(opened):return None,0,"file changed"
        digest=hashlib.sha256()
        while True:
            chunk=os.read(fd,min(1024*1024,min(MAX_HASH_BYTES,budget)-used+1))
            if not chunk:break
            used+=len(chunk)
            if used>min(MAX_HASH_BYTES,budget):return None,used,"hash byte limit"
            digest.update(chunk)
        after=os.fstat(fd);final=target.lstat()
        if _link(final) or not stat.S_ISREG(final.st_mode) or used!=opened.st_size or _signature(opened)!=_signature(after) or _signature(after)!=_signature(final):
            return None,used,"file changed during hashing"
        return digest.hexdigest(),used,None
    except OSError:return None,used,"file unavailable"
    finally:
        if fd is not None:os.close(fd)

def audit(root,checklist):
    req=validate(checklist);root=Path(root)
    if _remote(root):raise ValueError("Remote paths unsupported")
    try:
        info=root.lstat()
        if _link(info) or not stat.S_ISDIR(info.st_mode):raise ValueError("Select a regular local folder")
    except OSError:raise ValueError("Unable to inspect selected folder") from None
    entries,issues,complete=_inventory(root)
    rows=[];expected={x["path"] for x in req["files"]};budget=TOTAL_HASH_BYTES
    for item in req["files"]:
        path=item["path"];kind=entries.get(path)
        row={"path":path}
        if kind=="file":
            if "sha256" not in item:row["status"]="present-unverified"
            else:
                digest,used,error=_hash(root,path,budget);budget=max(0,budget-used)
                if error:row.update(status="unknown",reason=error)
                elif digest==item["sha256"]:row["status"]="hash-match"
                else:row["status"]="hash-mismatch"
        elif kind is not None:row.update(status="unknown",reason=kind)
        elif any(entries.get("/".join(path.split("/")[:i])) not in (None,"directory") for i in range(1,len(path.split("/")))):row.update(status="unknown",reason="ancestor is not a normal directory")
        elif complete:row["status"]="missing"
        else:row.update(status="unknown",reason="inventory incomplete")
        rows.append(row)
    for path,kind in sorted(entries.items()):
        if path not in expected and kind!="directory":
            rows.append({"path":path,"status":"extra" if kind=="file" else "unknown","reason":"not required" if kind=="file" else kind})
    counts={}
    for row in rows:counts[row["status"]]=counts.get(row["status"],0)+1
    return {"inventory_complete":complete,"counts":counts,"files":rows,"inventory_issues":issues,
        "manual":req["manual"],"notice":"Evidence only; present-unverified checks existence, not content. No original files changed."}

def save_new(path,content):
    p=Path(path)
    if _remote(p):raise ValueError("Remote paths unsupported")
    try:
        with p.open("x",encoding="utf-8") as f:json.dump(content,f,ensure_ascii=True,indent=2);f.write("\n")
    except FileExistsError:raise ValueError("Destination exists; select a new filename") from None
    except OSError:raise ValueError("Unable to save selected destination") from None
