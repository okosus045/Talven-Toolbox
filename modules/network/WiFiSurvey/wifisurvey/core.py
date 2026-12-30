"""Observe existing Wi-Fi links; no scans, profiles, packet capture or setting changes."""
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
import unicodedata
from typing import Callable

MAX_ADAPTERS=16
MAX_HISTORY=240
MIN_INTERVAL=5
MAX_INTERVAL=3600


@dataclass(frozen=True)
class Adapter:
    name:str
    state:str
    ssid:str|None=None
    bssid:str|None=None
    signal_percent:float|None=None
    rssi_dbm:float|None=None
    channel:int|None=None
    frequency_mhz:int|None=None
    band:str|None=None
    tx_mbps:float|None=None
    rx_mbps:float|None=None
    source:str=''


@dataclass(frozen=True)
class Snapshot:
    captured_utc:str
    backend:str
    status:str
    adapters:tuple[Adapter,...]
    warnings:tuple[str,...]=()


@dataclass(frozen=True)
class Change:
    captured_utc:str
    adapter:str
    code:str
    old:float|str|None=None
    new:float|str|None=None


class Cancelled(Exception):pass


def checkpoint(cancelled):
    if cancelled():raise Cancelled()


def safe_label(text:str)->str:return ''.join(c for c in str(text) if not unicodedata.category(c).startswith('C'))[:180]


def decode_output(data:bytes,windows:bool=False,oem_codepage:int|None=None)->str:
    if data.startswith((b'\xff\xfe',b'\xfe\xff')):return data.decode('utf-16',errors='replace')
    try:return data.decode('utf-8-sig')
    except UnicodeError:pass
    if windows:
        if oem_codepage is None:
            try:
                import ctypes
                oem_codepage=int(ctypes.windll.kernel32.GetOEMCP())
            except (AttributeError,OSError):oem_codepage=437
        try:return data.decode(f'cp{oem_codepage}',errors='replace')
        except LookupError:pass
    return data.decode('utf-8',errors='replace')


def run_command(args:list[str],timeout:float=5,windows:bool=False)->subprocess.CompletedProcess|None:
    try:
        env=os.environ.copy();env['LC_ALL']='C'
        result=subprocess.run(args,capture_output=True,stdin=subprocess.DEVNULL,timeout=timeout,env=env,shell=False)
        return subprocess.CompletedProcess(args,result.returncode,decode_output(result.stdout,windows),decode_output(result.stderr,windows))
    except (OSError,subprocess.TimeoutExpired):return None


def number(value:str|None,minimum:float,maximum:float)->float|None:
    if not value:return None
    match=re.match(r'^\s*([-+]?\d+(?:[.,]\d+)?)\s*',value)
    if not match:return None
    result=float(match[1].replace(',','.'))
    return result if minimum<=result<=maximum else None


def bssid_value(text:str|None)->str|None:
    if not text:return None
    text=text.strip().lower()
    return text if re.fullmatch(r'(?:[0-9a-f]{2}:){5}[0-9a-f]{2}',text) else None


def channel_from_frequency(freq:int|None)->int|None:
    if freq is None:return None
    if freq==2484:return 14
    if 2412<=freq<=2472 and (freq-2407)%5==0:return (freq-2407)//5
    if 5005<=freq<=5895 and freq%5==0:return (freq-5000)//5
    if freq==5935:return 2
    if 5955<=freq<=7115 and (freq-5950)%5==0:return (freq-5950)//5
    return None


def band_from_frequency(freq:int|None)->str|None:
    if freq is None:return None
    if 2400<=freq<=2500:return '2.4 GHz'
    if 5000<=freq<5900:return '5 GHz'
    if 5925<=freq<=7125:return '6 GHz'
    return None


def parse_band(value:str|None)->str|None:
    if not value:return None
    v=value.lower().replace(',','.')
    if re.search(r'\b2\.4\b',v):return '2.4 GHz'
    if re.search(r'\b5\b',v):return '5 GHz'
    if re.search(r'\b6\b',v):return '6 GHz'
    return None


WIN_FIELDS={
 'name':'name','имя':'name','state':'state','состояние':'state','ssid':'ssid','bssid':'bssid','ap bssid':'bssid',
 'signal':'signal','сигнал':'signal','rssi':'rssi','уровень сигнала (rssi)':'rssi','channel':'channel','канал':'channel','band':'band','диапазон':'band',
 'receive rate (mbps)':'rx','receive rate (mbit/s)':'rx','скорость приема (мбит/с)':'rx','скорость приёма (мбит/с)':'rx',
 'transmit rate (mbps)':'tx','transmit rate (mbit/s)':'tx','скорость передачи (мбит/с)':'tx',
 'frequency (mhz)':'freq','frequency':'freq','частота (мгц)':'freq','частота':'freq',
}
WIN_STATES={'connected':'connected','подключено':'connected','подключен':'connected','подключена':'connected','disconnected':'disconnected','отключено':'disconnected','не подключено':'disconnected','отключен':'disconnected','connecting':'connecting','подключение':'connecting','authenticating':'connecting','associating':'connecting','disconnecting':'disconnecting','отключение':'disconnecting','not ready':'unavailable','неготово':'unavailable'}


def parse_netsh(text:str)->tuple[Adapter,...]:
    records=[];current={}
    for line in text.splitlines():
        key,sep,value=line.strip().partition(':')
        if not sep:continue
        mapped=WIN_FIELDS.get(key.strip().casefold())
        if not mapped:continue
        if mapped=='name':
            if current.get('name'):records.append(current)
            current={}
        if mapped=='bssid' and current.get('bssid') and not bssid_value(value):continue
        current[mapped]=value.strip()
    if current.get('name'):records.append(current)
    result=[]
    for row in records[:MAX_ADAPTERS]:
        state=WIN_STATES.get(row.get('state','').casefold(),'unknown')
        connected=state=='connected'
        freq=number(row.get('freq'),2000,7200) if connected else None;freq=int(freq) if freq is not None and freq.is_integer() else None
        channel=number(row.get('channel'),1,255) if connected else None;channel=int(channel) if channel is not None and channel.is_integer() else None
        result.append(Adapter(safe_label(row['name']),state,safe_label(row.get('ssid','')) or None if connected else None,bssid_value(row.get('bssid')) if connected else None,
            number(row.get('signal'),0,100) if connected else None,number(row.get('rssi'),-127,0) if connected else None,channel if channel is not None else channel_from_frequency(freq),freq,parse_band(row.get('band')) or band_from_frequency(freq) if connected else None,
            number(row.get('tx'),0,100000) if connected else None,number(row.get('rx'),0,100000) if connected else None,'netsh'))
    return tuple(result)


def _permission(text:str)->bool:
    value=text.casefold()
    return any(s in value for s in ('access is denied','access denied','permission denied','operation not permitted','location permission','location access','доступ запрещ','отказано в доступе','разрешение на определение местоположения','разрешение на доступ к местоположению'))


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


def windows_status(cancelled:Callable[[],bool]=lambda:False,runner:Callable=run_command)->tuple[str,tuple[Adapter,...],tuple[str,...]]:
    checkpoint(cancelled);directory=windows_system_directory()
    if not directory:return 'backend_unavailable',(),('netsh_unavailable_or_timeout',)
    result=runner([ntpath.join(directory,'netsh.exe'),'wlan','show','interfaces'],5,True);checkpoint(cancelled)
    if result is None:return 'backend_unavailable',(),('netsh_unavailable_or_timeout',)
    combined=result.stdout+'\n'+result.stderr
    if result.returncode!=0:
        if _permission(combined):return 'permission_denied',(),('status_permission_denied',)
        return 'backend_unavailable',(),('netsh_failed',)
    adapters=parse_netsh(result.stdout)
    if not adapters:
        if _permission(combined):return 'permission_denied',(),('status_permission_denied',)
        low=result.stdout.casefold()
        if any(s in low for s in ('there is no wireless interface','there are no wireless interfaces','нет беспроводных интерфейсов','отсутствуют беспроводные интерфейсы','в системе нет беспроводного интерфейса')):return 'no_managed_adapters',(),()
        return 'partial',(),('netsh_output_unrecognized',)
    warnings=[]
    if len(adapters)>=MAX_ADAPTERS:warnings.append('adapter_limit_reached')
    if any(a.state=='unknown' or a.state=='connected' and a.signal_percent is None and a.rssi_dbm is None for a in adapters):warnings.append('some_metrics_or_state_unknown')
    return ('partial' if warnings else 'ok'),adapters,tuple(warnings)


def parse_iw_devices(text:str)->tuple[tuple[str,int|None,int|None],...]:
    devices=[];current=None;kind=None;channel=freq=None
    def flush():
        if current and kind=='managed' and re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.:-]{0,31}',current):devices.append((current,channel,freq))
    for line in text.splitlines():
        line=line.strip()
        if line.startswith('Interface '):flush();current=line[len('Interface '):].strip();kind=None;channel=freq=None
        elif line.startswith('type '):kind=line[5:].strip()
        elif line.startswith('channel '):
            m=re.match(r'channel (\d+) \((\d+) MHz\)',line)
            if m:channel=int(m[1]);freq=int(m[2])
    flush();return tuple(devices[:MAX_ADAPTERS])


def parse_bitrate(value:str)->float|None:
    match=re.match(r'^\s*(\d+(?:[.,]\d+)?)\s*([KMG])Bit/s\b',value,re.I)
    if not match:return None
    rate=float(match[1].replace(',','.'))*{'k':.001,'m':1,'g':1000}[match[2].lower()]
    return rate if 0<=rate<=100000 else None


def parse_iw_link(name:str,text:str,device_channel:int|None=None,device_freq:int|None=None)->Adapter:
    state='unknown';ssid=bssid=None;freq=None;rssi=tx=rx=None
    for line in text.splitlines():
        line=line.strip()
        if line.startswith('Connected to '):
            state='connected';bssid=bssid_value(line.split()[2]) if len(line.split())>=3 else None
        elif line=='Not connected.':state='disconnected'
        elif line.startswith('SSID:'):ssid=safe_label(line[5:].strip()) or None
        elif line.startswith('freq:'):
            value=number(line[5:],2000,7200);freq=int(value) if value is not None and value.is_integer() else None
        elif line.startswith('signal:'):rssi=number(line[7:],-127,0)
        elif line.startswith('tx bitrate:'):tx=parse_bitrate(line[11:])
        elif line.startswith('rx bitrate:'):rx=parse_bitrate(line[11:])
    if state!='connected':return Adapter(name,state,source='iw')
    if freq is None and device_freq and 2000<=device_freq<=7200:freq=device_freq
    ch=channel_from_frequency(freq);ch=ch if ch is not None else device_channel if device_channel and 1<=device_channel<=255 else None
    return Adapter(name,state,ssid,bssid,rssi_dbm=rssi,channel=ch,frequency_mhz=freq,band=band_from_frequency(freq),tx_mbps=tx,rx_mbps=rx,source='iw')


def split_nmcli(line:str)->list[str]:
    out=[];part=[];escaped=False
    for c in line:
        if escaped:part.append(c);escaped=False
        elif c=='\\':escaped=True
        elif c==':':out.append(''.join(part));part=[]
        else:part.append(c)
    if escaped:part.append('\\')
    out.append(''.join(part));return out


def parse_nmcli_status(text:str)->tuple[Adapter,...]:
    output=[]
    for line in text.splitlines():
        fields=split_nmcli(line)
        if len(fields)!=3 or fields[1] not in ('wifi','802-11-wireless'):continue
        name=safe_label(fields[0]);state=fields[2].casefold()
        if state=='connected' or state.startswith('connected ('):state='connected'
        elif state=='disconnected':pass
        elif state.startswith('connecting'):state='connecting'
        elif state.startswith('disconnecting'):state='disconnecting'
        elif state in ('unmanaged','unavailable'):pass
        else:state='unknown'
        output.append(Adapter(name,state,source='nmcli-status'))
    return tuple(output[:MAX_ADAPTERS])


def linux_status(cancelled:Callable[[],bool]=lambda:False,runner:Callable=run_command)->tuple[str,tuple[Adapter,...],tuple[str,...]]:
    checkpoint(cancelled);result=runner(['iw','dev'],4);checkpoint(cancelled)
    if result is not None and result.returncode==0:
        devices=parse_iw_devices(result.stdout);adapters=[];warnings=[]
        for name,channel,freq in devices:
            checkpoint(cancelled)
            link=runner(['iw','dev',name,'link'],3)
            if link is None:adapters.append(Adapter(name,'unknown',source='iw'));warnings.append('iw_link_unavailable')
            elif link.returncode!=0:
                adapters.append(Adapter(name,'unknown',source='iw'));warnings.append('status_permission_denied' if _permission(link.stdout+'\n'+link.stderr) else 'iw_link_failed')
            else:adapters.append(parse_iw_link(name,link.stdout,channel,freq))
        checkpoint(cancelled)
        if adapters:
            if len(adapters)>=MAX_ADAPTERS:warnings.append('adapter_limit_reached')
            if any(a.state=='unknown' or a.state=='connected' and a.rssi_dbm is None for a in adapters):warnings.append('some_metrics_or_state_unknown')
            return ('partial' if warnings else 'ok'),tuple(adapters),tuple(dict.fromkeys(warnings))
    checkpoint(cancelled)
    fallback=runner(['nmcli','-t','--escape','yes','-f','DEVICE,TYPE,STATE','device','status'],5);checkpoint(cancelled)
    if fallback is not None and fallback.returncode==0:
        adapters=parse_nmcli_status(fallback.stdout)
        if adapters:return 'partial',adapters,('metrics_unavailable_status_only',)
        if not fallback.stdout.strip() or any(len(split_nmcli(line))==3 for line in fallback.stdout.splitlines()):return 'no_managed_adapters',(),()
        return 'partial',(),('nmcli_output_unrecognized',)
    if result is not None and result.returncode==0:
        known=not result.stdout.strip() or any(line.strip().startswith(('phy#','Interface ','type ')) for line in result.stdout.splitlines())
        return ('no_managed_adapters',(),()) if known else ('partial',(),('iw_output_unrecognized',))
    errors=' '.join((r.stdout+' '+r.stderr) for r in (result,fallback) if r is not None)
    if _permission(errors):return 'permission_denied',(),('status_permission_denied',)
    return 'backend_unavailable',(),('iw_nmcli_unavailable_or_failed',)


def capture(system:str|None=None,cancelled:Callable[[],bool]=lambda:False,win:Callable=windows_status,linux:Callable=linux_status)->Snapshot:
    system=system or platform.system();checkpoint(cancelled)
    if system=='Windows':backend='netsh';status,adapters,warnings=win(cancelled)
    elif system=='Linux':backend='iw/nmcli';status,adapters,warnings=linux(cancelled)
    else:backend='unsupported';status,adapters,warnings='backend_unavailable',(),('unsupported_platform',)
    checkpoint(cancelled);return Snapshot(datetime.now(timezone.utc).isoformat(),backend,status,adapters,warnings)


def changes(before:Snapshot,after:Snapshot)->tuple[Change,...]:
    if before.backend!=after.backend:return ()
    old={a.name:a for a in before.adapters};new={a.name:a for a in after.adapters};result=[]
    for name in sorted(old.keys()|new.keys()):
        a,b=old.get(name),new.get(name)
        def add(code,old=None,new=None):result.append(Change(after.captured_utc,name,code,old,new))
        if a is None:add('adapter_observed');continue
        if b is None:add('adapter_not_observed');continue
        if a.state!=b.state:add('state_changed',a.state,b.state)
        if a.ssid and b.ssid and a.ssid!=b.ssid:add('ssid_changed')
        if a.bssid and b.bssid and a.bssid!=b.bssid:add('bssid_changed')
        for field in ('channel','frequency_mhz','band','rssi_dbm','signal_percent','tx_mbps','rx_mbps'):
            x,y=getattr(a,field),getattr(b,field)
            if x is None or y is None:continue
            threshold=5 if field=='rssi_dbm' else 10 if field=='signal_percent' else max(1,abs(x)*.3) if field in ('tx_mbps','rx_mbps') else 0
            if x!=y and (threshold==0 or abs(y-x)>=threshold):add(field+'_changed',x,y)
    return tuple(result)


class History:
    def __init__(self,maxlen:int=MAX_HISTORY):
        if not 1<=maxlen<=MAX_HISTORY:raise ValueError('History bound must be 1–240')
        self.snapshots:deque[Snapshot]=deque(maxlen=maxlen)
    def add(self,snapshot:Snapshot)->tuple[Change,...]:
        delta=changes(self.snapshots[-1],snapshot) if self.snapshots else ();self.snapshots.append(snapshot);return delta
    def to_json(self)->str:
        labels={}
        def name(value):
            if value not in labels:labels[value]=f'adapter-{len(labels)+1}'
            return labels[value]
        snapshots=[];deltas=[];previous=None
        for s in self.snapshots:
            rows=[{'adapter':name(a.name),'state':a.state,'ssid_observed':a.ssid is not None,'bssid_observed':a.bssid is not None,'signal_percent':a.signal_percent,'rssi_dbm':a.rssi_dbm,'channel':a.channel,'frequency_mhz':a.frequency_mhz,'band':a.band,'tx_mbps':a.tx_mbps,'rx_mbps':a.rx_mbps,'source':a.source} for a in s.adapters]
            snapshots.append({'captured_utc':s.captured_utc,'backend':s.backend,'status':s.status,'warnings':s.warnings,'adapters':rows})
            if previous:
                deltas.extend({'captured_utc':c.captured_utc,'adapter':name(c.adapter),'code':c.code,'old':c.old,'new':c.new} for c in changes(previous,s))
            previous=s
        return json.dumps({'schema':1,'snapshots':snapshots,'changes':deltas,'privacy_note':'SSID, BSSID and interface names omitted. Radio link status is not internet connectivity or measured throughput.'},indent=2,ensure_ascii=False)


def validate_monitor(interval:float,samples:int)->None:
    if not MIN_INTERVAL<=interval<=MAX_INTERVAL:raise ValueError('Interval must be 5–3600 seconds')
    if type(samples)!=int or not 1<=samples<=MAX_HISTORY:raise ValueError('Samples must be 1–240')


def monitor(interval:float=5,samples:int=1,stop:threading.Event|None=None,on_snapshot:Callable[[Snapshot],None]=lambda s:None,provider:Callable=capture,system:str|None=None)->History:
    validate_monitor(interval,samples);stop=stop or threading.Event();history=History()
    for i in range(samples):
        if stop.is_set():break
        try:snapshot=provider(system=system,cancelled=stop.is_set)
        except Cancelled:break
        if stop.is_set():break
        history.add(snapshot);on_snapshot(snapshot)
        if i+1<samples and stop.wait(interval):break
    return history
