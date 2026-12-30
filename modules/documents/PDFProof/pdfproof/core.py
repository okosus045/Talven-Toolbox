"""Read-only local PDF structure audit with bounded subprocess lifetime and output."""
from __future__ import annotations
import json
import os
import stat
import subprocess
import sys
import threading
import time
from pathlib import Path

MAX_SIZE=64*1024*1024
MAX_STDOUT=2*1024*1024
MAX_STDERR=128*1024
class Cancelled(RuntimeError):pass

def bounded_run(command,timeout=30,event=None,stdout_limit=MAX_STDOUT,stderr_limit=MAX_STDERR):
    if not 1<=timeout<=90:raise ValueError("Timeout must be between 1 and 90 seconds")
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
                if time.monotonic()>=deadline:raise RuntimeError("PDF audit timed out; result incomplete")
                time.sleep(0.03)
            if overflow.is_set():raise RuntimeError("Parser output exceeds safe limit")
        except BaseException:
            if proc.poll() is None:proc.kill()
            proc.wait()
            for t in threads:t.join(timeout=1)
            raise
        return int(proc.returncode),bytes(stdout)

def inspect(path:Path,timeout=30,event=None):
    p=Path(os.path.abspath(path))
    st=p.lstat()
    if not stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode) or getattr(st,"st_file_attributes",0)&getattr(stat,"FILE_ATTRIBUTE_REPARSE_POINT",0x400):
        raise ValueError("Select a regular local PDF file, not a link/reparse point")
    if p.suffix.lower()!=".pdf":raise ValueError("Choose a PDF file")
    if st.st_size>MAX_SIZE:raise ValueError("PDF exceeds the 64 MiB structure-audit limit")
    worker=Path(__file__).with_name("worker.py").resolve()
    rc,output=bounded_run([sys.executable,"-I",str(worker),str(p)],float(timeout),event)
    if rc!=0:raise RuntimeError("PDF parser worker failed; result incomplete")
    after=p.stat()
    if (st.st_size,st.st_mtime_ns,st.st_ino)!=(after.st_size,after.st_mtime_ns,after.st_ino):raise RuntimeError("PDF changed during audit")
    report=json.loads(output.decode("ascii"))
    if not isinstance(report,dict) or report.get("schema")!=1:raise RuntimeError("Invalid parser report")
    report["warning"]="Header and structure observations are not a guarantee of document integrity, safety, printability or compliance."
    return report

def render(report):
    lines=[f"PDFProof | {report['status']} | version {report['pdf_version'] or 'unknown'}",
           f"Size: {report['file_size']:,} bytes  •  Pages: {report['page_count']}  •  Encrypted: {report['encrypted']}",
           f"Metadata keys present: {', '.join(report['metadata_keys']) or 'none reported'}; other key count: {report['other_metadata_key_count']}",
           f"XMP entry present: {report['xmp_present']}  •  Parser diagnostics: {report['parser_diagnostics']}"]
    for row in report["pages"]:
        lines.append(f"Page {row['page']}: {row['displayed_mm'][0]:.2f} × {row['displayed_mm'][1]:.2f} mm • {row['orientation']} • rotate {row['rotation']:g}°")
    for kind in report["attachment_indicators"]:lines.append("Attachment indicator: "+kind)
    for kind in report["action_indicators"]:lines.append("Action indicator: "+kind)
    for f in report["findings"]:lines.append(f"[{f['severity'].upper()}] {f['message']}")
    if report["scan_partial"]:lines.append("Partial audit: some structure was not inspected.")
    lines.append(report["warning"])
    return "\n".join(lines)+"\n"

def save_new(report,path):
    content=json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+"\n"
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,"w",encoding="utf-8",newline="\n") as out:out.write(content)
    except BaseException:
        path.unlink(missing_ok=True);raise
