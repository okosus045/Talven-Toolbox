"""Local photo date distribution. Capture timestamps are metadata hints, not proof."""
from __future__ import annotations
import argparse, datetime as dt, json, os, re, stat, sys
from contextlib import contextmanager
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from PIL import Image,ImageOps

MAX_FILES=2000
MAX_ENTRIES=20000
MAX_FILE_BYTES=64*1024*1024
MAX_PIXELS=32_000_000
EXTS={".png",".jpg",".jpeg",".tif",".tiff",".webp",".bmp"}
DATE_TIME_ORIGINAL=36867
OFFSET_TIME_ORIGINAL=36881
EXIF_IFD=34665
DATE_RE=re.compile(r"\d{4}:\d{2}:\d{2} \d{2}:\d{2}:\d{2}")
OFFSET_RE=re.compile(r"([+-])(\d{2}):(\d{2})")

@dataclass(frozen=True)
class Item:
    path:Path
    timestamp:dt.datetime|None
    source:str
    timezone_known:bool
    @property
    def month(self):return self.timestamp.strftime("%Y-%m") if self.timestamp else "unknown"

@dataclass
class Scan:
    items:list[Item]
    examined:int
    skipped:int
    truncated:bool
    cancelled:bool
    def report(self):
        counts=Counter((i.month,i.source,"known" if i.timezone_known else "unknown") for i in self.items)
        return {"schema":1,"examined_entries":self.examined,"photo_count":len(self.items),"skipped":self.skipped,"truncated":self.truncated,"cancelled":self.cancelled,
          "months":[{"month":m,"date_source":s,"timezone":z,"count":n} for (m,s,z),n in sorted(counts.items())],
          "note":"EXIF capture month uses camera wall time; modified fallback uses UTC. Metadata may be missing, wrong or edited."}

def capture_datetime(raw,offset=None):
    if not isinstance(raw,str) or not DATE_RE.fullmatch(raw):return None
    try:value=dt.datetime.strptime(raw,"%Y:%m:%d %H:%M:%S")
    except ValueError:return None
    if isinstance(offset,str):
        m=OFFSET_RE.fullmatch(offset)
        if m:
            h,minute=int(m[2]),int(m[3])
            if h<=14 and minute<60 and (h<14 or minute==0):
                delta=dt.timedelta(hours=h,minutes=minute)*(-1 if m[1]=="-" else 1)
                return value.replace(tzinfo=dt.timezone(delta))
    return value

def regular(info):
    return stat.S_ISREG(info.st_mode) and not getattr(info,"st_file_attributes",0)&getattr(stat,"FILE_ATTRIBUTE_REPARSE_POINT",0)
def directory(info):
    return stat.S_ISDIR(info.st_mode) and not getattr(info,"st_file_attributes",0)&getattr(stat,"FILE_ATTRIBUTE_REPARSE_POINT",0)
@contextmanager
def opened_regular(p, info):
    fd=os.open(p,os.O_RDONLY|getattr(os,"O_BINARY",0)|getattr(os,"O_NOFOLLOW",0))
    with os.fdopen(fd,"rb") as f:
        actual=os.fstat(f.fileno())
        if not regular(actual) or (info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns)!=(actual.st_dev,actual.st_ino,actual.st_size,actual.st_mtime_ns):
            raise OSError("File changed before read.")
        yield f

def read_item(p, fallback=False):
    p=Path(p);info=p.lstat()
    if not regular(info) or info.st_size>MAX_FILE_BYTES:raise ValueError("Unsupported or oversized file.")
    with opened_regular(p,info) as f,Image.open(f, formats=["PNG","JPEG","TIFF","WEBP","BMP"]) as im:
        if im.format not in {"PNG","JPEG","TIFF","WEBP","BMP"} or im.width*im.height>MAX_PIXELS:raise ValueError("Unsupported or oversized image.")
        # Read only requested EXIF capture fields; no GPS extraction or reporting.
        exif=im.getexif()
        inner=exif.get_ifd(EXIF_IFD) if EXIF_IFD in exif else {}
        timestamp=capture_datetime(inner.get(DATE_TIME_ORIGINAL,exif.get(DATE_TIME_ORIGINAL)),inner.get(OFFSET_TIME_ORIGINAL,exif.get(OFFSET_TIME_ORIGINAL)))
    if timestamp:return Item(p,timestamp,"exif_capture",timestamp.tzinfo is not None)
    if fallback:
        try:return Item(p,dt.datetime.fromtimestamp(info.st_mtime,dt.timezone.utc),"filesystem_modified",True)
        except (OverflowError,OSError,ValueError):pass
    return Item(p,None,"unknown",False)

def scan(folder,recursive=False,fallback=False,limit=MAX_FILES,cancel=None,progress=None):
    root=Path(folder)
    if not directory(root.lstat()):raise ValueError("Choose a real local folder, not a link.")
    if type(limit) is not int or not 1<=limit<=MAX_FILES:raise ValueError("Photo limit must be 1–2000.")
    todo=[root];items=[];examined=skipped=attempted=0;truncated=cancelled=False
    while todo:
        if cancel is not None and cancel.is_set():cancelled=True;break
        current=todo.pop()
        try:
            if not directory(current.lstat()):skipped+=1;continue
            with os.scandir(current) as entries:
                for entry in entries:
                    if cancel is not None and cancel.is_set():cancelled=True;break
                    if examined>=MAX_ENTRIES or attempted>=limit:truncated=True;break
                    examined+=1
                    try:
                        info=entry.stat(follow_symlinks=False)
                        if recursive and directory(info):todo.append(Path(entry.path))
                        elif Path(entry.name).suffix.lower() in EXTS:
                            attempted+=1
                            if not regular(info):skipped+=1;continue
                            try:items.append(read_item(Path(entry.path),fallback))
                            except (OSError,ValueError,SyntaxError,TypeError,KeyError,Image.DecompressionBombError):skipped+=1
                        if progress and examined%20==0:progress(examined,len(items))
                    except OSError:skipped+=1
        except OSError:skipped+=1
        if truncated or cancelled:break
    return Scan(items,examined,skipped,truncated,cancelled)

def thumbnail(item,dimensions=(120,90)):
    p=item.path;info=p.lstat()
    if not regular(info) or info.st_size>MAX_FILE_BYTES:raise ValueError("File unavailable.")
    with opened_regular(p,info) as f,Image.open(f, formats=["PNG","JPEG","TIFF","WEBP","BMP"]) as im:
        if im.format not in {"PNG","JPEG","TIFF","WEBP","BMP"} or im.width*im.height>MAX_PIXELS:raise ValueError("Unsupported or oversized image.")
        im.draft("RGB",dimensions);im=ImageOps.exif_transpose(im);im.thumbnail(dimensions)
        # New pixels in memory, no stored EXIF or thumbnail cache.
        out=Image.new("RGB",im.size);out.paste(im.convert("RGB"));return out

def export(scan_result,path):
    p=Path(path)
    if p.suffix.lower()!=".json":raise ValueError("Choose a new JSON file.")
    with p.open("x",encoding="utf-8") as f:json.dump(scan_result.report(),f,indent=2);f.write("\n")

def main(argv=None):
    a=argparse.ArgumentParser(description=__doc__);sub=a.add_subparsers(dest="cmd")
    p=sub.add_parser("scan");p.add_argument("folder");p.add_argument("--recursive",action="store_true");p.add_argument("--modified-fallback",action="store_true");p.add_argument("--limit",type=int,default=MAX_FILES);p.add_argument("--report")
    sub.add_parser("gui");v=a.parse_args(argv)
    try:
        if v.cmd=="scan":
            result=scan(v.folder,v.recursive,v.modified_fallback,v.limit)
            if v.report:export(result,v.report)
            print(json.dumps(result.report(),indent=2))
        else:
            from photodatemap_gui import main as gui;gui()
        return 0
    except (OSError,ValueError) as e:print(str(e),file=sys.stderr);return 1
if __name__=="__main__":raise SystemExit(main())
