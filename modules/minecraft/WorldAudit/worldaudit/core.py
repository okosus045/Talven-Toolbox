"""Bounded Anvil header audit. Never decompresses chunks or modifies worlds."""
from __future__ import annotations

from dataclasses import dataclass,asdict,field
from pathlib import Path
import errno
import json
import os
import re
import stat
import struct
import unicodedata
from typing import Callable

SECTOR=4096
HEADER=8192
REGION_NAME=re.compile(r'^r\.(-?\d{1,12})\.(-?\d{1,12})\.mca$')
DIM_NAME=re.compile(r'^DIM-?\d{1,8}$')
REGION_DIRS=('region','entities','poi')
MAX_ISSUE_EXAMPLES=2000
MAX_DIRECTORIES=4096
MAX_ENTRIES=100_000
MAX_DEPTH=12


@dataclass(frozen=True)
class Issue:
    severity:str
    code:str
    file:str
    chunk_x:int|None=None
    chunk_z:int|None=None
    numbers:tuple[int,...]=()


@dataclass
class RegionResult:
    issues:list[Issue]=field(default_factory=list)
    chunks:int=0
    bytes_read:int=0
    skipped:bool=False


@dataclass
class AuditReport:
    complete:bool=True
    lock_state:str='unknown'
    regions_seen:int=0
    regions_checked:int=0
    regions_skipped:int=0
    chunks_allocated:int=0
    bytes_read:int=0
    issue_counts:dict[str,int]=field(default_factory=dict)
    severity_counts:dict[str,int]=field(default_factory=dict)
    issues:list[Issue]=field(default_factory=list)

    def add(self,issue:Issue)->None:
        self.issue_counts[issue.code]=self.issue_counts.get(issue.code,0)+1
        self.severity_counts[issue.severity]=self.severity_counts.get(issue.severity,0)+1
        if len(self.issues)<MAX_ISSUE_EXAMPLES:self.issues.append(issue)

    def to_json(self)->str:
        return json.dumps({'schema':1,**asdict(self),'issue_examples_truncated':sum(self.issue_counts.values())>len(self.issues)},indent=2,ensure_ascii=False)


class Cancelled(Exception):pass


def checkpoint(cancelled:Callable[[],bool])->None:
    if cancelled():raise Cancelled()


def is_link(info:os.stat_result)->bool:
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info,'st_file_attributes',0)&0x400)


def _regular_open(path:Path):
    info=path.lstat()
    if is_link(info) or not stat.S_ISREG(info.st_mode):raise OSError('Not a regular non-linked file')
    fd=os.open(path,os.O_RDONLY|getattr(os,'O_BINARY',0)|getattr(os,'O_NOFOLLOW',0))
    try:
        actual=os.fstat(fd)
        if not stat.S_ISREG(actual.st_mode) or (info.st_dev,info.st_ino)!=(actual.st_dev,actual.st_ino):raise OSError('File identity changed')
        return os.fdopen(fd,'rb',buffering=0),actual
    except BaseException:os.close(fd);raise


def _stat_key(value:os.stat_result)->tuple:
    return (value.st_dev,value.st_ino,value.st_size,value.st_mtime_ns,value.st_ctime_ns)


def _windows_lock_probe(fd:int)->str:
    import ctypes as C
    from ctypes import wintypes as W
    import msvcrt
    class OVERLAPPED(C.Structure):
        _fields_=[('Internal',C.c_size_t),('InternalHigh',C.c_size_t),('Offset',W.DWORD),('OffsetHigh',W.DWORD),('hEvent',W.HANDLE)]
    api=C.WinDLL('kernel32',use_last_error=True)
    api.LockFileEx.argtypes=[W.HANDLE,W.DWORD,W.DWORD,W.DWORD,W.DWORD,C.POINTER(OVERLAPPED)];api.LockFileEx.restype=W.BOOL
    api.UnlockFileEx.argtypes=[W.HANDLE,W.DWORD,W.DWORD,W.DWORD,C.POINTER(OVERLAPPED)];api.UnlockFileEx.restype=W.BOOL
    handle=W.HANDLE(msvcrt.get_osfhandle(fd));overlap=OVERLAPPED()
    # Shared, nonblocking check only; no exclusive lock or data write.
    if not api.LockFileEx(handle,1,0,1,0,C.byref(overlap)):
        return 'active' if C.get_last_error() in (32,33,997) else 'unknown'
    if not api.UnlockFileEx(handle,0,1,0,C.byref(overlap)):return 'unknown'
    return 'not_observed'


def probe_world_lock(world:Path)->str:
    path=world/'session.lock'
    try:handle,_=_regular_open(path)
    except FileNotFoundError:return 'absent'
    except OSError:return 'unknown'
    with handle:
        if os.name=='nt':
            try:return _windows_lock_probe(handle.fileno())
            except (OSError,ValueError,AttributeError):return 'unknown'
        try:
            import fcntl
            fcntl.lockf(handle.fileno(),fcntl.LOCK_SH|fcntl.LOCK_NB,1,0,os.SEEK_SET)
            fcntl.lockf(handle.fileno(),fcntl.LOCK_UN,1,0,os.SEEK_SET)
            return 'not_observed'
        except OSError as exc:return 'active' if exc.errno in (errno.EAGAIN,errno.EACCES) else 'unknown'
        except ImportError:return 'unknown'


def chunk_position(rx:int,rz:int,slot:int)->tuple[int,int]:return rx*32+(slot%32),rz*32+(slot//32)


def _external_status(region:Path,cx:int,cz:int)->str:
    path=region.parent/f'c.{cx}.{cz}.mcc'
    try:info=path.lstat()
    except FileNotFoundError:return 'missing'
    except OSError:return 'unknown'
    if is_link(info) or not stat.S_ISREG(info.st_mode):return 'unknown'
    return 'empty' if info.st_size<=0 else 'present'


def audit_region(path:Path,label:str,rx:int,rz:int,cancelled:Callable[[],bool]=lambda:False)->RegionResult:
    result=RegionResult()
    def issue(severity,code,slot=None,numbers=()):
        cx,cz=chunk_position(rx,rz,slot) if slot is not None else (None,None)
        result.issues.append(Issue(severity,code,label,cx,cz,tuple(numbers)))
    try:handle,before=_regular_open(path)
    except OSError:
        issue('warning','region_inaccessible_or_link');result.skipped=True;return result
    try:
        with handle:
            checkpoint(cancelled)
            size=before.st_size
            header=handle.read(HEADER);result.bytes_read+=len(header)
            if size<HEADER or len(header)<HEADER:issue('error','region_header_truncated',numbers=(size,))
            else:
                if size%SECTOR:issue('warning','region_partial_trailing_sector',numbers=(size,))
                sector_count=size//SECTOR
                entries=[]
                for slot in range(1024):
                    if slot%64==0:checkpoint(cancelled)
                    entry=int.from_bytes(header[slot*4:slot*4+4],'big');offset=entry>>8;count=entry&255
                    if not offset and not count:continue
                    result.chunks+=1
                    if not offset or not count:issue('error','invalid_location_entry',slot,(offset,count));continue
                    if offset<2:issue('error','overlaps_header',slot,(offset,count));continue
                    if offset+count>sector_count:issue('error','sector_out_of_bounds',slot,(offset,count,sector_count));continue
                    entries.append((offset,offset+count,slot))
                # Sweep in offset order. Report each conflicting allocation with one prior
                # overlapping chunk; this avoids quadratic memory/output on corrupt files.
                furthest_end=0;furthest_slot=None
                for start,end,slot in sorted(entries):
                    if start<furthest_end and furthest_slot is not None:
                        other_x,other_z=chunk_position(rx,rz,furthest_slot)
                        issue('error','sector_overlap',slot,(other_x,other_z,start,end))
                    if end>furthest_end:furthest_end=end;furthest_slot=slot
                for entry_index,(offset,end,slot) in enumerate(entries):
                    if entry_index%32==0:checkpoint(cancelled)
                    handle.seek(offset*SECTOR);data=handle.read(5);result.bytes_read+=len(data)
                    if len(data)<5:issue('error','chunk_header_truncated',slot,(len(data),));continue
                    length=struct.unpack('>i',data[:4])[0];raw_type=data[4]
                    max_length=(end-offset)*SECTOR-4
                    if length<1:issue('error','invalid_chunk_length',slot,(length,));continue
                    if length>max_length or offset*SECTOR+4+length>size:issue('error','chunk_length_exceeds_allocation',slot,(length,max_length));continue
                    external=bool(raw_type & 128);compression=raw_type&127
                    if compression not in (1,2,3,4,127):issue('warning','unknown_compression_type',slot,(compression,))
                    if external:
                        if length!=1:issue('warning','nonstandard_external_stub_length',slot,(length,))
                        cx,cz=chunk_position(rx,rz,slot);status=_external_status(path,cx,cz)
                        if status=='missing':issue('error','external_chunk_missing',slot)
                        elif status=='empty':issue('error','external_chunk_empty',slot)
                        elif status=='unknown':issue('warning','external_chunk_unverified',slot)
            after=os.fstat(handle.fileno())
            try:current=path.lstat()
            except OSError:current=None
            if current is None or is_link(current) or _stat_key(before)!=_stat_key(after) or _stat_key(before)!=_stat_key(current):
                result.issues.clear();result.chunks=0;result.skipped=True;issue('warning','region_changed_during_audit')
    except OSError:
        result.issues.clear();result.chunks=0;result.skipped=True;issue('warning','region_inaccessible_or_link')
    return result


def _safe_directory(path:Path,root:Path)->bool:
    try:
        info=path.lstat()
        return not is_link(info) and stat.S_ISDIR(info.st_mode) and path.resolve().is_relative_to(root)
    except (OSError,RuntimeError):return False


def _relative(path:Path,root:Path)->str:
    return ''.join(c if not unicodedata.category(c).startswith('C') else '?' for c in path.relative_to(root).as_posix())


def audit_world(world:Path|str,max_regions:int=512,cancelled:Callable[[],bool]=lambda:False,progress:Callable[[str,int,int],None]=lambda *a:None,lock_probe:Callable[[Path],str]=probe_world_lock)->AuditReport:
    if not 1<=max_regions<=10000:raise ValueError('max_regions must be 1–10000')
    path=Path(world).expanduser().absolute()
    report=AuditReport()
    try:root=path.resolve(strict=True)
    except (OSError,RuntimeError):report.complete=False;report.add(Issue('warning','world_inaccessible_or_link','.'));return report
    if not _safe_directory(path,root):report.complete=False;report.add(Issue('warning','world_inaccessible_or_link','.'));return report
    def check_lock(initial=False)->bool:
        state=lock_probe(root)
        if initial:report.lock_state=state
        if state in ('active','unknown'):
            report.lock_state=state;report.complete=False;report.add(Issue('warning','active_world_skipped' if state=='active' else 'world_lock_unverified','.'));return False
        return True
    checkpoint(cancelled)
    if not check_lock(True):return report
    meta=root/'level.dat'
    try:
        handle,info=_regular_open(meta)
        with handle:
            raw=handle.read(10);report.bytes_read+=len(raw)
            if info.st_size<10 or len(raw)<10:report.add(Issue('error','level_dat_truncated','level.dat'))
            elif raw[:2]!=b'\x1f\x8b':report.add(Issue('warning','level_dat_not_gzip','level.dat'))
            after=os.fstat(handle.fileno())
            if _stat_key(info)!=_stat_key(after):report.complete=False;report.add(Issue('warning','level_dat_changed','level.dat'))
    except FileNotFoundError:
        report.add(Issue('warning','level_dat_missing','level.dat'))
    except OSError:report.complete=False;report.add(Issue('warning','level_dat_inaccessible','level.dat'))
    entry_budget=MAX_ENTRIES;directories=0
    region_paths=[];region_dirs_seen=set();region_limit=False
    def scan(directory:Path):
        nonlocal entry_budget
        if not _safe_directory(directory,root):return []
        values=[]
        try:
            with os.scandir(directory) as entries:
                for e in entries:
                    if entry_budget<=0:
                        report.complete=False;break
                    entry_budget-=1;values.append(Path(e.path))
        except OSError:report.complete=False;report.add(Issue('warning','directory_inaccessible',_relative(directory,root)))
        return sorted(values,key=lambda x:x.name)
    def region_folder(directory:Path):
        nonlocal region_limit
        if not _safe_directory(directory,root):
            try:directory.lstat()
            except FileNotFoundError:return
            except OSError:pass
            report.complete=False;report.add(Issue('warning','directory_inaccessible',_relative(directory,root)));return
        region_dirs_seen.add(directory)
        for f in scan(directory):
            checkpoint(cancelled)
            if not f.name.lower().endswith('.mca'):continue
            report.regions_seen+=1
            match=REGION_NAME.fullmatch(f.name)
            if not match:report.add(Issue('warning','unexpected_region_filename',_relative(f,root)));report.complete=False;continue
            if len(region_paths)>=max_regions:region_limit=True;continue
            region_paths.append((f,int(match.group(1)),int(match.group(2))))
    def dimension(directory:Path):
        for name in REGION_DIRS:region_folder(directory/name)
    dimension(root)
    if root/'region' not in region_dirs_seen:report.add(Issue('warning','overworld_region_missing','region'))
    for child in scan(root):
        if DIM_NAME.fullmatch(child.name):
            if _safe_directory(child,root):dimension(child)
            else:report.complete=False;report.add(Issue('warning','directory_inaccessible',_relative(child,root)))
    custom=root/'dimensions'
    if _safe_directory(custom,root):
        stack=[(custom,0)]
        while stack:
            checkpoint(cancelled)
            directory,depth=stack.pop();directories+=1
            if directories>MAX_DIRECTORIES or depth>MAX_DEPTH:
                report.complete=False;report.add(Issue('warning','directory_limit_reached','dimensions'));break
            for child in scan(directory):
                if child.name in REGION_DIRS:region_folder(child)
                elif _safe_directory(child,root):stack.append((child,depth+1))
                else:
                    try:linked=is_link(child.lstat())
                    except OSError:linked=True
                    if linked:report.complete=False;report.add(Issue('warning','directory_inaccessible',_relative(child,root)))
    elif custom.exists() or custom.is_symlink():report.complete=False;report.add(Issue('warning','directory_inaccessible','dimensions'))
    if entry_budget<=0:report.complete=False;report.add(Issue('warning','directory_entry_limit_reached','.'))
    if region_limit:report.complete=False;report.add(Issue('warning','region_limit_reached','.',numbers=(max_regions,)))
    if not region_dirs_seen:report.add(Issue('warning','no_region_directories','.'))
    stopped=False
    for index,(file,rx,rz) in enumerate(region_paths):
        checkpoint(cancelled)
        if not check_lock():stopped=True;break
        relative=_relative(file,root);progress(relative,index+1,len(region_paths))
        try:
            if not file.resolve().is_relative_to(root):raise OSError('Escaped root')
            result=audit_region(file,relative,rx,rz,cancelled)
        except (OSError,RuntimeError):result=RegionResult([Issue('warning','region_inaccessible_or_link',relative)],skipped=True)
        report.bytes_read+=result.bytes_read;report.chunks_allocated+=result.chunks
        if result.skipped:report.regions_skipped+=1;report.complete=False
        else:report.regions_checked+=1
        for issue in result.issues:report.add(issue)
    if not stopped:check_lock()
    return report
