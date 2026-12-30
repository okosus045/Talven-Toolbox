"""Isolated subprocess worker; never render, extract, or execute PDF content."""
from __future__ import annotations

import json
import itertools
import logging
import math
import os
import re
import sys
import warnings
from pathlib import Path
from typing import Any

MAX_SIZE=64*1024*1024
MAX_PAGES=500
MAX_ACTIONS=4000
MAX_ANNOTATIONS=4000
STANDARD_INFO={"/Title","/Author","/Subject","/Keywords","/Creator","/Producer","/CreationDate","/ModDate","/Trapped"}
ACTION_TYPES={"/JavaScript","/Launch","/URI","/GoToR","/GoToE","/SubmitForm","/ImportData","/RichMediaExecute"}
def apply_limits():
    # Optional on Unix; Windows still has a file-size cap/parent wall-clock timeout.
    try:
        import resource
        for key,soft in (("RLIMIT_AS",768*1024*1024),("RLIMIT_CPU",65)):
            if not hasattr(resource,key):continue
            category=getattr(resource,key);old_soft,old_hard=resource.getrlimit(category)
            cap=soft if old_soft==resource.RLIM_INFINITY else min(soft,old_soft)
            if old_hard!=resource.RLIM_INFINITY:cap=min(cap,old_hard)
            resource.setrlimit(category,(cap,old_hard))
    except (ImportError,OSError,ValueError):pass

class DiagnosticCounter(logging.Handler):
    def __init__(self):super().__init__(logging.WARNING);self.count=0
    def emit(self,record):self.count+=1

def add(out,severity,code,message):
    out["findings"].append({"severity":severity,"code":code,"message":message})
def markers(path:Path,out):
    size=path.stat().st_size
    with path.open("rb") as file:
        head=file.read(1024)
        file.seek(max(0,size-8192));tail=file.read(8192)
    header=re.search(br"%PDF-(\d\.\d)",head)
    out["pdf_version"]=header.group(1).decode("ascii") if header else None
    if not header:add(out,"risk","header","PDF header not found near the beginning of the file.")
    elif header.start()!=0:add(out,"warning","header-offset","PDF header is not at byte offset zero.")
    eof=tail.rfind(b"%%EOF")
    out["markers"]["eof_near_end"]=eof>=0
    if eof<0:
        add(out,"risk","missing-eof","No end-of-file marker found in the last 8 KiB; the PDF may be truncated or malformed.")
    else:
        if tail[eof+5:].strip(b"\x00\r\n\t \x0c"):
            add(out,"warning","trailing-data","Non-whitespace data follows the last PDF EOF marker in the inspected tail.")
        matches=list(re.finditer(br"startxref\s+(\d+)\s*",tail[:eof]))
        out["markers"]["startxref_near_end"]=bool(matches)
        if not matches:add(out,"warning","startxref","No final startxref offset found near EOF.")
        else:
            numeric=matches[-1].group(1)
            if len(numeric)>18 or int(numeric)>=size:
                add(out,"risk","xref-offset","Final cross-reference offset is outside the file.")
def resolved(obj):
    return obj.get_object() if hasattr(obj,"get_object") else obj

def number(value,lo=-1e9,hi=1e9):
    try:
        result=float(value)
        return result if math.isfinite(result) and lo<=result<=hi else None
    except (ValueError,TypeError,OverflowError):return None
def scan_page_geometry(page,index):
    unit=number(page.get("/UserUnit",1),0.00001,75000)
    if unit is None:raise ValueError("Invalid user-unit")
    def box(obj):
        w=number(obj.width,0.000001,1e8);h=number(obj.height,0.000001,1e8)
        if w is None or h is None:raise ValueError("Invalid page rectangle")
        return [round(w*unit*25.4/72,3),round(h*unit*25.4/72,3)]
    media=box(page.mediabox);crop=box(page.cropbox)
    rotate=number(page.get("/Rotate",0),-36000,36000)
    if rotate is None:raise ValueError("Invalid rotation")
    rotate=rotate%360
    displayed=list(reversed(crop)) if rotate in (90,270) else crop
    orientation="square" if abs(displayed[0]-displayed[1])<0.1 else ("landscape" if displayed[0]>displayed[1] else "portrait")
    return {"page":index,"media_mm":media,"crop_mm":crop,"displayed_mm":displayed,"user_unit":unit,"rotation":rotate,"orientation":orientation,
            "unusual_rotation":rotate not in (0,90,180,270)}

class StructureScan:
    def __init__(self):
        self.attachments=set();self.actions=set();self.seen=set();self.action_count=0;self.annotation_count=0;self.partial=False
    def object_id(self,obj):
        if hasattr(obj,"idnum"):return ("ref",int(obj.idnum),int(getattr(obj,"generation",0)))
        return ("object",id(obj))
    def action(self,initial,additional=False):
        queue=[(initial,additional)]
        while queue:
            if self.action_count>=MAX_ACTIONS:self.partial=True;return
            raw,extra=queue.pop()
            if raw is None:continue
            key=self.object_id(raw)
            if key in self.seen:continue
            self.seen.add(key);self.action_count+=1
            try:obj=resolved(raw)
            except Exception:self.partial=True;continue
            if isinstance(obj,list):
                allowance=max(0,MAX_ACTIONS-len(queue))
                queue.extend((x,False) for x in obj[:allowance])
                if len(obj)>allowance:self.partial=True
                continue
            if not isinstance(obj,dict):continue
            if extra:
                allowance=max(0,MAX_ACTIONS-len(queue))
                queue.extend((v,False) for v in itertools.islice(obj.values(),allowance))
                if len(obj)>allowance:self.partial=True
                continue
            mode=str(obj.get("/S",""))
            if mode in ACTION_TYPES:self.actions.add(mode[1:])
            if "/JS" in obj:self.actions.add("JavaScript")
            if "/Next" in obj:queue.append((obj.get("/Next"),False))
    def inspect_holder(self,holder,where):
        if not isinstance(holder,dict):return
        if "/AF" in holder:self.attachments.add(where+" associated-file entry")
        if "/Collection" in holder:self.attachments.add("collection entry")
        self.action(holder.get("/A"))
        self.action(holder.get("/AA"),additional=True)
    def inspect_catalog(self,root):
        self.inspect_holder(root,"catalog")
        if "/OpenAction" in root:self.action(root.get("/OpenAction"))
        try:
            names=resolved(root.get("/Names"))
            if isinstance(names,dict):
                if "/EmbeddedFiles" in names:self.attachments.add("embedded-files name tree")
                if "/JavaScript" in names:self.actions.add("JavaScript")
        except Exception:self.partial=True
        # AcroForm field actions, bounded tree, without reading names or field values.
        try:
            form=resolved(root.get("/AcroForm"))
            fields=resolved(form.get("/Fields",[])) if isinstance(form,dict) else []
            queue=list(fields[:MAX_ACTIONS]) if isinstance(fields,list) else []
            if isinstance(fields,list) and len(fields)>MAX_ACTIONS:self.partial=True
            seen=set()
            while queue:
                if len(seen)>=MAX_ACTIONS:self.partial=True;break
                obj=queue.pop();key=self.object_id(obj)
                if key in seen:continue
                seen.add(key);field=resolved(obj)
                if not isinstance(field,dict):continue
                self.inspect_holder(field,"form-field")
                kids=resolved(field.get("/Kids",[]))
                if isinstance(kids,list):
                    if len(kids)>MAX_ACTIONS:self.partial=True
                    queue.extend(kids[:MAX_ACTIONS])
                if len(queue)>MAX_ACTIONS:queue=queue[:MAX_ACTIONS];self.partial=True
        except Exception:self.partial=True
    def inspect_page(self,page):
        self.inspect_holder(page,"page")
        try:
            annotations=resolved(page.get("/Annots",[]))
            if not isinstance(annotations,list):return
            for raw in annotations:
                if self.annotation_count>=MAX_ANNOTATIONS:self.partial=True;break
                self.annotation_count+=1
                annotation=resolved(raw)
                if not isinstance(annotation,dict):continue
                subtype=str(annotation.get("/Subtype",""))
                if subtype=="/FileAttachment":self.attachments.add("file-attachment annotation")
                if subtype in {"/RichMedia","/Movie","/Sound","/Screen","/3D"}:self.actions.add("active-media annotation")
                self.inspect_holder(annotation,"annotation")
        except Exception:self.partial=True

def audit(path:Path)->dict[str,Any]:
    size=path.stat().st_size
    if size>MAX_SIZE:raise ValueError("PDF exceeds the 64 MiB structure-audit limit")
    out={"schema":1,"file_size":size,"pdf_version":None,"markers":{"eof_near_end":False,"startxref_near_end":False},
         "status":"headers only","encrypted":None,"page_count":None,"pages":[],"metadata_keys":[],"other_metadata_key_count":0,
         "xmp_present":None,"attachment_indicators":[],"action_indicators":[],"parser_diagnostics":0,"scan_partial":False,"findings":[]}
    markers(path,out)
    counter=DiagnosticCounter()
    log=logging.getLogger("pypdf");log.handlers=[counter];log.propagate=False;log.setLevel(logging.WARNING)
    try:from pypdf import PdfReader
    except ImportError:
        add(out,"warning","parser-missing","Optional pypdf is not installed; only header/tail markers were inspected.")
        out["scan_partial"]=True;return out
    try:
        with path.open("rb") as source:
            # No output/rendering/extraction of document content.
            reader=PdfReader(source,strict=False,root_object_recovery_limit=2000,xref_stream_maximum_entries=200000)
            out["encrypted"]=bool(reader.is_encrypted)
            if reader.is_encrypted:
                out["status"]="encrypted"
                add(out,"warning","encrypted","Encryption is declared. Page data and metadata were not inspected; no password was requested.")
                out["scan_partial"]=True
            else:
                out["status"]="structure parsed"
                try:
                    info=resolved(reader.trailer.get("/Info"))
                    if isinstance(info,dict):
                        keys={str(k) for k in info.keys()}
                        out["metadata_keys"]=sorted(keys&STANDARD_INFO)
                        out["other_metadata_key_count"]=len(keys-STANDARD_INFO)
                except Exception:
                    out["scan_partial"]=True;add(out,"warning","info","Metadata dictionary could not be enumerated.")
                scanner=StructureScan()
                try:
                    root=resolved(reader.trailer.get("/Root"))
                    if isinstance(root,dict):
                        out["xmp_present"]="/Metadata" in root
                        scanner.inspect_catalog(root)
                    else:out["scan_partial"]=True
                except Exception:out["scan_partial"]=True
                try:
                    pages=reader.pages;count=len(pages);out["page_count"]=count
                    if count==0:add(out,"warning","no-pages","No pages were reported.")
                    if count>MAX_PAGES:
                        out["scan_partial"]=True;add(out,"warning","page-limit","Only the first 500 pages were inspected.")
                    for i in range(min(count,MAX_PAGES)):
                        try:
                            page=pages[i]
                            row=scan_page_geometry(page,i+1);out["pages"].append(row)
                            if row["unusual_rotation"]:
                                add(out,"warning","rotation","A page declares an unusual rotation.")
                            scanner.inspect_page(page)
                        except Exception:
                            out["scan_partial"]=True
                            add(out,"warning","page","Page geometry or annotation structure could not be inspected.")
                except Exception:
                    out["scan_partial"]=True;add(out,"risk","pages","Page tree could not be parsed.")
                out["attachment_indicators"]=sorted(scanner.attachments);out["action_indicators"]=sorted(scanner.actions)
                if scanner.attachments:add(out,"warning","attachments","Attachment or associated-file structure is present; contents and names were not extracted.")
                if scanner.actions:add(out,"warning","actions","Action/script/active-media indicators are present; nothing was executed.")
                if scanner.partial:
                    out["scan_partial"]=True;add(out,"warning","action-limit","Action/annotation checks were incomplete or exceeded the bounded traversal limits.")
    except Exception:
        out["status"]="parser failed";out["scan_partial"]=True
        add(out,"risk","parser-error","PDF parser could not load the document. It may be damaged, unsupported, or malformed.")
    out["parser_diagnostics"]=counter.count
    if counter.count:add(out,"warning","parser-diagnostics","Parser warnings were emitted. Raw diagnostics may contain private content and are not retained.")
    return out

if __name__=="__main__":
    apply_limits()
    warnings.simplefilter("ignore")
    try:
        if len(sys.argv)!=2:raise ValueError("invalid input")
        report=audit(Path(sys.argv[1]))
        print(json.dumps(report,ensure_ascii=True,allow_nan=False,separators=(",",":")))
    except BaseException:
        # Never leak parser text, paths, metadata values or source contents.
        print(json.dumps({"worker_error":True}))
        raise SystemExit(1)
