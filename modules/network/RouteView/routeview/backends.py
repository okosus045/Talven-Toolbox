"""Read-only, bounded host routing-table readers."""
from __future__ import annotations
import json,os,platform,subprocess,tempfile,time,threading,ipaddress,struct
from pathlib import Path
from .core import *

class ProbeError(Exception):
    def __init__(self,code):self.code=code;super().__init__(code)
def run_fixed(args,cancel=None,timeout=10):
    cancel=cancel or threading.Event()
    if cancel.is_set():raise Cancelled()
    with tempfile.TemporaryFile() as output,tempfile.TemporaryFile() as error:
        try:proc=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=output,stderr=error,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        except PermissionError as e:raise ProbeError('permission_denied') from e
        except OSError as e:raise ProbeError('backend_unavailable') from e
        end=time.monotonic()+timeout
        try:
            while proc.poll() is None:
                if cancel.is_set():raise Cancelled()
                if time.monotonic()>=end:raise ProbeError('command_timeout')
                if os.fstat(output.fileno()).st_size>MAX_INPUT or os.fstat(error.fileno()).st_size>MAX_INPUT:raise ProbeError('output_limit')
                cancel.wait(.05)
            output.seek(0);error.seek(0);raw=output.read(MAX_INPUT+1);err=error.read(MAX_INPUT+1)
            if len(raw)>MAX_INPUT or len(err)>MAX_INPUT:raise ProbeError('output_limit')
            if proc.returncode:
                raise ProbeError('permission_denied' if b'permission denied' in err.lower() or b'access is denied' in err.lower() or b'operation not permitted' in err.lower() else 'command_failed')
            if cancel.is_set():raise Cancelled()
            return raw
        finally:
            if proc.poll() is None:proc.kill();proc.wait()
def json_raw(raw):
    try:return json.loads(raw.decode('utf-8-sig'))
    except (UnicodeError,ValueError,RecursionError) as e:raise ProbeError('parse_error') from e
def parse_ip(raw,family):
    data=json_raw(raw)
    if not isinstance(data,list):raise ProbeError('parse_error')
    rows=[];bad=0;limit=False
    for d in data:
        if len(rows)>=MAX_ROUTES:limit=True;break
        try:
            if not isinstance(d,dict):raise ValueError()
            dest=d.get('dst','default');metric=d.get('metric');table=d.get('table','main');kind=d.get('type','unicast')
            if 'nexthops' in d:
                hops=d['nexthops']
                if not isinstance(hops,list) or not hops:raise ValueError()
                for hop in hops:
                    if len(rows)>=MAX_ROUTES:limit=True;break
                    try:
                        rows.append(normalize(dest,hop.get('gateway'),hop.get('dev'),metric,table,kind,hop.get('weight'),family=family))
                    except (ValueError,TypeError,AttributeError):bad+=1
            else:
                rows.append(normalize(dest,d.get('gateway'),d.get('dev'),metric,table,kind,family=family))
        except (ValueError,TypeError,AttributeError):bad+=1
    return rows,bad,limit
def parse_proc(raw):
    try:lines=raw.decode('ascii').splitlines()
    except UnicodeError as e:raise ProbeError('parse_error') from e
    if not lines or not lines[0].startswith('Iface'):raise ProbeError('parse_error')
    rows=[];bad=0;limit=False
    def from_hex(s):
        if len(s)!=8:raise ValueError()
        return str(ipaddress.IPv4Address(struct.pack('<I',int(s,16))))
    for line in lines[1:]:
        if not line.strip():continue
        if len(rows)>=MAX_ROUTES:limit=True;break
        try:
            parts=line.split()
            if len(parts)<11:raise ValueError()
            iface,dest,gw,flags,_,__,metric,mask,*rest=parts
            # Kernel /proc table exposes IPv4 entries; flags/status are not route preference evidence.
            int(flags,16)
            rows.append(normalize(from_hex(dest)+'/'+from_hex(mask),from_hex(gw),iface,metric,'main',None,family=4))
        except (ValueError,TypeError,struct.error):bad+=1
    return rows,bad,limit
def parse_windows(raw):
    data=json_raw(raw)
    if isinstance(data,dict):data=[data]
    if not isinstance(data,list):raise ProbeError('parse_error')
    rows=[];bad=0;limit=False
    for d in data:
        if len(rows)>=MAX_ROUTES:limit=True;break
        try:
            if not isinstance(d,dict):raise ValueError()
            iface=d.get('InterfaceAlias')
            if iface in ('',None):iface=d.get('InterfaceIndex')
            rows.append(normalize(d['DestinationPrefix'],d.get('NextHop'),iface,d.get('RouteMetric'),None,None,interface_metric=d.get('InterfaceMetric')))
        except (ValueError,TypeError,KeyError):bad+=1
    return rows,bad,limit
def linux_ip_path():
    for path in ('/usr/sbin/ip','/sbin/ip','/usr/bin/ip','/bin/ip'):
        if os.path.isfile(path) and os.access(path,os.X_OK):return path
def windows_ps():
    # Windows system API avoids taking the executable from PATH or arbitrary user input.
    import ctypes
    buf=ctypes.create_unicode_buffer(32768)
    size=ctypes.windll.kernel32.GetSystemDirectoryW(buf,len(buf))
    if not 0<size<len(buf):raise ProbeError('backend_unavailable')
    p=Path(buf.value)/'WindowsPowerShell'/'v1.0'/'powershell.exe'
    if not p.is_file():raise ProbeError('backend_unavailable')
    return str(p)
PS_SCRIPT=r"""$ErrorActionPreference='Stop'; [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false); try { $a=@(NetTCPIP\Get-NetRoute -PolicyStore ActiveStore | Select-Object DestinationPrefix,NextHop,InterfaceAlias,InterfaceIndex,RouteMetric,InterfaceMetric); ConvertTo-Json -InputObject $a -Compress -Depth 3 } catch { if ($_.Exception -is [System.UnauthorizedAccessException]) {[Console]::Error.WriteLine('Permission denied')} else {[Console]::Error.WriteLine('Query failed')}; exit 1 }"""
# No additional shell commands, input interpolation or remote sessions.

def capture(cancel=None,system=None):
    cancel=cancel or threading.Event();system=system or platform.system();rows=[];notes=[];coverage=[];backend='unsupported'
    def finish(status=None):return snapshot(backend,rows,coverage,status or ('partial' if notes else 'complete'),tuple(dict.fromkeys(notes)))
    try:
        if cancel.is_set():raise Cancelled()
        if system=='Linux':
            ip=linux_ip_path()
            if ip:
                backend='linux-ip'
                for family in (4,6):
                    try:
                        parsed,bad,limited=parse_ip(run_fixed([ip,'-j',f'-{family}','route','show','table','all'],cancel),family)
                        coverage.append(f'IPv{family}')
                        room=MAX_ROUTES-len(rows);rows.extend(parsed[:room])
                        if bad:notes.append('malformed_rows')
                        if limited or len(parsed)>room:notes.append('route_limit')
                    except ProbeError as e:notes.extend((f'ipv{family}_unavailable',e.code))
                if coverage:return finish()
            backend='linux-proc-ipv4';notes.append('ipv6_not_covered')
            try:
                if cancel.is_set():raise Cancelled()
                with open('/proc/net/route','rb') as f:raw=f.read(MAX_INPUT+1)
                if len(raw)>MAX_INPUT:raise ProbeError('output_limit')
                parsed,bad,limited=parse_proc(raw);rows.extend(parsed);coverage.append('IPv4')
                if bad:notes.append('malformed_rows')
                if limited:notes.append('route_limit')
                return finish('partial')
            except PermissionError:notes.append('permission_denied');return finish('permission_denied')
            except OSError:notes.append('backend_unavailable');return finish('unavailable')
            except ProbeError as e:notes.append(e.code);return finish('unavailable')
        if system=='Windows':
            backend='windows-netroute'
            try:
                parsed,bad,limited=parse_windows(run_fixed([windows_ps(),'-NoLogo','-NoProfile','-NonInteractive','-Command',PS_SCRIPT],cancel))
                rows.extend(parsed);coverage.extend(('IPv4','IPv6'))
                if bad:notes.append('malformed_rows')
                if limited:notes.append('route_limit')
                return finish()
            except ProbeError as e:notes.append(e.code);return finish('permission_denied' if e.code=='permission_denied' else 'unavailable')
        notes.append('backend_unavailable');return finish('unavailable')
    except Cancelled:notes.append('cancelled');return finish('cancelled')
