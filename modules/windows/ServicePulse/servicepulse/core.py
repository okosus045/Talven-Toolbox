"""Read only status for an explicit list of services. No logs, credentials or control actions."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import datetime,timezone
import json
import ntpath
import os
import platform
import re
import subprocess
import threading
from typing import Callable

MAX_SERVICES=16
MAX_HISTORY=240
MIN_INTERVAL=5
MAX_INTERVAL=3600
MAX_SAMPLES=240


@dataclass(frozen=True)
class ServiceState:
    name:str
    status:str
    detail:str=''


@dataclass(frozen=True)
class Snapshot:
    captured_utc:str
    backend:str
    services:tuple[ServiceState,...]


@dataclass(frozen=True)
class Transition:
    captured_utc:str
    name:str
    before:str
    after:str
    previous_detail:str
    detail:str


class Cancelled(Exception):pass


def checkpoint(cancelled:Callable[[],bool])->None:
    if cancelled():raise Cancelled()


def normalize_names(names:list[str]|tuple[str,...],system:str|None=None)->tuple[str,...]:
    system=system or platform.system()
    if system not in ('Windows','Linux'):raise ValueError('Service inventory is supported on Windows and Linux only')
    if not 1<=len(names)<=MAX_SERVICES:raise ValueError(f'Provide 1–{MAX_SERVICES} explicit service names')
    output=[];seen=set()
    for value in names:
        name=value.strip()
        if system=='Windows':
            # Exact internal name only; no wildcard, shell syntax, leading option, path or credentials.
            if not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.@ $-]{0,119}',name):raise ValueError('Invalid Windows service name')
            key=name.casefold()
        else:
            if not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.@:-]{0,119}',name):raise ValueError('Invalid systemd service name')
            if not name.endswith('.service'):
                # Explicit service units only; do not broaden to sockets/timers etc.
                if name.endswith(('.socket','.timer','.target','.mount','.path','.slice','.scope','.device','.swap','.automount')):raise ValueError('Only .service units are supported')
                name+='.service'
            if '@.service' in name:raise ValueError('Specify an actual instance, not a template')
            key=name
        if key in seen:raise ValueError('Duplicate service name')
        seen.add(key);output.append(name)
    return tuple(output)


WINDOWS_SCRIPT=r'''
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
$names=@(Microsoft.PowerShell.Utility\ConvertFrom-Json -InputObject $env:SERVICEPULSE_NAMES)
$results=@()
foreach ($name in $names) {
  try {
    $svc=Microsoft.PowerShell.Management\Get-Service -Name ([string]$name) -ErrorAction Stop
    if ($null -eq $svc) { $results+=@{name=$name;status='missing'}; continue }
    $results+=@{name=$name;status=[string]$svc.Status}
  } catch {
    $category=[string]$_.CategoryInfo.Category
    if ($category -eq 'ObjectNotFound' -or $_.FullyQualifiedErrorId -like 'NoServiceFoundForGivenName,*') {
      $results+=@{name=$name;status='missing'}
    } elseif ($category -in @('PermissionDenied','SecurityError') -or $_.Exception -is [System.UnauthorizedAccessException]) {
      $results+=@{name=$name;status='permission_denied'}
    } else { $results+=@{name=$name;status='query_unknown'} }
  }
}
Microsoft.PowerShell.Utility\ConvertTo-Json -InputObject @($results) -Compress
'''

WINDOWS_STATES={'Running':'running','Stopped':'stopped','StartPending':'starting','StopPending':'stopping','ContinuePending':'resuming','PausePending':'pausing','Paused':'paused','missing':'missing','permission_denied':'permission_denied','query_unknown':'unknown'}


def run_command(args:list[str],timeout:float,extra_env:dict[str,str]|None=None)->subprocess.CompletedProcess|None:
    try:
        env=os.environ.copy();env['LC_ALL']='C'
        if extra_env:env.update(extra_env)
        return subprocess.run(args,capture_output=True,stdin=subprocess.DEVNULL,text=True,errors='replace',timeout=timeout,env=env,shell=False)
    except (OSError,subprocess.TimeoutExpired):return None


def parse_windows(payload:str,names:tuple[str,...])->tuple[ServiceState,...]:
    """Only expected exact names and known state strings are propagated."""
    try:rows=json.loads(payload.lstrip('\ufeff'))
    except ValueError:return tuple(ServiceState(n,'unknown','invalid_backend_response') for n in names)
    if not isinstance(rows,list):return tuple(ServiceState(n,'unknown','invalid_backend_response') for n in names)
    lookup={}
    for row in rows:
        if not isinstance(row,dict) or not isinstance(row.get('name'),str) or not isinstance(row.get('status'),str):continue
        key=row['name'].casefold()
        if key in lookup:lookup[key]='query_unknown'
        else:lookup[key]=row['status']
    return tuple(ServiceState(name,WINDOWS_STATES.get(lookup.get(name.casefold()),'unknown'),'scm_status' if name.casefold() in lookup and lookup[name.casefold()] in WINDOWS_STATES else 'missing_or_invalid_backend_row') for name in names)


def windows_system_directory()->str|None:
    """Trusted OS system directory; no current-directory/PATH lookup."""
    if os.name!="nt":
        # Deterministic path for non-Windows synthetic runner fixtures only.
        return r"C:\Windows\System32"
    try:
        import ctypes
        from ctypes import wintypes
        fn=ctypes.WinDLL("kernel32",use_last_error=True).GetSystemDirectoryW
        fn.argtypes=[wintypes.LPWSTR,wintypes.UINT]
        fn.restype=wintypes.UINT
        buffer=ctypes.create_unicode_buffer(32768)
        count=fn(buffer,len(buffer))
        value=buffer.value
        if not count or count>=len(buffer) or not re.fullmatch(r"[A-Za-z]:\\.*",value):
            return None
        return value
    except (OSError,AttributeError,ValueError):
        return None


def windows_query(names:tuple[str,...],cancelled:Callable[[],bool]=lambda:False,runner:Callable=run_command)->tuple[ServiceState,...]:
    names=normalize_names(names,'Windows')
    checkpoint(cancelled)
    directory=windows_system_directory()
    if not directory:return tuple(ServiceState(n,'unavailable','backend_unavailable_or_timeout') for n in names)
    executable=ntpath.join(directory,'WindowsPowerShell','v1.0','powershell.exe')
    result=runner([executable,'-NoLogo','-NoProfile','-NonInteractive','-Command',WINDOWS_SCRIPT],10,{'SERVICEPULSE_NAMES':json.dumps(names)})
    checkpoint(cancelled)
    if result is None:return tuple(ServiceState(n,'unavailable','backend_unavailable_or_timeout') for n in names)
    if result.returncode!=0:
        # stderr is not stored, printed or returned; only generic classification.
        text=result.stderr.lower()
        status='permission_denied' if 'access is denied' in text or 'access denied' in text or 'permission denied' in text else 'unavailable'
        return tuple(ServiceState(n,status,'backend_query_failed') for n in names)
    return parse_windows(result.stdout,names)


SYSTEMD_ACTIVE={'active','reloading','inactive','failed','activating','deactivating','maintenance','refreshing'}
SYSTEMD_LOAD={'loaded','not-found','bad-setting','error','masked','merged','stub'}
SYSTEMD_SUB={'dead','start-pre','start','start-post','running','exited','reload','reload-signal','reload-notify','stop','stop-watchdog','stop-sigterm','stop-sigkill','stop-post','final-watchdog','final-sigterm','final-sigkill','failed','auto-restart','auto-restart-queued','cleaning','dead-before-auto-restart','dead-resources-pinned','start-chown'}


def parse_systemd(name:str,stdout:str,stderr:str,returncode:int)->ServiceState:
    fields={}
    for line in stdout.splitlines():
        key,sep,value=line.partition('=')
        if sep and key in ('LoadState','ActiveState','SubState'):fields[key]=value.strip()
    text=stderr.lower()
    # Distinguish backend/permission failures from missing unit data.
    if 'access denied' in text or 'permission denied' in text or 'authentication is required' in text or 'not authorized' in text:
        return ServiceState(name,'permission_denied','backend_query_denied')
    if fields.get('LoadState')=='not-found' or 'could not be found' in text and 'unit ' in text:
        return ServiceState(name,'missing','unit_not_found')
    if returncode!=0:return ServiceState(name,'unavailable','backend_query_failed')
    load=fields.get('LoadState','unknown');active=fields.get('ActiveState','unknown');sub=fields.get('SubState','unknown')
    if load not in SYSTEMD_LOAD:load='unknown'
    if sub not in SYSTEMD_SUB:sub='unknown'
    if active not in SYSTEMD_ACTIVE:return ServiceState(name,'unknown',f'{load}/{sub}')
    return ServiceState(name,active,f'{load}/{sub}')


def linux_query(names:tuple[str,...],cancelled:Callable[[],bool]=lambda:False,runner:Callable=run_command)->tuple[ServiceState,...]:
    names=normalize_names(names,'Linux')
    states=[]
    for name in names:
        checkpoint(cancelled)
        result=runner(['systemctl','--no-pager','show','--property=LoadState','--property=ActiveState','--property=SubState','--',name],3)
        if result is None:states.append(ServiceState(name,'unavailable','backend_unavailable_or_timeout'))
        else:states.append(parse_systemd(name,result.stdout,result.stderr,result.returncode))
    checkpoint(cancelled)
    return tuple(states)


def capture(names:list[str]|tuple[str,...],system:str|None=None,cancelled:Callable[[],bool]=lambda:False,windows:Callable=windows_query,linux:Callable=linux_query)->Snapshot:
    system=system or platform.system();selected=normalize_names(names,system);checkpoint(cancelled)
    if system=='Windows':backend='windows-scm';states=windows(selected,cancelled)
    else:backend='systemd';states=linux(selected,cancelled)
    checkpoint(cancelled)
    return Snapshot(datetime.now(timezone.utc).isoformat(),backend,tuple(states))


def transitions(before:Snapshot,after:Snapshot)->tuple[Transition,...]:
    if before.backend!=after.backend:return ()
    old={s.name:s for s in before.services};result=[]
    for s in after.services:
        a=old.get(s.name)
        if a is not None and (a.status,a.detail)!=(s.status,s.detail):result.append(Transition(after.captured_utc,s.name,a.status,s.status,a.detail,s.detail))
    return tuple(result)


class History:
    def __init__(self,maxlen:int=MAX_HISTORY):
        if not 1<=maxlen<=MAX_HISTORY:raise ValueError('Invalid history bound')
        self.snapshots:deque[Snapshot]=deque(maxlen=maxlen)
    def add(self,snapshot:Snapshot)->tuple[Transition,...]:
        changes=transitions(self.snapshots[-1],snapshot) if self.snapshots else ()
        self.snapshots.append(snapshot);return changes
    def to_json(self,include_names:bool=False)->str:
        names={}
        def name_for(name):
            if name not in names:names[name]=f'service-{len(names)+1}'
            return name if include_names else names[name]
        data=[{'captured_utc':s.captured_utc,'backend':s.backend,'services':[{'service':name_for(x.name),'status':x.status,'detail':x.detail} for x in s.services]} for s in self.snapshots]
        return json.dumps({'schema':1,'snapshots':data},indent=2,ensure_ascii=False)


def validate_monitor(interval:float,samples:int)->None:
    if not MIN_INTERVAL<=interval<=MAX_INTERVAL:raise ValueError('Interval must be 5–3600 seconds')
    if type(samples)!=int or not 1<=samples<=MAX_SAMPLES:raise ValueError(f'Samples must be 1–{MAX_SAMPLES}')


def monitor(names:list[str]|tuple[str,...],interval:float=5,samples:int=1,stop:threading.Event|None=None,on_snapshot:Callable[[Snapshot],None]=lambda s:None,provider:Callable=capture,system:str|None=None)->History:
    validate_monitor(interval,samples);selected=normalize_names(names,system);stop=stop or threading.Event();history=History()
    for index in range(samples):
        if stop.is_set():break
        try:snapshot=provider(selected,system=system,cancelled=stop.is_set)
        except Cancelled:break
        if stop.is_set():break
        history.add(snapshot);on_snapshot(snapshot)
        if index+1<samples and stop.wait(interval):break
    return history
