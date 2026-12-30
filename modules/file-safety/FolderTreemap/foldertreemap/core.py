"""Metadata-only directory scan and squarified rectangle layout."""
from __future__ import annotations

import json
import math
import os
import stat
import threading
from collections import Counter
from dataclasses import dataclass,field
from pathlib import Path
from typing import Callable

MAX_ENTRIES=80_000
MAX_DEPTH=64
MAX_JSON=64*1024*1024
MIB=1024**2
CATEGORY_EXT={
    "Images":{".png",".jpg",".jpeg",".gif",".webp",".bmp",".tif",".tiff",".svg",".heic",".raw",".ico"},
    "Video":{".mp4",".mkv",".mov",".avi",".webm",".m4v",".wmv",".mpeg",".mpg"},
    "Audio":{".mp3",".wav",".flac",".ogg",".opus",".aac",".m4a",".wma"},
    "Documents":{".txt",".md",".pdf",".doc",".docx",".xls",".xlsx",".ppt",".pptx",".csv",".rtf",".odt",".ods"},
    "Archives":{".zip",".7z",".rar",".tar",".gz",".xz",".bz2",".iso"},
    "Code":{".py",".c",".cpp",".h",".rs",".js",".ts",".java",".cs",".go",".html",".css",".json",".xml",".yaml",".yml",".toml",".lua",".tvn"},
    "Programs":{".exe",".dll",".msi",".so",".dylib",".apk",".jar",".app",".bat",".cmd",".ps1"},
}
EXT_CATEGORY={ext:category for category,exts in CATEGORY_EXT.items() for ext in exts}
class Cancelled(RuntimeError):pass

def check_cancel(event):
    if event is not None and event.is_set():raise Cancelled("Folder scan cancelled")
def reparse(s):return bool(getattr(s,"st_file_attributes",0)&getattr(stat,"FILE_ATTRIBUTE_REPARSE_POINT",0x400))
def clean_path(value:str)->str:return "".join(c if c.isprintable() else "�" for c in value[:4096])
def category(name:str)->str:
    ext=Path(name).suffix.lower()
    return EXT_CATEGORY.get(ext,"Other" if ext else "No extension")
def allocated(s)->int|None:
    blocks=getattr(s,"st_blocks",None)
    return int(blocks)*512 if isinstance(blocks,int) and blocks>=0 else None

@dataclass
class Node:
    name:str
    path:str
    kind:str
    logical:int=0
    allocated:int|None=None
    files:int=0
    category:str|None=None
    status:str="ok"
    children:list["Node"]=field(default_factory=list)
    def row(self):
        return {"path":self.path,"kind":self.kind,"logical_bytes":self.logical,"allocated_bytes":self.allocated,
                "files":self.files,"category":self.category,"status":self.status}
@dataclass
class Scan:
    root:Node
    entries:int
    complete:bool
    issues:list[dict]
    issue_count:int
    hardlink_entries:int
    category_totals:dict[str,int]
    def report(self,include_entries=True):
        result={"schema":1,"complete":self.complete,"entries":self.entries,"logical_bytes":self.root.logical,"allocated_bytes":self.root.allocated,
                "files":self.root.files,"hardlink_entries":self.hardlink_entries,"categories":self.category_totals,
                "issues":self.issues,"issue_count":self.issue_count,"warning":"Static metadata snapshot. Logical bytes count every file entry; allocated bytes are per-entry filesystem blocks where available, not unique disk use."}
        if include_entries:
            rows=[];stack=[self.root]
            while stack:
                node=stack.pop();rows.append(node.row());stack.extend(reversed(node.children))
            result["items"]=rows
        return result

def safe_root(path:Path)->Path:
    candidate=Path(os.path.abspath(path))
    st=candidate.lstat()
    if not stat.S_ISDIR(st.st_mode) or stat.S_ISLNK(st.st_mode) or reparse(st):raise ValueError("Select an actual directory, not a link/reparse point.")
    for ancestor in candidate.parents:
        a=ancestor.lstat()
        if stat.S_ISLNK(a.st_mode) or reparse(a):raise ValueError("Selected folder is under a link/reparse path.")
    return candidate

def scan(path:Path,event:threading.Event|None=None,progress:Callable[[int,int],None]|None=None,max_entries=MAX_ENTRIES,max_depth=MAX_DEPTH)->Scan:
    if not 1<=max_entries<=MAX_ENTRIES or not 1<=max_depth<=MAX_DEPTH:raise ValueError("Invalid scan bounds")
    selected=safe_root(path)
    root=Node("Selected folder",".","directory")
    nodes=[root];issues=[];issue_count=0;count=0;observed_bytes=0;hardlink_entries=0;complete=True;categories=Counter()
    pending=[(selected,root,0)]
    def issue(code,name):
        nonlocal complete,issue_count
        complete=False;issue_count+=1
        if len(issues)<2000:issues.append({"code":code,"path":name})
    while pending:
        check_cancel(event)
        directory,parent,depth=pending.pop()
        if depth>=max_depth:
            parent.status="depth-limit";issue("depth-limit",parent.path);continue
        try:
            d=directory.lstat()
            if stat.S_ISLNK(d.st_mode) or reparse(d) or not stat.S_ISDIR(d.st_mode):
                parent.status="link";issue("link",parent.path);continue
            with os.scandir(directory) as entries:
                for entry in entries:
                    check_cancel(event)
                    if count>=max_entries:
                        parent.status="entry-limit";issue("entry-limit",parent.path)
                        for _,node,_ in pending:node.status="not-scanned"
                        pending.clear();break
                    count+=1
                    local=Path(entry.path);relative=local.relative_to(selected).as_posix()
                    try:s=entry.stat(follow_symlinks=False)
                    except OSError:
                        child=Node(entry.name,relative,"unknown",status="unreadable");parent.children.append(child);nodes.append(child);issue("unreadable",relative);continue
                    if stat.S_ISLNK(s.st_mode) or reparse(s):
                        child=Node(entry.name,relative,"link",status="skipped");parent.children.append(child);nodes.append(child);issue("link",relative);continue
                    if stat.S_ISDIR(s.st_mode):
                        child=Node(entry.name,relative,"directory");pending.append((local,child,depth+1))
                    elif stat.S_ISREG(s.st_mode):
                        size=max(0,s.st_size);group=category(entry.name)
                        child=Node(entry.name,relative,"file",size,allocated(s),1,group)
                        observed_bytes+=size;categories[group]+=size
                        if getattr(s,"st_nlink",1)>1:hardlink_entries+=1
                    else:
                        child=Node(entry.name,relative,"special",status="skipped");issue("special",relative)
                    parent.children.append(child);nodes.append(child)
                    if progress and count%50==0:progress(count,observed_bytes)
        except OSError:
            parent.status="unreadable";issue("unreadable-directory",parent.path)
    # Parents appear before children; reverse order computes subtree totals without recursion.
    for node in reversed(nodes):
        if node.kind=="directory":
            node.logical=sum(child.logical for child in node.children);node.files=sum(child.files for child in node.children)
            if any(child.status!="ok" for child in node.children) and node.status=="ok":node.status="partial"
            file_bearing=[child for child in node.children if child.files>0]
            node.allocated=sum(child.allocated for child in file_bearing) if all(child.allocated is not None for child in file_bearing) else None
            if node.status!="ok":node.allocated=None
    if progress:progress(count,observed_bytes)
    return Scan(root,count,complete,issues,issue_count,hardlink_entries,dict(sorted(categories.items(),key=lambda x:-x[1])))

def subtree_categories(node:Node)->dict[str,int]:
    result=Counter();stack=[node]
    while stack:
        item=stack.pop()
        if item.kind=="file":result[item.category or "Other"]+=item.logical
        else:stack.extend(item.children)
    return dict(sorted(result.items(),key=lambda x:-x[1]))
@dataclass(frozen=True)
class Rect:
    x:float;y:float;w:float;h:float
@dataclass(frozen=True)
class Tile:
    node:Node
    rect:Rect

def worst(row:list[tuple[Node,float]],side:float)->float:
    if not row or side<=0:return math.inf
    weights=[area for _,area in row];total=sum(weights)
    if total<=0:return math.inf
    return max(side*side*max(weights)/(total*total),(total*total)/(side*side*min(weights)))
def layout_row(row:list[tuple[Node,float]],rect:Rect)->tuple[list[Tile],Rect]:
    total=sum(area for _,area in row)
    x,y,w,h=rect.x,rect.y,rect.w,rect.h
    result=[]
    if total<=0 or w<=1e-10 or h<=1e-10:return result,rect
    if w>=h:
        strip=total/max(h,1e-300);cursor=y
        for node,area in row:
            length=area/strip
            result.append(Tile(node,Rect(x,cursor,strip,length)));cursor+=length
        remaining=Rect(x+strip,y,max(0,w-strip),h)
    else:
        strip=total/max(w,1e-300);cursor=x
        for node,area in row:
            length=area/strip
            result.append(Tile(node,Rect(cursor,y,length,strip)));cursor+=length
        remaining=Rect(x,y+strip,w,max(0,h-strip))
    return result,remaining

def aggregate_other(children:list[Node],max_tiles=80)->list[Node]:
    if not 2<=max_tiles<=200:raise ValueError("Invalid tile limit")
    positive=sorted((n for n in children if n.logical>0),key=lambda n:(-n.logical,n.name.casefold()))
    if len(positive)<=max_tiles:return positive
    head=positive[:max_tiles-1];tail=positive[max_tiles-1:]
    known=all(n.allocated is not None for n in tail)
    other=Node(f"Other ({len(tail):,} items)","[other]","group",sum(n.logical for n in tail),
               sum(n.allocated for n in tail) if known else None,sum(n.files for n in tail),children=tail)
    return head+[other]

def squarify(nodes:list[Node],width:float,height:float,max_tiles=80)->list[Tile]:
    if not math.isfinite(width) or not math.isfinite(height) or width<=0 or height<=0:return []
    items=aggregate_other(nodes,max_tiles)
    total=sum(n.logical for n in items)
    if total<=0:return []
    scaled=sorted(((n,n.logical*(width*height)/total) for n in items),key=lambda a:-a[1])
    rect=Rect(0,0,width,height);row=[];tiles=[]
    for item in scaled:
        side=min(rect.w,rect.h)
        if not row or worst(row+[item],side)<=worst(row,side):
            row.append(item)
        else:
            fresh,rect=layout_row(row,rect);tiles.extend(fresh);row=[item]
    if row:
        # Keep last row within its remaining rectangle despite floating rounding.
        fresh,_=layout_row(row,rect);tiles.extend(fresh)
    return tiles

def human(n:int|None)->str:
    if n is None:return "Unavailable"
    value=float(n)
    for unit in ("B","KiB","MiB","GiB","TiB","PiB"):
        if value<1024 or unit=="PiB":return f"{value:.0f} {unit}" if unit=="B" else f"{value:.2f} {unit}"
        value/=1024
    return str(n)

def render(scan_result:Scan)->str:
    root=scan_result.root
    lines=[f"FolderTreemap | {'complete' if scan_result.complete else 'PARTIAL'}",
           f"File entries: {root.files:,} | Logical size: {human(root.logical)} | Allocated: {human(root.allocated)}",
           f"Entries observed: {scan_result.entries:,} | Hardlinked file entries: {scan_result.hardlink_entries:,}","Largest top-level items:"]
    for child in sorted(root.children,key=lambda n:-n.logical)[:30]:
        lines.append(f"  {human(child.logical):>12} | {child.kind} | {clean_path(child.path)}")
    lines.append("Extension groups:")
    lines.extend(f"  {k}: {human(v)}" for k,v in scan_result.category_totals.items())
    if scan_result.issues:lines.append(f"Recorded issues: {scan_result.issue_count} (details capped at 2000)")
    lines.append(scan_result.report(False)["warning"])
    return "\n".join(lines)+"\n"

def save_new(report,path):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        total=0
        encoder=json.JSONEncoder(ensure_ascii=True,indent=2,allow_nan=False)
        with os.fdopen(fd,"wb") as file:
            for fragment in encoder.iterencode(report):
                data=fragment.encode("utf-8");total+=len(data)
                if total+1>MAX_JSON:raise ValueError("JSON report exceeds size limit")
                file.write(data)
            file.write(b"\n")
    except BaseException:
        path.unlink(missing_ok=True);raise
