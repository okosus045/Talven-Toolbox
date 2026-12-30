"""Read-only local EML structure audit with bounded parser worker."""
from __future__ import annotations
import json
import os
import stat
import subprocess
import sys
import threading
import time
from pathlib import Path

MAX_SIZE=16*1024*1024
MAX_STDOUT=4*1024*1024
MAX_STDERR=128*1024
class Cancelled(RuntimeError):pass

def bounded_run(command,timeout=30,event=None,stdout_limit=MAX_STDOUT,stderr_limit=MAX_STDERR):
    if not 1<=timeout<=60:raise ValueError("Timeout must be between 1 and 60 seconds")
    if event is not None and event.is_set():raise Cancelled("Audit cancelled")
    stdout=bytearray();stderr=bytearray();overflow=threading.Event()
    with subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)) as proc:
        def drain(pipe,output,limit):
            try:
                while True:
                    data=pipe.read(8192)
                    if not data:break
                    remaining=limit-len(output)
                    if len(data)>remaining:output.extend(data[:remaining]);overflow.set();break
                    output.extend(data)
            except OSError:overflow.set()
        threads=[threading.Thread(target=drain,args=(proc.stdout,stdout,stdout_limit),daemon=True),threading.Thread(target=drain,args=(proc.stderr,stderr,stderr_limit),daemon=True)]
        for t in threads:t.start()
        deadline=time.monotonic()+timeout
        try:
            while proc.poll() is None or any(t.is_alive() for t in threads):
                if event is not None and event.is_set():raise Cancelled("Audit cancelled")
                if overflow.is_set():raise RuntimeError("Parser output exceeds safe limit")
                if time.monotonic()>=deadline:raise RuntimeError("EML audit timed out; result incomplete")
                time.sleep(0.03)
            if overflow.is_set():raise RuntimeError("Parser output exceeds safe limit")
        except BaseException:
            if proc.poll() is None:proc.kill()
            proc.wait()
            for t in threads:t.join(timeout=1)
            raise
        return int(proc.returncode),bytes(stdout)

def inspect(path:Path,timeout=30,event=None,include_filenames=False):
    p=Path(os.path.abspath(path));st=p.lstat()
    if not stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode) or getattr(st,"st_file_attributes",0)&getattr(stat,"FILE_ATTRIBUTE_REPARSE_POINT",0x400):
        raise ValueError("Select a regular local EML file, not a link/reparse point")
    if p.suffix.lower()!=".eml":raise ValueError("Choose an .eml file")
    if st.st_size>MAX_SIZE:raise ValueError("EML exceeds 16 MiB")
    worker=Path(__file__).with_name("worker.py").resolve()
    rc,output=bounded_run([sys.executable,"-I",str(worker),str(p),"1" if include_filenames else "0"],float(timeout),event)
    if rc!=0:raise RuntimeError("EML parser worker failed; result incomplete")
    after=p.stat()
    if (st.st_size,st.st_mtime_ns,st.st_ino)!=(after.st_size,after.st_mtime_ns,after.st_ino):raise RuntimeError("EML changed during audit")
    report=json.loads(output.decode("ascii"))
    if not isinstance(report,dict) or report.get("schema")!=1:raise RuntimeError("Invalid parser report")
    report["warning"]="This is a MIME/header structure inspection only. Authentication results are unverified claims; not sender verification or malware scanning."
    return report

def render(report):
    lines=[f"MailInspect | {report['status']}",f"File bytes: {report['file_size']:,} | MIME parts: {report['part_count']} | Attachments/named parts: {report['attachment_count']}",
           "Header counts: "+(", ".join(f"{k}={v}" for k,v in report["header_counts"].items()) or "none"),
           "Filename mode: "+("explicitly revealed" if report["filename_disclosure"] else "redacted")]
    for part in report["parts"]:
        lines.append(f"Part {part['part']}: {part['mime_type']} / {part['transfer_encoding']} / attachment={part['attachment']} / extension={part['extension_hint'] or '—'}")
        if "filename" in part:lines.append("  Filename: "+part["filename"])
        if "encoded_payload_bytes_approx" in part:lines.append(f"  encoded payload bytes approx: {part['encoded_payload_bytes_approx']}; base64 decoded estimate: {part['base64_decoded_bytes_estimate']}")
    for claim in report["auth_claims"]:lines.append(f"UNVERIFIED CLAIM: {claim['header']} {claim['method']}={claim['claimed_result']}")
    for f in report["findings"]:lines.append(f"[{f['severity'].upper()}] {f.get('part','')} {f['message']}")
    if report["partial"]:lines.append("Partial audit: some structure not inspected.")
    lines.append(report["warning"])
    return "\n".join(lines)+"\n"

def save_new(report,path):
    content=json.dumps(report,ensure_ascii=True,indent=2,allow_nan=False)+"\n"
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,"w",encoding="utf-8",newline="\n") as out:out.write(content)
    except BaseException:
        path.unlink(missing_ok=True);raise
