"""Read-only local TCP listener / UDP bound socket observations. No probes."""
from __future__ import annotations

from datetime import datetime,timezone
import ipaddress
import json
from pathlib import Path
import re
import socket
import sys
import unicodedata

import psutil

MAX_PORTS=128
MAX_CONNECTIONS=50_000


def parse_ports(text):
    if not isinstance(text,str) or len(text)>2000:raise ValueError("invalid port selection")
    ports=set()
    for part in re.split(r"[,\s]+",text.strip()):
        if not part:continue
        if re.fullmatch(r"[0-9]{1,5}",part):
            a=b=int(part)
        elif re.fullmatch(r"[0-9]{1,5}-[0-9]{1,5}",part):
            a,b=map(int,part.split("-"))
        else:raise ValueError("use ports or short ranges, e.g. 80,443,8000-8005")
        if not 1<=a<=b<=65535 or b-a+1>MAX_PORTS:raise ValueError("invalid or excessive port range")
        ports.update(range(a,b+1))
        if len(ports)>MAX_PORTS:raise ValueError("select at most 128 ports")
    if not ports:raise ValueError("select at least one local port")
    return sorted(ports)


def safe_name(name):
    if not isinstance(name,str):return None
    base=name.replace("\\","/").rsplit("/",1)[-1]
    result="".join(ch for ch in base if unicodedata.category(ch)[0]!="C").strip()[:128]
    return result or None


def owner(pid):
    if type(pid) is not int or pid<=0:return None,"unavailable"
    if sys.platform.startswith("linux"):
        # psutil.name() can read cmdline to expand truncated POSIX names.
        # comm is the explicit kernel process label only (may be truncated).
        try:
            with Path(f"/proc/{pid}/comm").open("rb") as f:
                name=safe_name(f.read(256).decode("utf-8","replace").rstrip("\n"))
            return name,"observed" if name else "unavailable"
        except PermissionError:return None,"permission_denied"
        except FileNotFoundError:return None,"process_gone_or_reused"
        except OSError:return None,"unavailable"
    if os.name!="nt":return None,"unavailable"
    try:
        # Windows psutil name does not perform the POSIX cmdline expansion.
        return safe_name(psutil.Process(pid).name()),"observed"
    except psutil.AccessDenied:return None,"permission_denied"
    except psutil.NoSuchProcess:return None,"process_gone_or_reused"
    except (OSError,psutil.Error):return None,"unavailable"


def address_scope(host):
    if not isinstance(host,str):return None,"unknown"
    # IPv6 scope IDs may contain interface names; omit them from output.
    raw=host.split("%",1)[0]
    try:a=ipaddress.ip_address(raw)
    except ValueError:return None,"unknown"
    mapped=getattr(a,"ipv4_mapped",None)
    kind="wildcard" if a.is_unspecified else "loopback" if a.is_loopback or (mapped and mapped.is_loopback) else "specific_address"
    return str(a),kind


def local_fields(conn):
    # Never inspect raddr or any remote endpoint.
    bound=conn.laddr
    if not bound:return None,None
    try:host,port=bound.ip,bound.port
    except AttributeError:
        try:host,port=bound[0],bound[1]
        except (IndexError,TypeError):return None,None
    if type(port) is not int:return None,None
    return host,port


def inspect(ports,protocol="both",*,connection_reader=psutil.net_connections,owner_reader=owner,max_connections=MAX_CONNECTIONS):
    if isinstance(ports,str):ports=parse_ports(ports)
    else:
        ports=sorted(set(ports))
        if not ports or len(ports)>MAX_PORTS or any(type(p)is not int or not 1<=p<=65535 for p in ports):raise ValueError("invalid port selection")
    if protocol not in ("tcp","udp","both"):raise ValueError("protocol must be tcp, udp or both")
    if type(max_connections) is not int or max_connections<1:raise ValueError("invalid observation limit")
    selected=set(ports)
    protocols=["tcp","udp"] if protocol=="both" else [protocol]
    queries={};rows=[];owners={}
    for proto in protocols:
        found={p:[] for p in selected};seen={p:set() for p in selected}
        complete=True;query_reason=None
        try:
            records=connection_reader(kind=proto)
        except psutil.AccessDenied:records=[];complete=False;query_reason="permission_denied"
        except (OSError,psutil.Error,NotImplementedError):records=[];complete=False;query_reason="source_unavailable"
        for idx,c in enumerate(records):
            if idx>=max_connections:
                complete=False;query_reason="observation_limit";break
            # TCP connected sockets are not listeners. UDP bound sockets are
            # reported as bound, not claimed to be listening or reachable.
            if proto=="tcp" and c.status!=psutil.CONN_LISTEN:continue
            if proto=="udp" and c.type!=socket.SOCK_DGRAM:continue
            if proto=="tcp" and c.type!=socket.SOCK_STREAM:continue
            host,port=local_fields(c)
            if port not in selected:continue
            family="IPv4" if c.family==socket.AF_INET else "IPv6" if c.family==socket.AF_INET6 else "unknown"
            address,scope=address_scope(host)
            pid=c.pid if type(c.pid)is int and c.pid>0 else None
            if pid is not None:
                if pid not in owners:
                    try:
                        name,state=owner_reader(pid)
                        name=safe_name(name)
                        if state=="observed" and not name:state="unavailable"
                        owners[pid]=(name,state)
                    except (OSError,psutil.Error):owners[pid]=(None,"unavailable")
                name,state=owners[pid]
            else:name=None;state="pid_unavailable"
            entry={"family":family,"local_address":address,"scope":scope,
                   "socket_type":"TCP listener" if proto=="tcp" else "UDP bound",
                   "pid":pid,"process_name":name,"owner_status":state}
            # psutil may expose duplicate handles; deduplicate exact observations,
            # not distinct processes or addresses. Socket counts are not FD counts.
            key=tuple(entry.values())
            if key not in seen[port]:seen[port].add(key);found[port].append(entry)
        queries[proto]={"returned":query_reason is None,"limit_or_error":query_reason,
                        "coverage":"OS snapshot only; permission-related omissions may occur"}
        for port in ports:
            sockets=sorted(found[port],key=lambda x:(x["family"],x["local_address"] or "",x["pid"] if x["pid"] is not None else -1))
            status="observed" if sockets else ("not_observed" if complete else "query_unavailable_or_partial")
            rows.append({"protocol":proto,"port":port,"status":status,"query_partial":not complete,"sockets":sockets})
    return {"schema":1,"kind":"local_port_observation","captured_utc":datetime.now(timezone.utc).isoformat(),
            "selected_ports":ports,"protocols":protocols,"queries":queries,"ports":rows,
            "notes":["Read-only OS socket snapshot. No connects, remote scans, binding, DNS, killing or firewall changes.",
                     "TCP: listening sockets only. UDP: bound sockets, not proof of an incoming service.",
                     "Not observed is not free/available. Permissions, races, hidden entries and OS differences may omit sockets.",
                     "Wildcard is any local address on that family; IPv6 dual-stack behavior, firewall/NAT/internet reachability unknown.",
                     "PID/basename or Linux comm label is a best-effort snapshot clue; process exit/reuse may invalidate it.",
                     "No remote endpoint fields, connection payloads, user names, command lines or executable paths are read into report."]}


def redacted(report):
    result={k:v for k,v in report.items() if k!="ports"}
    result["kind"]="local_port_observation_redacted"
    rows=[]
    for row in report["ports"]:
        new={k:v for k,v in row.items() if k!="sockets"}
        new["sockets"]=[{k:v for k,v in s.items() if k not in ("local_address","pid","process_name")} for s in row["sockets"]]
        rows.append(new)
    result["ports"]=rows
    return result


def describe(report):
    lines=[]
    for r in report["ports"]:
        lines.append(f'{r["protocol"].upper()} {r["port"]}: {r["status"]}'+(" (partial query)" if r["query_partial"] else ""))
        for s in r["sockets"]:
            owner=f'{s.get("process_name") or "owner unknown"} [{s.get("pid") if s.get("pid") is not None else "?"}]' if "pid" in s else "owner redacted"
            lines.append(f'  {s["family"]} {s.get("local_address") or "address redacted/unknown"} ({s["scope"]}) | {owner} | {s["owner_status"]}')
    lines.append("Not observed does not mean available; no network probes performed.")
    return "\n".join(lines)


def write_report(report,path):
    with Path(path).open("x",encoding="utf-8") as f:json.dump(report,f,indent=2,ensure_ascii=False);f.write("\n")
