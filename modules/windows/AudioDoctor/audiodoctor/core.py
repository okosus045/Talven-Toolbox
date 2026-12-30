"""Audio endpoint inventory and conservative routing suggestions."""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
import platform
import re
import subprocess
import unicodedata
from typing import Callable


@dataclass(frozen=True)
class Endpoint:
    ident: str
    name: str
    flow: str
    state: str
    roles: tuple[str, ...] = ()
    virtual: bool = False
    monitor: bool = False


@dataclass(frozen=True)
class Inventory:
    backend: str
    complete: bool
    endpoints: tuple[Endpoint, ...]
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class Diagnosis:
    inventory: Inventory
    findings: tuple[str, ...]

    def to_json(self, redacted: bool = True) -> str:
        """Never include raw endpoint identifiers, device paths or personal device names by default."""
        counts = {'render': 0, 'capture':0}
        rows = []
        for device in self.inventory.endpoints:
            counts[device.flow] += 1
            row = {'device': f'{device.flow}-{counts[device.flow]}', 'direction': device.flow,
                   'state': device.state, 'default_roles': list(device.roles),
                   'virtual_hint': device.virtual, 'monitor': device.monitor}
            if not redacted: row['label'] = safe_label(device.name)
            rows.append(row)
        return json.dumps({'schema':1,'backend':self.inventory.backend,'complete':self.inventory.complete,
            'warnings':self.inventory.warnings,'endpoints':rows,'findings':self.findings},indent=2,ensure_ascii=False)


def safe_label(label: str) -> str:
    """Remove terminal/UI control and direction override characters; bound device labels."""
    return ''.join(c for c in str(label) if not unicodedata.category(c).startswith('C'))[:180] or 'Unnamed endpoint'


def virtual_hint(label: str, properties: dict | None = None) -> bool:
    # Heuristic only; no driver ownership or audio-path guarantee.
    candidates = [safe_label(label).lower()]
    if properties:
        for k in ('device.description','device.product.name','device.class','device.api','media.class','device.form_factor'):
            candidates.append(safe_label(str(properties.get(k,''))).lower())
    joined = ' '.join(candidates)
    hints = ('vb-audio','vb-cable','virtual audio','voicemeeter','blackhole','soundflower','null sink','loopback','cable input','cable output','virtual cable','pipewire loopback')
    return any(s in joined for s in hints)


def _pactl(args: list[str], timeout: float = 6) -> str | None:
    try:
        env = os.environ.copy(); env['LC_ALL'] = 'C'
        r = subprocess.run(['pactl',*args],capture_output=True,stdin=subprocess.DEVNULL,timeout=timeout,
                           text=True,errors='replace',env=env,shell=False)
        return r.stdout.strip() if r.returncode==0 else None
    except (OSError,subprocess.TimeoutExpired): return None


def parse_pulse_endpoints(payload: str, flow: str, default_name: str | None) -> tuple[Endpoint, ...]:
    parsed = json.loads(payload)
    if not isinstance(parsed,list): raise ValueError('invalid endpoint list')
    result=[]
    for row in parsed:
        if not isinstance(row,dict) or not isinstance(row.get('name'),str): raise ValueError('invalid endpoint record')
        name = row['name']; desc = safe_label(row.get('description') or name)
        properties = row.get('properties') or {}; properties = properties if isinstance(properties,dict) else {}
        state = str(row.get('state','UNKNOWN')).lower()
        if state not in ('running','idle','suspended'): state='unknown'
        monitor = flow=='capture' and (properties.get('device.class')=='monitor' or name.endswith('.monitor') or row.get('monitor_of_sink') not in (None,'4294967295',4294967295,'n/a'))
        result.append(Endpoint(name,desc,flow,state,('default',) if name==default_name else (),virtual_hint(desc,properties),monitor))
    return tuple(result)


class Cancelled(Exception):
    """Inventory cancelled before another query."""


def checkpoint(cancelled: Callable[[],bool]) -> None:
    if cancelled(): raise Cancelled()


def pulse_inventory(command: Callable = _pactl, cancelled: Callable[[],bool] = lambda:False) -> Inventory:
    result=[]; warnings=[]; complete=True
    for flow, plural, singular in [('render','sinks','sink'),('capture','sources','source')]:
        checkpoint(cancelled)
        listing = command(['-f','json','list',plural]); checkpoint(cancelled)
        default = command(['get-default-'+singular])
        if default is None:
            checkpoint(cancelled)
            info=command(['info']); key='Default Sink:' if flow=='render' else 'Default Source:'
            if info is not None:
                default=next((line[len(key):].strip() for line in info.splitlines() if line.startswith(key)),None)
        if listing is None:
            complete=False;warnings.append(flow+'_query_failed');continue
        try: devices=parse_pulse_endpoints(listing,flow,default)
        except (ValueError,TypeError):
            complete=False;warnings.append(flow+'_query_failed');continue
        result.extend(devices)
        if default in ('none','n/a','(none)',''):default=None
        if (default is None and devices) or (default and not any(d.ident==default for d in devices)):
            warnings.append(flow+'_default_unknown');complete=False
    return Inventory('pulse-compatible',complete,tuple(result),tuple(warnings))


def read_inventory(cancelled: Callable[[],bool] = lambda:False) -> Inventory:
    checkpoint(cancelled)
    system = platform.system()
    if system=='Windows':
        try:
            from .winmm import mmdevice_inventory
            return mmdevice_inventory(cancelled)
        except Cancelled: raise
        except Exception:
            return Inventory('windows-mmdevice',False,(),('backend_unavailable',))
    if system=='Linux': return pulse_inventory(cancelled=cancelled)
    if system=='Darwin':
        return Inventory('macos-unsupported',False,(),('backend_unavailable',))
    return Inventory('unsupported',False,(),('backend_unavailable',))


def analyze(inventory: Inventory) -> Diagnosis:
    findings=[]
    if not inventory.complete: findings.append('inventory_incomplete')
    available_states={'active','running','idle','suspended'}
    for flow in ('render','capture'):
        devices=[d for d in inventory.endpoints if d.flow==flow]
        real=[d for d in devices if not d.monitor]
        available=[d for d in real if d.state in available_states]
        if not available:
            if inventory.complete and all(d.state!='unknown' for d in real): findings.append('no_'+flow+'_available')
            else: findings.append(flow+'_availability_unknown')
        same_defaults=[d for d in devices if d.roles]
        if available and not same_defaults: findings.append(flow+'_default_unknown')
        if any(d.state in ('disabled','unplugged','not_present') for d in same_defaults): findings.append(flow+'_default_not_available')
        if any(d.virtual for d in same_defaults): findings.append(flow+'_default_virtual')
        if any(d.monitor for d in same_defaults): findings.append(flow+'_default_monitor')
        roles={role:d.ident for d in devices for role in d.roles}
        if 'communications' in roles and 'multimedia' in roles and roles['communications']!=roles['multimedia']:
            findings.append(flow+'_communication_default_differs')
    if any(d.virtual for d in inventory.endpoints): findings.append('virtual_cable_routing_hint')
    if any(d.state=='unknown' for d in inventory.endpoints): findings.append('endpoint_state_unknown')
    if not findings: findings.append('no_obvious_endpoint_issue')
    findings.append('app_routing_not_observed')
    return Diagnosis(inventory,tuple(dict.fromkeys(findings)))


def diagnose(cancelled: Callable[[],bool] = lambda:False) -> Diagnosis:
    inventory=read_inventory(cancelled);checkpoint(cancelled)
    return analyze(inventory)
