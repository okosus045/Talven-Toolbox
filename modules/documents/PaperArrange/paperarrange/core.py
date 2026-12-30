"""Arrange explicitly selected static PDF pages; refuse interactive structures."""
from __future__ import annotations

from dataclasses import dataclass
import io
import math
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile

MAX_INPUT=16*1024*1024
MAX_TOTAL=48*1024*1024
MAX_OUTPUT=64*1024*1024
MAX_PAGES=500
MAX_PARTS=16
MAX_OBJECTS=100_000

# Deliberately conservative: refuse even benign annotations, names, outlines,
# forms, collections and action keys rather than attempt unsafe sanitization.
BANNED_KEYS={"/A","/AA","/OpenAction","/JS","/JavaScript","/Launch","/Names","/Annots","/AcroForm","/XFA",
             "/EmbeddedFiles","/EF","/AF","/AFRelationship","/Collection","/RichMedia","/RichMediaContent",
             "/Movie","/Sound","/3D","/Rendition","/FileSpec","/Filespec","/FS","/Outlines","/Threads",
             "/PresSteps","/AdditionalActions","/OCProperties","/Perms"}
BANNED_NAMES={"/Action","/Filespec","/EmbeddedFile","/Annot","/FileAttachment","/Widget","/Link","/Screen","/RichMedia",
              "/JavaScript","/Launch","/SubmitForm","/ImportData","/GoToR","/GoToE","/URI","/Rendition",
              "/Movie","/Sound","/3D","/Named","/Hide","/SetOCGState","/Thread","/ResetForm"}
VISUAL_KEYS={"/Type","/MediaBox","/CropBox","/BleedBox","/TrimBox","/ArtBox","/Rotate","/Resources","/Contents","/UserUnit","/Group"}


class PDFError(ValueError):pass
class Cancelled(Exception):pass


def dependency():
    try:
        from pypdf import PdfReader,PdfWriter
        from pypdf.generic import DictionaryObject,ArrayObject,IndirectObject,StreamObject,NameObject
    except ImportError as exc:raise PDFError("pypdf is required; install requirements.txt") from exc
    return PdfReader,PdfWriter,DictionaryObject,ArrayObject,IndirectObject,StreamObject,NameObject


def reparse(s):return stat.S_ISLNK(s.st_mode) or bool(getattr(s,"st_file_attributes",0)&0x400)


def stopped(cancel):
    if cancel():raise Cancelled("operation cancelled")


def audit_graph(reader,cancel=lambda:False):
    """Reject known active/interactive types in all objects reachable from trailer.

    Never extract content text, render, or execute. This is not a malicious-PDF
    sanitizer. Only simple, trusted static documents should be used.
    """
    _,_,Dict,Array,Indirect,Stream,Name=dependency()
    if reader.is_encrypted:raise PDFError("encrypted PDF refused")
    stack=[(reader.trailer,0)]
    visited_refs=set();visited_direct=set();count=0
    while stack:
        stopped(cancel)
        node,depth=stack.pop()
        count+=1
        if count>MAX_OBJECTS or depth>128:raise PDFError("PDF object/depth limit exceeded")
        if isinstance(node,Indirect):
            key=(id(node.pdf),node.idnum,node.generation)
            if key in visited_refs:continue
            visited_refs.add(key)
            try:resolved=node.get_object()
            except Exception as exc:raise PDFError("unreadable indirect PDF object") from exc
            if resolved is None:raise PDFError("unresolved PDF object")
            stack.append((resolved,depth+1));continue
        if isinstance(node,Name):
            if str(node) in BANNED_NAMES:raise PDFError("interactive/action/attachment structure detected; input refused")
            continue
        if isinstance(node,(Dict,Array)):
            identity=id(node)
            if identity in visited_direct:continue
            visited_direct.add(identity)
        if isinstance(node,(Dict,Array)) and len(stack)+len(node)>MAX_OBJECTS:
            raise PDFError("PDF object/depth limit exceeded")
        if isinstance(node,Dict):
            if any(str(key) in BANNED_KEYS for key in node.keys()):
                raise PDFError("interactive/action/attachment structure detected; input refused")
            if isinstance(node,Stream) and any(str(key) in ("/F","/FFilter","/FDecodeParms") for key in node.keys()):
                raise PDFError("external file stream refused")
            for key,value in node.items():
                # Keys and names only tested for active structures; no arbitrary
                # text or stream contents are printed or retained in reports.
                stack.append((value,depth+1))
        elif isinstance(node,Array):
            stack.extend((item,depth+1) for item in node)


def read_pdf(path,cancel=lambda:False):
    stopped(cancel)
    p=Path(path).absolute()
    if p.suffix.lower()!=".pdf":raise PDFError("select a PDF file")
    before=p.lstat()
    if reparse(before) or not stat.S_ISREG(before.st_mode):raise PDFError("select a real regular file, not symlink/junction")
    if not 8<=before.st_size<=MAX_INPUT:raise PDFError("input file outside supported 8 bytes..16 MiB")
    fd=os.open(p,os.O_RDONLY|getattr(os,"O_BINARY",0)|getattr(os,"O_NOFOLLOW",0)|getattr(os,"O_NONBLOCK",0))
    with os.fdopen(fd,"rb") as f:
        opened=os.fstat(f.fileno())
        if not stat.S_ISREG(opened.st_mode) or (opened.st_dev,opened.st_ino,opened.st_size)!=(before.st_dev,before.st_ino,before.st_size):
            raise PDFError("input changed while opening")
        data=f.read(MAX_INPUT+1)
        after=os.fstat(f.fileno())
        if (opened.st_size,opened.st_mtime_ns)!=(after.st_size,after.st_mtime_ns) or len(data)!=opened.st_size:
            raise PDFError("input changed during read")
    if len(data)>MAX_INPUT or not data.startswith(b"%PDF-"):raise PDFError("invalid or oversized PDF header")
    try:
        PdfReader,*_=dependency()
        reader=PdfReader(io.BytesIO(data),strict=True)
        if reader.is_encrypted:raise PDFError("encrypted PDF refused")
        audit_graph(reader,cancel)
        if not 1<=len(reader.pages)<=MAX_PAGES:raise PDFError("PDF page count must be 1..500")
        for page in reader.pages:
            stopped(cancel)
            box=page.mediabox
            width,height=float(box.width),float(box.height)
            unit=float(page.get("/UserUnit",1))
            if not all(math.isfinite(x) and x>0 for x in (width,height,unit)) or width*unit>14400 or height*unit>14400:
                raise PDFError("invalid or excessive page dimensions")
    except (PDFError,Cancelled):raise
    except Exception as exc:raise PDFError("invalid or unsupported PDF structure") from exc
    return reader,len(data)


def page_spec(text,total):
    if not isinstance(text,str) or len(text)>4000:raise PDFError("invalid page selection")
    if not 1<=total<=MAX_PAGES:raise PDFError("invalid page count")
    if text.strip().lower()=="all":return list(range(1,total+1))
    result=[]
    for part in re.split(r"[,\s]+",text.strip()):
        if not part:continue
        if re.fullmatch(r"[0-9]{1,4}",part):a=b=int(part)
        elif re.fullmatch(r"[0-9]{1,4}-[0-9]{1,4}",part):a,b=map(int,part.split("-"))
        else:raise PDFError("use page numbers/ranges, e.g. 3,1,5-2 or all")
        if not 1<=a<=total or not 1<=b<=total:raise PDFError("page outside input range")
        result.extend(range(a,b+(1 if b>=a else -1),1 if b>=a else -1))
        if len(result)>MAX_PAGES:raise PDFError("selection exceeds 500 pages")
    if not result:raise PDFError("empty page selection")
    return result


@dataclass
class Plan:
    readers:list
    mapping:list
    input_bytes:int

    @property
    def output_pages(self):return len(self.mapping)


def prepare(parts,cancel=lambda:False):
    """Each part is (user-selected path, one-based page specification)."""
    if not 1<=len(parts)<=MAX_PARTS:raise PDFError("select 1..16 input parts")
    readers=[];mapping=[];overall=0
    for i,(path,pages) in enumerate(parts,1):
        stopped(cancel)
        # Repeated selections are permitted. Limit total bytes even for repeated inputs.
        s=Path(path).lstat()
        if overall+s.st_size>MAX_TOTAL:raise PDFError("total inputs exceed 48 MiB")
        reader,size=read_pdf(path,cancel)
        overall+=size
        if overall>MAX_TOTAL:raise PDFError("total inputs exceed 48 MiB")
        selected=page_spec(pages,len(reader.pages))
        if len(mapping)+len(selected)>MAX_PAGES:raise PDFError("output exceeds 500 pages")
        readers.append(reader)
        mapping.extend((i,n) for n in selected)
    return Plan(readers,mapping,overall)


def preview_text(plan):
    lines=[f"{len(plan.readers)} input part(s) → {len(plan.mapping)} output pages",
           "Page order (no document content):"]
    lines.extend(f"{i:3}. input {part}, page {page}" for i,(part,page) in enumerate(plan.mapping,1))
    lines.append("Privacy warning: selected pages may retain unused/shared resources from omitted pages. Not a privacy sanitizer.")
    return "\n".join(lines)


class BoundedWriter:
    def __init__(self,f,cancel):self.f=f;self.cancel=cancel
    def write(self,data):
        stopped(self.cancel)
        if self.f.tell()+len(data)>MAX_OUTPUT:raise PDFError("output exceeds 64 MiB limit")
        return self.f.write(data)
    def tell(self):return self.f.tell()
    def flush(self):return self.f.flush()
    def seek(self,*args):return self.f.seek(*args)


def publish_new(temp,target,cancel):
    stopped(cancel)
    try:os.link(temp,target)
    except FileExistsError:raise
    except OSError:
        # Some filesystems (e.g. FAT) lack hard links. Copy verified bytes using
        # exclusive creation and remove only our own partial output on failure.
        created=None
        try:
            with target.open("xb") as out:
                info=os.fstat(out.fileno());created=(info.st_dev,info.st_ino)
                with temp.open("rb") as src:
                    while True:
                        stopped(cancel)
                        block=src.read(1024*1024)
                        if not block:break
                        out.write(block)
        except BaseException:
            if created is not None:
                try:
                    current=target.lstat()
                    if created[1] and (current.st_dev,current.st_ino)==created and not reparse(current):target.unlink()
                except OSError:pass
            raise


def export(plan,target,cancel=lambda:False):
    stopped(cancel)
    target=Path(target).absolute()
    if target.suffix.lower()!=".pdf":raise PDFError("output must use .pdf extension")
    if target.exists() or target.is_symlink():raise FileExistsError("output already exists")
    if not 1<=len(plan.mapping)<=MAX_PAGES:raise PDFError("invalid output page count")
    PdfReader,PdfWriter,*_=dependency()
    writer=PdfWriter()
    try:
        for part,page in plan.mapping:
            stopped(cancel)
            p=plan.readers[part-1].pages[page-1]
            # New catalog and page tree, no document metadata/outlines/names.
            # Only standard visual page properties retained; annotations always excluded.
            excluded=[str(key) for key in p.keys() if str(key) not in VISUAL_KEYS]
            writer.add_page(p,excluded_keys=excluded+["/Annots","/AA","/A"])
    except (PDFError,Cancelled):raise
    except Exception as exc:raise PDFError("unable to copy static page structure") from exc
    temp=None;temp_identity=None
    try:
        with tempfile.NamedTemporaryFile(mode="w+b",prefix=".paperarrange-",suffix=".pdf",dir=target.parent,delete=False) as f:
            temp=Path(f.name)
            created=os.fstat(f.fileno());temp_identity=(created.st_dev,created.st_ino)
            try:writer.write(BoundedWriter(f,cancel))
            except (PDFError,Cancelled):raise
            except Exception as exc:raise PDFError("PDF writing failed") from exc
            f.flush();os.fsync(f.fileno())
        stopped(cancel)
        # Reopen freshly written data, validate reachable graph and page count
        # before making a new file visible to the user.
        try:
            with temp.open("rb") as f:
                result=PdfReader(f,strict=True);audit_graph(result,cancel)
                if len(result.pages)!=plan.output_pages:raise PDFError("output page count verification failed")
        except (PDFError,Cancelled):raise
        except Exception as exc:raise PDFError("output structure verification failed") from exc
        publish_new(temp,target,cancel)
    finally:
        if temp is not None and temp_identity is not None and temp_identity[1]:
            # The output-parent directory can be shared. Do not remove a
            # different file that has appeared at our temporary pathname.
            try:
                current=temp.lstat()
                if (current.st_dev,current.st_ino)==temp_identity and not reparse(current):
                    temp.unlink()
            except OSError:pass
    return plan.output_pages
