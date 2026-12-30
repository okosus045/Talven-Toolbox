"""Explicit public endpoint probes, no login, trust changes, or network reconfiguration."""
from __future__ import annotations

from dataclasses import dataclass,asdict
from datetime import datetime,timezone
import base64
import hashlib
import ipaddress
import json
import ntpath
import os
from pathlib import Path
import re
import socket
import ssl
import subprocess
import sys
import time
from typing import Callable

MAX_ENDPOINTS=12
MAX_SNAPSHOT_BYTES=256*1024
KINDS=('dns','https','ssh')
DEFAULT_PORT={'dns':0,'https':443,'ssh':22}
ALIAS_PATTERN=re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,47}$')
HOST_LABEL=re.compile(r'^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$',re.I)


@dataclass(frozen=True)
class Endpoint:
    alias:str
    kind:str
    host:str
    port:int


@dataclass(frozen=True)
class Observation:
    endpoint:Endpoint
    dns_state:str
    addresses:tuple[str,...]
    probe_state:str='not_run'
    cert_sha256:str|None=None
    cert_expiry:str|None=None
    http_status:int|None=None
    ssh_keys:tuple[str,...]=()
    tested_address:str|None=None


@dataclass(frozen=True)
class Snapshot:
    captured_utc:str
    observations:tuple[Observation,...]

    def to_json(self)->str:
        return json.dumps({'schema':1,**asdict(self)},indent=2)

    def redacted(self)->dict:
        return {'schema':1,'captured_utc':self.captured_utc,'observations':[{'endpoint':f'endpoint-{i+1}','kind':o.endpoint.kind,'dns_state':o.dns_state,'address_count':len(o.addresses),'probe_state':o.probe_state,'http_status':o.http_status,'certificate_verified':bool(o.cert_sha256),'certificate_expiry_utc':o.cert_expiry,'ssh_key_count':len(o.ssh_keys)} for i,o in enumerate(self.observations)]}


@dataclass(frozen=True)
class Change:
    endpoint:str
    kind:str
    codes:tuple[str,...]


@dataclass(frozen=True)
class Comparison:
    before_utc:str
    after_utc:str
    changes:tuple[Change,...]

    def to_json(self)->str:
        """Shareable comparison: aliases, hosts, addresses and fingerprints omitted."""
        return json.dumps({'schema':1,'before_utc':self.before_utc,'after_utc':self.after_utc,'changes':[{'endpoint':f'endpoint-{i+1}','kind':c.kind,'codes':c.codes} for i,c in enumerate(self.changes)]},indent=2)


class Cancelled(Exception):pass


def public_ip(value:str)->bool:
    if not isinstance(value,str) or '%' in value:return False
    try:
        ip=ipaddress.ip_address(value)
        # is_global alone permits multicast in some Python versions.
        if ip.version==6 and ip.ipv4_mapped is not None:return public_ip(str(ip.ipv4_mapped))
        return ip.is_global and not (ip.is_multicast or ip.is_unspecified or ip.is_loopback or ip.is_link_local or ip.is_reserved or getattr(ip,'is_site_local',False))
    except ValueError:return False


def normalize_host(host:str)->str:
    host=host.strip().rstrip('.')
    if not host or len(host)>253 or any(c in host for c in '/\\@?#%[]'):
        raise ValueError('Enter public hostname or IP address, not credentials or URL paths')
    try:
        if ipaddress.ip_address(host):
            if not public_ip(host):raise ValueError('Non-public IP address is not allowed')
            return str(ipaddress.ip_address(host))
    except ValueError as exc:
        if 'Non-public' in str(exc):raise
    if ':' in host:raise ValueError('Invalid IP or hostname')
    try:host=host.encode('idna').decode('ascii').lower()
    except UnicodeError as exc:raise ValueError('Invalid hostname') from exc
    if len(host)>253 or '.' not in host or not all(HOST_LABEL.fullmatch(v) for v in host.split('.')):raise ValueError('Public fully qualified hostname required')
    if host=='localhost' or host.endswith(('.localhost','.local','.internal','.home','.lan')):raise ValueError('Local hostname is not allowed')
    return host


def parse_endpoint(kind:str,text:str,default_alias:str|None=None)->Endpoint:
    if kind not in KINDS:raise ValueError('Unsupported protocol')
    alias,sep,address=text.strip().partition('=')
    if not sep:address=alias;alias=default_alias or kind+'-1'
    if not ALIAS_PATTERN.fullmatch(alias):raise ValueError('Alias must be 1–48 ASCII letters/digits/dot/underscore/hyphen')
    address=address.strip();port=DEFAULT_PORT[kind]
    if kind=='dns':return Endpoint(alias,kind,normalize_host(address),0)
    if address.startswith('['):
        close=address.find(']')
        if close<0:raise ValueError('Unclosed IPv6 address')
        host=address[1:close];rest=address[close+1:]
        if rest:
            if not rest.startswith(':') or not rest[1:].isdigit():raise ValueError('Invalid port')
            port=int(rest[1:])
    elif address.count(':')==1:
        host,p=address.rsplit(':',1)
        if not p.isdigit():raise ValueError('Invalid port')
        port=int(p)
    else:host=address
    if not 1<=port<=65535:raise ValueError('Port must be 1–65535')
    return Endpoint(alias,kind,normalize_host(host),port)


def validate_endpoints(endpoints:list[Endpoint]|tuple[Endpoint,...])->None:
    if not 1<=len(endpoints)<=MAX_ENDPOINTS:raise ValueError(f'Provide 1–{MAX_ENDPOINTS} explicit endpoints')
    aliases=set()
    for e in endpoints:
        if not ALIAS_PATTERN.fullmatch(e.alias) or e.alias in aliases:raise ValueError('Aliases must be unique')
        aliases.add(e.alias)
        if normalize_host(e.host)!=e.host:raise ValueError('Endpoint host must be canonical')
        if e.kind not in KINDS or e.kind=='dns' and e.port!=0 or e.kind!='dns' and not 1<=e.port<=65535:raise ValueError('Invalid protocol/port')


def run_command(args:list[str],timeout:float)->subprocess.CompletedProcess|None:
    try:return subprocess.run(args,capture_output=True,stdin=subprocess.DEVNULL,text=True,errors='replace',timeout=timeout,shell=False)
    except (OSError,subprocess.TimeoutExpired):return None


def resolve_child(host:str)->None:
    try:
        values=socket.getaddrinfo(host,None,type=socket.SOCK_STREAM)
        print(json.dumps({'addresses':list(dict.fromkeys(v[4][0] for v in values))[:16]}))
    except socket.gaierror:print(json.dumps({'error':'dns_failed'}))
    except OSError:print(json.dumps({'error':'dns_failed'}))


def resolve_host(host:str,timeout:float)->tuple[str,tuple[str,...]]:
    try:ipaddress.ip_address(host);return ('literal_ip',(host,)) if public_ip(host) else ('non_public_blocked',())
    except ValueError:pass
    result=run_command([sys.executable,'-m','serverpassport','--_resolve',host],timeout)
    if not result or result.returncode!=0:return 'dns_unknown',()
    try:
        data=json.loads(result.stdout);raw=data.get('addresses',[])
        public=tuple(sorted({str(ipaddress.ip_address(v)) for v in raw if isinstance(v,str) and public_ip(v)}))
        if public:return ('resolved_partial_non_public' if len(public)<len(raw) else 'resolved'),public
        if raw:return 'non_public_blocked',()
    except (ValueError,TypeError,AttributeError):return 'dns_unknown',()
    return 'dns_failed',()


def _status_line(conn,deadline:float)->int|None:
    data=bytearray()
    while b'\r\n' not in data and len(data)<4096:
        if time.monotonic()>=deadline:raise TimeoutError()
        conn.settimeout(max(.05,deadline-time.monotonic()))
        packet=conn.recv(1024)
        if not packet:break
        data.extend(packet)
    if b'\r\n' not in data:return None
    m=re.fullmatch(rb'HTTP/1\.[01] ([1-5][0-9][0-9])(?: [^\r\n]*)?',bytes(data).split(b'\r\n',1)[0])
    return int(m.group(1)) if m else None


def https_probe(e:Endpoint,addresses:tuple[str,...],timeout:float)->tuple[str,str|None,str|None,int|None]:
    # Probe one public vetted address only; do not silently fail over to another server.
    candidates=[a for a in addresses if public_ip(a)]
    if not candidates:return 'no_public_address',None,None,None
    address=candidates[0];deadline=time.monotonic()+timeout
    fingerprint=expiry=None
    try:
        with socket.create_connection((address,e.port),timeout=timeout) as raw:
            raw.settimeout(max(.05,deadline-time.monotonic()))
            with ssl.create_default_context().wrap_socket(raw,server_hostname=e.host) as tls:
                fingerprint=hashlib.sha256(tls.getpeercert(binary_form=True)).hexdigest()
                values=tls.getpeercert();expires=values.get('notAfter')
                if expires:expiry=datetime.fromtimestamp(ssl.cert_time_to_seconds(expires),timezone.utc).isoformat()
                host=f'[{e.host}]' if ':' in e.host else e.host
                if e.port!=443:host+=f':{e.port}'
                tls.settimeout(max(.05,deadline-time.monotonic()))
                tls.sendall(f'HEAD / HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\nUser-Agent: ServerPassport/0.1\r\n\r\n'.encode('ascii'))
                status=_status_line(tls,deadline)
                return ('https_response' if status else 'http_unknown'),fingerprint,expiry,status
    except ssl.SSLCertVerificationError:return 'tls_certificate_rejected',None,None,None
    except ssl.SSLError:return 'tls_error',fingerprint,expiry,None
    except (socket.timeout,TimeoutError):return 'timeout',fingerprint,expiry,None
    except ConnectionRefusedError:return 'connection_refused',fingerprint,expiry,None
    except (OSError,ValueError):return 'connection_or_http_error',fingerprint,expiry,None


def parse_keyscan(output:str)->tuple[str,...]:
    keys=set()
    for line in output.splitlines():
        if line.startswith('#'):continue
        parts=line.split()
        if len(parts)!=3:continue
        algorithm,blob=parts[1:]
        if algorithm not in ('ssh-ed25519','ssh-rsa','ecdsa-sha2-nistp256','ecdsa-sha2-nistp384','ecdsa-sha2-nistp521'):continue
        try:
            data=base64.b64decode(blob,validate=True)
            if len(data)<8 or len(data)>16384:continue
            # SSH public blob starts with a length-prefixed algorithm string.
            n=int.from_bytes(data[:4],'big');
            if n>len(data)-4 or data[4:4+n].decode('ascii')!=algorithm:continue
            # Reject bare algorithm-only or malformed trailing length-prefixed values.
            pos=4+n; fields=[]
            while pos<len(data):
                if pos+4>len(data):raise ValueError('truncated field')
                length=int.from_bytes(data[pos:pos+4],'big');pos+=4
                if length<=0 or pos+length>len(data):raise ValueError('invalid field')
                fields.append(data[pos:pos+length]);pos+=length
            if algorithm=='ssh-ed25519' and (len(fields)!=1 or len(fields[0])!=32):continue
            if algorithm=='ssh-rsa' and len(fields)!=2:continue
            if algorithm.startswith('ecdsa-') and (len(fields)!=2 or fields[0].decode('ascii')!=algorithm.removeprefix('ecdsa-sha2-')):continue
            digest=base64.b64encode(hashlib.sha256(data).digest()).decode('ascii').rstrip('=')
            keys.add(f'{algorithm} SHA256:{digest}')
        except (ValueError,UnicodeError):continue
    return tuple(sorted(keys))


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


def ssh_keyscan_executable(windows:bool|None=None)->str|None:
    if windows is None:windows=os.name=="nt"
    if not windows:return 'ssh-keyscan'
    directory=windows_system_directory()
    return ntpath.join(directory,'OpenSSH','ssh-keyscan.exe') if directory else None


def ssh_probe(e:Endpoint,addresses:tuple[str,...],timeout:float)->tuple[str,tuple[str,...]]:
    candidates=[a for a in addresses if public_ip(a)]
    if not candidates:return 'no_public_address',()
    address=candidates[0]
    # keyscan only observes advertised public host keys. No SSH login and no known_hosts writes.
    executable=ssh_keyscan_executable()
    if not executable:return 'keyscan_unavailable_or_timeout',()
    result=run_command([executable,'-6' if ':' in address else '-4','-T',str(max(1,int(timeout))),'-p',str(e.port),'-t','ed25519,ecdsa,rsa',address],timeout+1)
    if result is None:return 'keyscan_unavailable_or_timeout',()
    keys=parse_keyscan(result.stdout)
    return ('ssh_keys_observed_unverified',keys) if keys else ('ssh_keys_not_observed',())


def capture(endpoints:list[Endpoint]|tuple[Endpoint,...],timeout:float=5,resolver:Callable=resolve_host,tls:Callable=https_probe,ssh:Callable=ssh_probe,cancelled:Callable[[],bool]=lambda:False,progress:Callable[[str,str],None]=lambda a,b:None)->Snapshot:
    validate_endpoints(endpoints)
    if not 1<=timeout<=15:raise ValueError('Timeout must be 1–15 seconds')
    observations=[]
    for e in endpoints:
        if cancelled():raise Cancelled()
        progress(e.alias,'dns');dns,addresses=resolver(e.host,timeout)
        # Defend against malformed/injected resolver output; never probe non-public addresses.
        addresses=tuple(sorted(set(a for a in addresses if public_ip(a))))[:16]
        if cancelled():raise Cancelled()
        if e.kind=='dns':o=Observation(e,dns,addresses,'dns_only')
        elif not addresses:o=Observation(e,dns,(),'no_public_address')
        elif e.kind=='https':
            progress(e.alias,'https');state,fp,expiry,status=tls(e,addresses,timeout);o=Observation(e,dns,addresses,state,fp,expiry,status,tested_address=addresses[0])
        else:
            progress(e.alias,'ssh');state,keys=ssh(e,addresses,timeout);o=Observation(e,dns,addresses,state,ssh_keys=keys,tested_address=addresses[0])
        observations.append(o)
    if cancelled():raise Cancelled()
    return Snapshot(datetime.now(timezone.utc).isoformat(),tuple(observations))


def compare(before:Snapshot,after:Snapshot)->Comparison:
    old={o.endpoint.alias:o for o in before.observations};new={o.endpoint.alias:o for o in after.observations};changes=[]
    for alias in sorted(old.keys()|new.keys()):
        a,b=old.get(alias),new.get(alias)
        if a is None:changes.append(Change(alias,b.endpoint.kind,('endpoint_added',)));continue
        if b is None:changes.append(Change(alias,a.endpoint.kind,('endpoint_removed',)));continue
        codes=[]
        if a.endpoint.kind!=b.endpoint.kind:
            changes.append(Change(alias,b.endpoint.kind,('protocol_changed_not_comparable',)));continue
        if a.endpoint.host!=b.endpoint.host or a.endpoint.port!=b.endpoint.port:codes.append('endpoint_target_changed')
        if a.dns_state!=b.dns_state:codes.append('dns_state_changed')
        if a.addresses and b.addresses and set(a.addresses)!=set(b.addresses):codes.append('resolved_addresses_changed')
        if bool(a.addresses)!=bool(b.addresses):codes.append('dns_address_visibility_changed')
        if a.probe_state!=b.probe_state:codes.append('probe_state_changed')
        if a.tested_address and b.tested_address and a.tested_address!=b.tested_address:codes.append('sampled_address_changed')
        if a.cert_sha256 and b.cert_sha256 and a.cert_sha256!=b.cert_sha256:codes.append('verified_certificate_changed')
        elif bool(a.cert_sha256)!=bool(b.cert_sha256):codes.append('certificate_visibility_changed')
        if a.cert_expiry and b.cert_expiry and a.cert_expiry!=b.cert_expiry:codes.append('certificate_expiry_changed')
        if a.http_status!=b.http_status:codes.append('http_status_changed')
        if a.ssh_keys and b.ssh_keys and set(a.ssh_keys)!=set(b.ssh_keys):codes.append('ssh_observed_keys_changed_verify_out_of_band')
        elif bool(a.ssh_keys)!=bool(b.ssh_keys):codes.append('ssh_key_visibility_changed')
        if not codes:
            codes.append('same_observations' if b.probe_state in ('https_response','ssh_keys_observed_unverified','dns_only') and b.addresses else 'no_new_evidence')
        if b.endpoint.kind=='ssh':codes.append('ssh_observation_not_identity_verification')
        changes.append(Change(alias,b.endpoint.kind,tuple(codes)))
    return Comparison(before.captured_utc,after.captured_utc,tuple(changes))

DNS_STATES={'literal_ip','resolved','resolved_partial_non_public','dns_unknown','dns_failed','non_public_blocked'}
PROBE_STATES={'not_run','dns_only','no_public_address','https_response','http_unknown','tls_certificate_rejected','tls_error','timeout','connection_refused','connection_or_http_error','keyscan_unavailable_or_timeout','ssh_keys_observed_unverified','ssh_keys_not_observed'}
KEY_PATTERN=re.compile(r'^(?:ssh-ed25519|ssh-rsa|ecdsa-sha2-nistp(?:256|384|521)) SHA256:[A-Za-z0-9+/]{43}$')


def _timestamp(value: str) -> str:
    if not isinstance(value,str) or len(value)>40:raise ValueError('Invalid timestamp')
    stamp=datetime.fromisoformat(value)
    if stamp.tzinfo is None:raise ValueError('UTC timestamp required')
    return stamp.astimezone(timezone.utc).isoformat()


def validate_observation_consistency(kind,host,dns,addresses,state,fp,expiry,http_status,keys,tested):
    if dns in ('resolved','resolved_partial_non_public','literal_ip') and not addresses:
        raise ValueError('Successful DNS state requires observed addresses')
    if dns in ('dns_unknown','dns_failed','non_public_blocked') and addresses:
        raise ValueError('Unsuccessful DNS state cannot contain addresses')
    if dns=='literal_ip' and (set(addresses)!={host} or not public_ip(host)):
        raise ValueError('Literal-address observation is inconsistent')
    if state=='no_public_address' and (addresses or tested is not None):
        raise ValueError('No-address state cannot contain sampled addresses')
    if state not in ('not_run','dns_only','no_public_address') and (not addresses or tested is None):
        raise ValueError('Probe observation requires a sampled public address')
    if kind=='dns':
        if state not in ('dns_only','not_run') or tested is not None or fp or expiry or http_status is not None or keys:
            raise ValueError('Inconsistent DNS-only observation')
    elif kind=='https':
        allowed=('not_run','no_public_address','https_response','http_unknown','tls_certificate_rejected','tls_error','timeout','connection_refused','connection_or_http_error')
        if state not in allowed or keys:raise ValueError('Inconsistent HTTPS observation')
        if state=='https_response' and (fp is None or http_status is None):
            raise ValueError('HTTPS response requires recorded certificate fingerprint and HTTP status')
        if state=='http_unknown' and fp is None:
            raise ValueError('TLS-verified HTTP-unknown state requires a certificate fingerprint')
        if state!='https_response' and http_status is not None:
            raise ValueError('HTTP status inconsistent with probe state')
        if expiry is not None and fp is None:raise ValueError('Certificate expiry requires a fingerprint')
        if state in ('tls_certificate_rejected','connection_refused','not_run','no_public_address') and fp is not None:
            raise ValueError('Certificate fingerprint inconsistent with failed/not-run probe')
    elif kind=='ssh':
        allowed=('not_run','no_public_address','keyscan_unavailable_or_timeout','ssh_keys_observed_unverified','ssh_keys_not_observed')
        if state not in allowed or fp is not None or expiry is not None or http_status is not None:
            raise ValueError('Inconsistent SSH observation')
        if (state=='ssh_keys_observed_unverified')!=bool(keys):
            raise ValueError('SSH observed-key state inconsistent with fingerprints')


def load_snapshot(path: str|Path)->Snapshot:
    """Strictly load inert JSON; snapshots cannot execute commands or change targets."""
    with Path(path).open('rb') as handle: raw=handle.read(MAX_SNAPSHOT_BYTES+1)
    if len(raw)>MAX_SNAPSHOT_BYTES:raise ValueError('Snapshot too large')
    try:
        data=json.loads(raw)
        if data['schema']!=1:raise ValueError('Unsupported snapshot schema')
        rows=data['observations']
        if not isinstance(rows,list) or not 1<=len(rows)<=MAX_ENDPOINTS:raise ValueError('Invalid observation count')
        observations=[]
        for row in rows:
            x=row['endpoint'];kind=x['kind'];alias=x['alias'];host=normalize_host(x['host']);port=x['port']
            if not isinstance(alias,str) or not isinstance(kind,str) or type(port)!=int:raise ValueError('Invalid endpoint')
            e=Endpoint(alias,kind,host,port)
            if row['dns_state'] not in DNS_STATES or row['probe_state'] not in PROBE_STATES:raise ValueError('Invalid state')
            addresses=row['addresses'];keys=row.get('ssh_keys',[])
            if not isinstance(addresses,list) or len(addresses)>16 or not all(isinstance(a,str) and public_ip(a) for a in addresses):raise ValueError('Invalid address list')
            if not isinstance(keys,list) or len(keys)>16 or not all(isinstance(k,str) and KEY_PATTERN.fullmatch(k) for k in keys):raise ValueError('Invalid key fingerprint list')
            tested=row.get('tested_address')
            if tested is not None and tested not in addresses:raise ValueError('Invalid sampled address')
            fp=row.get('cert_sha256');expiry=row.get('cert_expiry');http_status=row.get('http_status')
            if fp is not None and (not isinstance(fp,str) or not re.fullmatch('[a-f0-9]{64}',fp)):raise ValueError('Invalid certificate fingerprint')
            if http_status is not None and (type(http_status)!=int or not 100<=http_status<=599):raise ValueError('Invalid HTTP status')
            validate_observation_consistency(kind,host,row['dns_state'],addresses,row['probe_state'],fp,expiry,http_status,keys,tested)
            observations.append(Observation(e,row['dns_state'],tuple(sorted(set(addresses))),row['probe_state'],fp,_timestamp(expiry) if expiry else None,http_status,tuple(sorted(set(keys))),tested))
        validate_endpoints([o.endpoint for o in observations])
        return Snapshot(_timestamp(data['captured_utc']),tuple(observations))
    except (KeyError,TypeError,AttributeError,UnicodeError) as exc:raise ValueError('Invalid snapshot schema') from exc


def save_snapshot(path: str|Path,snapshot:Snapshot)->None:
    # Full snapshots are private evidence. Refuse accidental overwrite.
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w',encoding='utf-8') as handle:handle.write(snapshot.to_json()+'\n')
