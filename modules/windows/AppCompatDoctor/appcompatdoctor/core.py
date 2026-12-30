"""Static bounded PE metadata reader. Never loads or executes Windows images."""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import stat
import struct
import re


MAX_FILE=512*1024*1024
MAX_IMPORTS=2048
MACHINES={0x14c:"x86",0x8664:"x64",0xaa64:"ARM64",0x1c4:"ARM Thumb-2",0x1c0:"ARM",0x200:"IA64",0xa641:"ARM64EC",0xa64e:"ARM64X"}
SUBSYSTEMS={0:"unknown",1:"native",2:"Windows GUI",3:"Windows console",7:"POSIX console",9:"Windows CE GUI",10:"EFI application",11:"EFI boot driver",12:"EFI runtime driver",13:"EFI ROM",14:"Xbox",16:"Windows boot application"}
SYSTEM_HINTS={"kernel32.dll","kernelbase.dll","ntdll.dll","user32.dll","gdi32.dll","gdi32full.dll","advapi32.dll","ole32.dll",
              "oleaut32.dll","combase.dll","shell32.dll","shlwapi.dll","comdlg32.dll","ws2_32.dll","winhttp.dll","wininet.dll",
              "bcrypt.dll","crypt32.dll","secur32.dll","rpcrt4.dll","version.dll","imm32.dll","setupapi.dll","cfgmgr32.dll",
              "dwmapi.dll","uxtheme.dll","msvcrt.dll","ucrtbase.dll","psapi.dll","winmm.dll","normaliz.dll","iphlpapi.dll"}


class PEError(ValueError):pass
class Cancelled(Exception):pass


def reparse(s):return stat.S_ISLNK(s.st_mode) or bool(getattr(s,"st_file_attributes",0)&0x400)


class Reader:
    def __init__(self,file,size):self.file=file;self.size=size
    def read(self,offset,n):
        if type(offset) is not int or type(n) is not int or offset<0 or n<0 or offset+n>self.size or n>65536:
            raise PEError("out-of-bounds or excessive PE read")
        self.file.seek(offset);data=self.file.read(n)
        if len(data)!=n:raise PEError("truncated PE data")
        return data


@dataclass(frozen=True)
class Section:
    virtual_size:int
    address:int
    raw_size:int
    raw_pointer:int


class Image:
    def __init__(self,reader):
        self.r=reader;self.warnings=[]
        dos=reader.read(0,64)
        if dos[:2]!=b"MZ":raise PEError("not a DOS MZ image")
        pe=struct.unpack_from("<I",dos,0x3c)[0]
        if pe<64 or pe>reader.size-24:raise PEError("invalid PE offset")
        hdr=reader.read(pe,24)
        if hdr[:4]!=b"PE\0\0":raise PEError("missing PE signature")
        self.machine,nsections,_,_,_,opt_size,self.characteristics=struct.unpack_from("<HHIIIHH",hdr,4)
        if not 1<=nsections<=96:raise PEError("section count outside supported 1..96")
        if not 96<=opt_size<=4096:raise PEError("optional header size outside supported range")
        opt=reader.read(pe+24,opt_size)
        self.magic=struct.unpack_from("<H",opt)[0]
        if self.magic==0x10b:
            base_offset=28;fmt="<I";count_offset=92;dir_offset=96;self.bits=32
        elif self.magic==0x20b:
            base_offset=24;fmt="<Q";count_offset=108;dir_offset=112;self.bits=64
        else:raise PEError("unsupported optional header magic (expected PE32/PE32+)")
        if opt_size<dir_offset:raise PEError("truncated optional header")
        self.image_base=struct.unpack_from(fmt,opt,base_offset)[0]
        self.subsystem=struct.unpack_from("<H",opt,68)[0]
        self.headers=struct.unpack_from("<I",opt,60)[0]
        if self.headers==0 or self.headers>reader.size:
            self.warnings.append("SizeOfHeaders invalid; header RVA mapping disabled");self.headers=0
        count=struct.unpack_from("<I",opt,count_offset)[0]
        available=(opt_size-dir_offset)//8
        self.directories_declared=count
        self.directory_complete=count<=available
        if not self.directory_complete:self.warnings.append("data directory count exceeds available optional header")
        self.directories=[struct.unpack_from("<II",opt,dir_offset+8*i) for i in range(min(count,available,16))]
        self.sections=[]
        section_offset=pe+24+opt_size
        for i in range(nsections):
            vsize,addr,rawsize,rawptr=struct.unpack_from("<IIII",reader.read(section_offset+40*i,40),8)
            self.sections.append(Section(vsize,addr,rawsize,rawptr))
        if (self.machine in (0x8664,0xaa64,0xa641,0xa64e) and self.bits!=64) or (self.machine==0x14c and self.bits!=32):
            self.warnings.append("machine and optional-header bitness differ")
        self.metadata={"machine_code":f"0x{self.machine:04x}","architecture":MACHINES.get(self.machine,"unknown"),
                       "pe_type":"PE32+" if self.bits==64 else "PE32","bits":self.bits,
                       "subsystem_code":self.subsystem,"subsystem":SUBSYSTEMS.get(self.subsystem,"unknown"),
                       "dll_flag":bool(self.characteristics&0x2000),"executable_image_flag":bool(self.characteristics&2),
                       "sections":nsections,"file_bytes":reader.size}

    def rva_span(self,rva):
        if type(rva) is not int or not 0<=rva<=0xffffffff:raise PEError("invalid RVA")
        hits=[]
        if rva<self.headers:
            hits.append((rva,min(self.headers-rva,self.r.size-rva)))
        for s in self.sections:
            relative=rva-s.address
            if 0<=relative<max(s.virtual_size,s.raw_size):
                # Multiple virtual sections overlapping an RVA are ambiguous,
                # even if some of them have no raw backing.
                if relative>=s.raw_size or s.raw_pointer==0:
                    hits.append(None)
                else:
                    offset=s.raw_pointer+relative
                    hits.append((offset,min(s.raw_size-relative,self.r.size-offset)))
        if len(hits)!=1 or hits[0] is None:raise PEError("RVA missing, unbacked or ambiguously mapped")
        offset,available=hits[0]
        if available<=0:raise PEError("RVA has no file backing")
        return offset,available

    def rva_read(self,rva,n):
        offset,available=self.rva_span(rva)
        if n>available:raise PEError("RVA read crosses backing region")
        return self.r.read(offset,n)

    def dll_name(self,rva):
        offset,available=self.rva_span(rva)
        raw=self.r.read(offset,min(513,available))
        idx=raw.find(b"\0")
        if idx<1 or idx>512:raise PEError("DLL name missing terminator or too long")
        try:name=raw[:idx].decode("ascii")
        except UnicodeError as exc:raise PEError("DLL name is not ASCII") from exc
        # Treat import names as filename candidates only; never join arbitrary paths.
        if not 1<=len(name)<=255 or name in (".","..") or any(ord(c)<32 or ord(c)>126 or c in '\\/:*?"<>|' for c in name):
            raise PEError("DLL import name is not a safe basename")
        return name

    def read_directory(self,index,delay=False,cancel=lambda:False):
        label="delay" if delay else "normal"
        if index>=len(self.directories):
            if index<self.directories_declared:return [],False,[f"{label}: directory entry truncated"]
            return [],True,[]
        rva,size=self.directories[index]
        if not rva and not size:return [],True,[]
        if not rva or not size:return [],False,[f"{label}: inconsistent directory RVA/size"]
        width=32 if delay else 20
        if size<width:return [],False,[f"{label}: import directory too short"]
        rows=[];problems=[];terminated=False
        for i in range(min(size//width,MAX_IMPORTS)):
            if cancel():raise Cancelled("inspection cancelled")
            try:
                fields=struct.unpack("<"+"I"*(width//4),self.rva_read(rva+i*width,width))
                if not any(fields):terminated=True;break
                name_rva=fields[1] if delay else fields[3]
                if delay:
                    attributes=fields[0]
                    if attributes&~1:raise PEError("unsupported delay import descriptor attributes")
                    if not attributes&1:
                        name_rva-=self.image_base
                if not name_rva:raise PEError("missing DLL name RVA")
                name=self.dll_name(name_rva)
                rows.append({"name":name,"kind":label})
            except PEError as exc:
                problems.append(f"{label} descriptor {i+1}: {exc}")
                # Name error cannot prevent next bounded descriptor inspection.
        if not terminated:problems.append(f"{label}: null terminator not observed within directory/descriptor limit")
        return rows,terminated and not problems,problems


def open_image(path):
    p=Path(path).absolute();before=p.lstat()
    if reparse(before) or not stat.S_ISREG(before.st_mode):raise PEError("select a real regular file, not a symlink/junction")
    if before.st_size<64 or before.st_size>MAX_FILE:raise PEError("file size outside supported range (64 bytes..512 MiB)")
    fd=os.open(p,os.O_RDONLY|getattr(os,"O_BINARY",0)|getattr(os,"O_NOFOLLOW",0)|getattr(os,"O_NONBLOCK",0))
    f=os.fdopen(fd,"rb")
    try:
        s=os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or (s.st_dev,s.st_ino,s.st_size)!=(before.st_dev,before.st_ino,before.st_size):
            raise PEError("file identity/size changed while opening")
        return f,Image(Reader(f,s.st_size)),s
    except BaseException:f.close();raise


def inspect_pe(path,*,imports=True,cancel=lambda:False):
    if cancel():raise Cancelled("inspection cancelled")
    f,image,before=open_image(path)
    try:
        report=dict(image.metadata)
        if imports:
            a,ok_a,issues_a=image.read_directory(1,cancel=cancel)
            b,ok_b,issues_b=image.read_directory(13,delay=True,cancel=cancel)
            report["imports"]=a+b
            report["import_coverage_complete"]=ok_a and ok_b and image.directory_complete
            report["warnings"]=image.warnings+issues_a+issues_b
        else:
            report["imports"]=[];report["import_coverage_complete"]=False;report["warnings"]=image.warnings
        after=os.fstat(f.fileno())
        if (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):
            raise PEError("file changed during inspection")
        return report
    finally:f.close()


def local_folder(path,max_entries=20_000,cancel=lambda:False):
    root=Path(path).absolute();s=root.lstat()
    if reparse(s) or not stat.S_ISDIR(s.st_mode):raise PEError("target must be a real directory, not symlink/junction")
    files={};skipped=0;complete=True;count=0
    with os.scandir(root) as entries:
        for entry in entries:
            if cancel():raise Cancelled("inspection cancelled")
            count+=1
            if count>max_entries:complete=False;break
            try:st=entry.stat(follow_symlinks=False)
            except OSError:skipped+=1;complete=False;continue
            if reparse(st):skipped+=1;continue
            if stat.S_ISREG(st.st_mode):
                files.setdefault(entry.name.casefold(),[]).append(root/entry.name)
    return files,complete,skipped


def classify(name,files,complete,source,cancel=lambda:False):
    lower=name.casefold()
    rows=files.get(lower,[])
    result={"local_candidates":len(rows),"candidate_architecture":None}
    if lower.startswith(("api-ms-win-","ext-ms-win-")):
        result["status"]="api_set_unknown";return result
    if len(rows)>1:result["status"]="local_ambiguous";return result
    if not rows:
        result["status"]="system_candidate_unknown" if lower in SYSTEM_HINTS else ("not_in_selected_folder" if complete else "folder_scan_incomplete")
        return result
    try:local=inspect_pe(rows[0],imports=False,cancel=cancel)
    except (OSError,PEError):result["status"]="local_unreadable_or_not_pe";return result
    result["candidate_architecture"]=local["architecture"]
    if not local["dll_flag"]:
        result["status"]="local_pe_not_dll"
    elif source["machine_code"]==local["machine_code"]:
        result["status"]="local_machine_match"
    elif source["architecture"] in ("unknown","ARM64EC","ARM64X") or local["architecture"] in ("unknown","ARM64EC","ARM64X"):
        result["status"]="local_architecture_unknown"
    else:result["status"]="local_machine_mismatch"
    return result


def diagnose(executable,target=None,*,cancel=lambda:False):
    source=inspect_pe(executable,cancel=cancel)
    report={"schema":1,"kind":"pe_static_compatibility","source_name":Path(executable).name,
            "metadata":{k:v for k,v in source.items() if k not in ("imports","warnings","import_coverage_complete")},
            "imports_complete":source["import_coverage_complete"],"warnings":source["warnings"],"dependencies":[],
            "target_selected":target is not None,"target_scan_complete":None,"target_skipped_entries":None,
            "notes":["Static PE parsing only; no code execution, loading, injection, download or modification.",
                     "Only direct normal and delay imports observed; no dynamic LoadLibrary, symbols, recursive graph, manifests, activation context or runtime search order.",
                     "API-set contracts, KnownDLLs/system candidates, SxS, PATH and redirections are unresolved. Missing from selected folder is NOT proof the OS cannot resolve a dependency.",
                     "Matching local machine type is not proof of loadability or compatible exports. ARM64EC/ARM64X mixed architectures are unknown when different.",
                     "Target folder is nonrecursive; symlinks/reparse points excluded. Read only trusted stable selected files/folder."] }
    files={};complete=False
    if target is not None:
        files,complete,skipped=local_folder(target,cancel=cancel)
        report["target_scan_complete"]=complete;report["target_skipped_entries"]=skipped
    # Merge repeated names and normal/delay kinds, but keep both import kinds.
    grouped={}
    for entry in source["imports"]:
        if cancel():raise Cancelled("inspection cancelled")
        name=entry["name"]
        g=grouped.setdefault(name.casefold(),{"name":name,"kinds":[]})
        if entry["kind"] not in g["kinds"]:g["kinds"].append(entry["kind"])
    for item in grouped.values():
        if target is None:item.update(status="folder_not_selected",local_candidates=None,candidate_architecture=None)
        else:item.update(classify(item["name"],files,complete,source,cancel))
        report["dependencies"].append(item)
    return report


def write_report(data,path):
    with Path(path).open("x",encoding="utf-8") as f:json.dump(data,f,indent=2,ensure_ascii=False);f.write("\n")


def describe(report):
    m=report["metadata"]
    lines=[f'{report["source_name"]}: {m["architecture"]} / {m["pe_type"]} / {m["subsystem"]}',
           f'{len(report["dependencies"])} DLL names • import coverage {"complete" if report["imports_complete"] else "INCOMPLETE"}']
    for d in report["dependencies"][:100]:
        lines.append(f'{d["name"]} [{", ".join(d["kinds"])}] — {d["status"]}'+(f' ({d["candidate_architecture"]})' if d["candidate_architecture"] else ""))
    lines.extend("WARNING: "+s for s in report["warnings"][:50])
    lines.append("Static candidates only. Runtime dependency resolution unknown.")
    return "\n".join(lines)
