"""Local byte counter backends. No addresses, sockets, packets or process inspection."""
from __future__ import annotations

import importlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import socket
import subprocess
import unicodedata
from .core import Counter,checked

MAX_INTERFACES=256


class BackendUnavailable(RuntimeError):pass


def valid_name(name:str)->bool:
    return isinstance(name,str) and 1<=len(name)<=128 and name not in ('.','..') and not any(c in name for c in '/\\*?[]\x00') and not any(unicodedata.category(c).startswith('C') for c in name)


def safe_label(name:str)->str:return ''.join(c for c in name if not unicodedata.category(c).startswith('C'))[:128]


def _names(values)->tuple[str,...]:return tuple(sorted({v for v in values if valid_name(v)},key=str.casefold))[:MAX_INTERFACES]


def _read_int(path:Path)->int:
    with path.open('rb') as handle:raw=handle.read(65)
    if len(raw)>64 or not re.fullmatch(rb'\s*\d{1,20}\s*',raw):raise ValueError('Invalid counter')
    return int(raw)


class SysfsBackend:
    label='linux-sysfs'
    def __init__(self,root:Path|str='/sys/class/net'):self.root=Path(root)
    def interfaces(self)->tuple[str,...]:
        try:return _names(p.name for p in self.root.iterdir())
        except OSError as exc:raise BackendUnavailable('Linux interface list unavailable') from exc
    def read(self,name:str)->Counter:
        if not valid_name(name) or not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.:@-]{0,31}',name):return Counter('read_error')
        path=self.root/name
        def index():
            try:return str(_read_int(path/'ifindex'))
            except (OSError,ValueError):return None
        try:
            before=index();rx=_read_int(path/'statistics'/'rx_bytes');tx=_read_int(path/'statistics'/'tx_bytes');after=index()
            if before!=after:return Counter('read_error')
            return checked(Counter('ok',rx,tx,before,64))
        except FileNotFoundError:return Counter('missing')
        except PermissionError:return Counter('permission_denied')
        except (OSError,ValueError):return Counter('read_error')


WIN_LIST=r'''
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$rows=@(NetAdapter\Get-NetAdapter -ErrorAction Stop | ForEach-Object { [string]$_.Name })
Microsoft.PowerShell.Utility\ConvertTo-Json -InputObject @($rows) -Compress
'''
WIN_READ=r'''
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$name=$env:NETBUDGET_INTERFACE
try {
  $a=@(NetAdapter\Get-NetAdapter -Name $name -ErrorAction Stop | Where-Object { $_.Name -eq $name })
  if ($a.Count -ne 1) { Microsoft.PowerShell.Utility\ConvertTo-Json -InputObject @{status='missing'} -Compress; exit }
  $stats=@(NetAdapter\Get-NetAdapterStatistics -Name $name -ErrorAction Stop | Where-Object { $_.Name -eq $name })
  if ($stats.Count -ne 1) { Microsoft.PowerShell.Utility\ConvertTo-Json -InputObject @{status='read_error'} -Compress; exit }
  $b=@(NetAdapter\Get-NetAdapter -Name $name -ErrorAction Stop | Where-Object { $_.Name -eq $name })
  if ($b.Count -ne 1 -or $a[0].ifIndex -ne $b[0].ifIndex -or $a[0].InterfaceGuid -ne $b[0].InterfaceGuid) {
    Microsoft.PowerShell.Utility\ConvertTo-Json -InputObject @{status='read_error'} -Compress; exit
  }
  $id=if ($null -ne $a[0].InterfaceGuid) { [string]$a[0].InterfaceGuid+':'+[string]$a[0].ifIndex } elseif ($null -ne $a[0].ifIndex) { [string]$a[0].ifIndex } else { $null }
  if ($null -eq $stats[0].ReceivedBytes -or $null -eq $stats[0].SentBytes) {
    Microsoft.PowerShell.Utility\ConvertTo-Json -InputObject @{status='read_error'} -Compress; exit
  }
  Microsoft.PowerShell.Utility\ConvertTo-Json -InputObject @{status='ok';rx=[uint64]$stats[0].ReceivedBytes;tx=[uint64]$stats[0].SentBytes;identity=$id} -Compress
} catch {
  $category=[string]$_.CategoryInfo.Category
  if ($category -eq 'ObjectNotFound') { $status='missing' }
  elseif ($category -in @('PermissionDenied','SecurityError') -or $_.Exception -is [System.UnauthorizedAccessException]) { $status='permission_denied' }
  else { $status='read_error' }
  Microsoft.PowerShell.Utility\ConvertTo-Json -InputObject @{status=$status} -Compress
}
'''


def run_powershell(script:str,environment:dict[str,str]|None=None)->subprocess.CompletedProcess|None:
    env=os.environ.copy()
    if environment:env.update(environment)
    try:return subprocess.run(['powershell.exe','-NoLogo','-NoProfile','-NonInteractive','-Command',script],capture_output=True,stdin=subprocess.DEVNULL,timeout=8,text=True,encoding='utf-8-sig',errors='replace',env=env,shell=False)
    except (OSError,subprocess.TimeoutExpired):return None


class WindowsBackend:
    label='windows-netadapter'
    def __init__(self,runner=run_powershell):self.runner=runner
    def interfaces(self)->tuple[str,...]:
        result=self.runner(WIN_LIST)
        if result is None or result.returncode!=0:raise BackendUnavailable('Windows adapter list unavailable')
        try:rows=json.loads(result.stdout)
        except ValueError as exc:raise BackendUnavailable('Invalid Windows adapter response') from exc
        if not isinstance(rows,list) or not all(isinstance(v,str) for v in rows):raise BackendUnavailable('Invalid Windows adapter response')
        return _names(rows)
    def read(self,name:str)->Counter:
        if not valid_name(name):return Counter('read_error')
        result=self.runner(WIN_READ,{'NETBUDGET_INTERFACE':name})
        if result is None:return Counter('unavailable')
        if result.returncode!=0:
            text=result.stderr.casefold();return Counter('permission_denied' if 'access denied' in text or 'access is denied' in text or 'permission denied' in text else 'unavailable')
        try:
            data=json.loads(result.stdout);state=data['status']
            if state!='ok':return checked(Counter(state))
            identity=data.get('identity')
            if not isinstance(identity,str) or not 1<=len(identity)<=128:identity=None
            return checked(Counter('ok',data.get('rx'),data.get('tx'),identity,64))
        except (ValueError,TypeError,KeyError,AttributeError):return Counter('read_error')


class PsutilBackend:
    label='psutil'
    def __init__(self,module=None):
        if module is None:
            try:module=importlib.import_module('psutil')
            except ImportError as exc:raise BackendUnavailable('Optional psutil is not installed') from exc
        self.module=module
    def interfaces(self)->tuple[str,...]:
        try:rows=self.module.net_io_counters(pernic=True,nowrap=False)
        except (OSError,RuntimeError) as exc:raise BackendUnavailable('psutil interface list unavailable') from exc
        if not isinstance(rows,dict):raise BackendUnavailable('psutil interface list unavailable')
        return _names(rows.keys())
    def read(self,name:str)->Counter:
        if not valid_name(name):return Counter('read_error')
        def identity():
            try:return str(socket.if_nametoindex(name))
            except (OSError,ValueError,AttributeError):return None
        try:
            before=identity();rows=self.module.net_io_counters(pernic=True,nowrap=False);after=identity()
            if before!=after:return Counter('read_error')
            if not isinstance(rows,dict):return Counter('unavailable')
            if name not in rows:return Counter('missing')
            values=rows[name];return checked(Counter('ok',values.bytes_recv,values.bytes_sent,before,None))
        except PermissionError:return Counter('permission_denied')
        except (OSError,RuntimeError,AttributeError,TypeError,ValueError):return Counter('read_error')


def get_backend(choice='auto'):
    if choice=='sysfs':return SysfsBackend()
    if choice=='windows':return WindowsBackend()
    if choice=='psutil':return PsutilBackend()
    if choice!='auto':raise ValueError('Unknown backend')
    if platform.system()=='Linux' and Path('/sys/class/net').is_dir():return SysfsBackend()
    if platform.system()=='Windows' and shutil.which('powershell.exe'):return WindowsBackend()
    return PsutilBackend()
