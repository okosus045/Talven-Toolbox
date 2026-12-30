"""FFprobe metadata intake with conservative diagnostics and bounded process IO."""
from __future__ import annotations

import json
import math
import os
import stat
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

DEMUXERS={
    ".mp4":"mov",".m4v":"mov",".m4a":"mov",".mov":"mov",".3gp":"mov",".3g2":"mov",
    ".mkv":"matroska",".webm":"matroska",".avi":"avi",
    ".wav":"wav",".flac":"flac",".mp3":"mp3",".ogg":"ogg",".oga":"ogg",".opus":"ogg",
    ".aac":"aac",".aiff":"aiff",".aif":"aiff",".wma":"asf",".wmv":"asf",
    ".flv":"flv",".ts":"mpegts",".m2ts":"mpegts",
}
MAX_STDOUT=2*1024*1024
MAX_STDERR=256*1024
MAX_STREAMS=128
SHOW_ENTRIES=("format=format_name,duration,size,bit_rate,start_time:"
              "stream=index,codec_type,codec_name,profile,width,height,pix_fmt,color_space,color_transfer,color_primaries,"
              "r_frame_rate,avg_frame_rate,duration,sample_rate,channels,channel_layout,bit_rate,nb_frames,field_order,nb_read_packets:"
              "stream_side_data=rotation:stream_tags=rotate")
class Cancelled(RuntimeError):pass

def safe_text(value:Any,limit=120)->str|None:
    if not isinstance(value,str):return None
    if len(value)>limit:return None
    if any(not c.isprintable() for c in value):return None
    return value

def numeric(value:Any,integer=False,minimum=0,maximum=1e16):
    if isinstance(value,bool):return None
    try:
        n=int(value) if integer else float(value)
        if not math.isfinite(n) or not minimum<=n<=maximum:return None
        return n
    except (ValueError,TypeError,OverflowError):return None

def rate(value:Any)->float|None:
    try:
        num,den=value.split("/")
        if float(den)==0:return None
        result=float(num)/float(den)
        return result if math.isfinite(result) and 0<=result<=10000 else None
    except (AttributeError,ValueError,ZeroDivisionError,OverflowError):return None

def normalize(raw:Any,size:int,extension:str,packet_check=False,diagnostics=False)->dict[str,Any]:
    if not isinstance(raw,dict):raise ValueError("Invalid FFprobe metadata")
    streams=raw.get("streams",[])
    if not isinstance(streams,list) or len(streams)>MAX_STREAMS:raise ValueError("Invalid/oversize stream metadata")
    container=raw.get("format",{})
    if not isinstance(container,dict):raise ValueError("Invalid format metadata")
    selected=[]
    for row in streams:
        if not isinstance(row,dict):raise ValueError("Invalid stream metadata")
        stype=safe_text(row.get("codec_type")) or "unknown"
        stream={"index":numeric(row.get("index"),True,0,10000),"type":stype}
        for source,target in (("codec_name","codec"),("profile","profile"),("pix_fmt","pixel_format"),("color_space","color_space"),
                              ("color_transfer","color_transfer"),("color_primaries","color_primaries"),("channel_layout","channel_layout"),("field_order","field_order")):
            val=safe_text(row.get(source))
            if val is not None:stream[target]=val
        for source,target,high in (("width","width",1000000),("height","height",1000000),("channels","channels",1024),
                                   ("sample_rate","sample_rate",10000000),("bit_rate","bit_rate",1e14),("nb_frames","frames",1e16),("nb_read_packets","packets",1e16)):
            val=numeric(row.get(source),True,0,high)
            if val is not None:stream[target]=val
        duration=numeric(row.get("duration"))
        if duration is not None:stream["duration"]=duration
        for source,target in (("avg_frame_rate","average_fps"),("r_frame_rate","reported_fps")):
            fps=rate(row.get(source))
            if fps is not None and fps>0:stream[target]=fps
        rotate=None
        side=row.get("side_data_list",[])
        if isinstance(side,list):
            for item in side[:32]:
                if isinstance(item,dict) and "rotation" in item:
                    rotate=numeric(item["rotation"],False,-36000,36000);break
        if rotate is None and isinstance(row.get("tags"),dict):
            rotate=numeric(row["tags"].get("rotate"),False,-36000,36000)
        if rotate is not None:stream["rotation"]=rotate
        # Drop arbitrary tags, handlers, timecode, filenames and all unknown fields.
        selected.append(stream)
    result={"schema":1,"extension":extension,"file_size":size,"container":safe_text(container.get("format_name")),
            "duration":numeric(container.get("duration")),"bit_rate":numeric(container.get("bit_rate"),True),
            "streams":selected,"probe_mode":"packet walk" if packet_check else "metadata",
            "integrity":"diagnostics reported" if diagnostics else ("packet walk completed" if packet_check else "metadata parsed"),
            "findings":[]}
    findings=result["findings"]
    def add(severity,code,message):findings.append({"severity":severity,"code":code,"message":message})
    if diagnostics:add("warning","probe-diagnostics","FFprobe emitted error-level diagnostics; metadata or packet structure may be incomplete.")
    if not selected:add("risk","no-streams","No streams found.")
    av=[s for s in selected if s["type"] in ("audio","video")]
    if not av:add("warning","no-av","No audio or video stream reported.")
    for st in selected:
        prefix=f"Stream {st['index'] if st['index'] is not None else '?'}: "
        if not st.get("codec"):add("warning","unknown-codec",prefix+"Codec was not identified.")
        if st["type"]=="video":
            if st.get("codec") in {"hevc","av1","vp9","mpeg4","mpeg2video","prores","dnxhd"}:
                add("info","video-compat",prefix+"Codec may require a compatible player/device; universal playback is not implied.")
            if st.get("pixel_format") and st["pixel_format"] not in {"yuv420p","yuvj420p","nv12"}:
                add("info","pixel-format",prefix+"Pixel format may need additional playback support.")
            if st.get("color_transfer") in {"smpte2084","arib-std-b67"}:
                add("info","hdr",prefix+"HDR transfer characteristic reported; display support may be required.")
            if st.get("rotation",0)%360:
                add("info","rotation",prefix+f"Rotation metadata {st['rotation']:g}° may affect display orientation.")
            if not st.get("width") or not st.get("height"):
                add("warning","dimensions",prefix+"Video dimensions unknown.")
        elif st["type"]=="audio":
            if st.get("codec") in {"dts","truehd","eac3","ac3","alac","opus","flac","vorbis"}:
                add("info","audio-compat",prefix+"Audio codec may not be supported by all players.")
            if st.get("channels",0)>2:add("info","multichannel",prefix+"Multichannel audio; player/device handling may differ.")
        if packet_check and st["type"] in ("audio","video") and st.get("packets") in (None,0):
            add("warning","packet-count",prefix+"No positive packet count reported during packet walk.")
    if result["duration"] is None:
        add("info","unknown-duration","Container duration not reported; this is common in some streams and not proof of corruption.")
    if result["duration"]==0 and av:
        add("warning","zero-duration","Reported container duration is zero.")
    return result

def trusted_ffprobe(media:Path)->Path:
    """Search absolute configured PATH locations only. Never search current/media directory."""
    filename="ffprobe.exe" if os.name=="nt" else "ffprobe"
    bypass={Path.cwd().resolve(),media.parent.resolve()}
    for entry in os.environ.get("PATH","").split(os.pathsep):
        path=Path(entry) if entry else None
        if path is None or not path.is_absolute():continue
        try:
            if path.resolve() in bypass:continue
            candidate=path/filename
            if candidate.is_file() and os.access(candidate,os.X_OK):
                resolved=candidate.resolve()
                if resolved.parent in bypass:continue
                return resolved
        except OSError:continue
    raise RuntimeError("FFprobe not found in an absolute trusted PATH directory. Install FFmpeg from a source you trust.")

def input_path(file:Path)->Path:
    p=Path(os.path.abspath(file))
    st=p.lstat()
    if not stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode) or getattr(st,"st_file_attributes",0)&getattr(stat,"FILE_ATTRIBUTE_REPARSE_POINT",0x400):
        raise ValueError("Select a regular local media file, not a link/reparse point.")
    if p.suffix.lower() not in DEMUXERS:raise ValueError("Unsupported extension; playlists and remote references are not supported.")
    if str(p).startswith(("\\\\","//")):raise ValueError("UNC/network file paths are not supported")
    return p

def bounded_run(command:list[str],timeout:float,event:threading.Event|None=None,stdout_limit=MAX_STDOUT,stderr_limit=MAX_STDERR)->tuple[int,bytes,bool]:
    """Drain both pipes concurrently. Stop only the launched child on timeout/cancel/output cap."""
    if not 1<=timeout<=120:raise ValueError("Timeout must be between 1 and 120 seconds")
    if event is not None and event.is_set():raise Cancelled("Inspection cancelled")
    stdout=bytearray();stderr=bytearray();overflow=threading.Event()
    with subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                          creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)) as proc:
        def drain(pipe,output,limit):
            try:
                while True:
                    data=pipe.read(8192)
                    if not data:break
                    remaining=limit-len(output)
                    if len(data)>remaining:
                        output.extend(data[:remaining]);overflow.set();break
                    output.extend(data)
            except OSError:overflow.set()
        threads=[threading.Thread(target=drain,args=(proc.stdout,stdout,stdout_limit),daemon=True),
                 threading.Thread(target=drain,args=(proc.stderr,stderr,stderr_limit),daemon=True)]
        for t in threads:t.start()
        deadline=time.monotonic()+timeout
        try:
            while proc.poll() is None or any(t.is_alive() for t in threads):
                if event is not None and event.is_set():raise Cancelled("Inspection cancelled")
                if overflow.is_set():raise RuntimeError("FFprobe output exceeds safe limit")
                if time.monotonic()>=deadline:raise RuntimeError("FFprobe timed out; inspection incomplete")
                time.sleep(0.03)
            if overflow.is_set():raise RuntimeError("FFprobe output exceeds safe limit")
        except BaseException:
            if proc.poll() is None:proc.kill()
            proc.wait()
            for t in threads:t.join(timeout=1)
            raise
        return int(proc.returncode),bytes(stdout),bool(stderr.strip())

def inspect(file:Path,packet_check=False,timeout=30,event:threading.Event|None=None)->dict[str,Any]:
    p=input_path(file);before=p.stat()
    executable=trusted_ffprobe(p);extension=p.suffix.lower();demuxer=DEMUXERS[extension]
    command=[str(executable),"-v","error","-max_alloc","67108864","-max_streams","128","-protocol_whitelist","file","-format_whitelist",demuxer,
             "-probesize","5000000","-analyzeduration","3000000","-f",demuxer]
    if demuxer=="mov":command.extend(["-enable_drefs","0","-use_absolute_path","0"])
    if packet_check:command.append("-count_packets")
    command.extend(["-show_entries",SHOW_ENTRIES,"-of","json","-i",str(p)])
    rc,output,diagnostics=bounded_run(command,float(timeout),event)
    if rc!=0:raise RuntimeError("FFprobe could not parse the selected file. It may be damaged, unsupported, or mislabeled; no full integrity conclusion.")
    after=p.stat()
    if (before.st_size,before.st_mtime_ns,before.st_ino)!=(after.st_size,after.st_mtime_ns,after.st_ino):
        raise RuntimeError("Media changed during inspection")
    result=normalize(json.loads(output.decode("utf-8")),before.st_size,extension,packet_check,diagnostics)
    result["warning"]="Metadata/packet parsing is not a full decode or a guarantee of playability, safety, or absence of corruption."
    return result

def render(r:dict[str,Any])->str:
    lines=[f"MediaDoctor | {r['container'] or 'unknown'} | {r['probe_mode']}",
           f"Size: {r['file_size']:,} bytes  •  Duration: {r['duration']} sec  •  Bitrate: {r['bit_rate']} bps",
           f"Integrity observation: {r['integrity']}"]
    for s in r["streams"]:
        lines.append(f"Stream {s['index']} | {s['type']} | {s.get('codec','unknown')}")
        for k,v in s.items():
            if k not in {"index","type","codec"}:lines.append(f"  {k}: {v}")
    for f in r["findings"]:lines.append(f"[{f['severity'].upper()}] {f['message']}")
    lines.append(r.get("warning","Metadata results do not prove full integrity."))
    return "\n".join(lines)+"\n"

def save_new(report:dict[str,Any],path:Path):
    content=json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+"\n"
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,"w",encoding="utf-8",newline="\n") as file:file.write(content)
    except BaseException:
        path.unlink(missing_ok=True);raise
