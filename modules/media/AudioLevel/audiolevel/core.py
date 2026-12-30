"""Streaming local PCM WAV level statistics; no playback, waveform or sample export."""
from __future__ import annotations

from array import array
from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import stat
import struct
import sys
import wave

MAX_FILE=512*1024*1024
MAX_BINS=120
CHUNK_FRAMES=8192


class AudioError(ValueError):pass
class Cancelled(Exception):pass


def reparse(s):return stat.S_ISLNK(s.st_mode) or bool(getattr(s,"st_file_attributes",0)&0x400)


def pcm_header(file,size):
    """Check canonical RIFF/WAVE format tag 1 and exact sample container bits.

    WAVE_FORMAT_EXTENSIBLE valid-bit semantics and float/RF64 are refused rather
    than having their rail counters guessed. Only reads fixed chunk headers.
    """
    file.seek(0)
    head=file.read(12)
    if len(head)!=12 or head[:4]!=b"RIFF" or head[8:]!=b"WAVE":
        raise AudioError("expected canonical little-endian RIFF/WAVE")
    riff_end=8+struct.unpack_from("<I",head,4)[0]
    pos=12;fmt=None
    for _ in range(4096):
        if pos+8>size or pos+8>riff_end:break
        file.seek(pos);raw=file.read(8)
        chunk,length=struct.unpack("<4sI",raw)
        data_start=pos+8
        if chunk==b"fmt ":
            if fmt is not None or length<16 or data_start+16>size:
                raise AudioError("invalid PCM format chunk")
            tag,channels,rate,byte_rate,align,bits=struct.unpack("<HHIIHH",file.read(16))
            if tag!=1 or bits not in (8,16,24,32):
                raise AudioError("only canonical PCM format tag 1, 8/16/24/32 bits supported")
            if not 1<=channels<=8 or not 1<=rate<=384000 or align!=channels*(bits//8) or byte_rate!=rate*align:
                raise AudioError("invalid PCM rate/channels/block alignment")
            fmt=(channels,bits//8,rate,align)
        elif chunk==b"data":
            if fmt is None:raise AudioError("PCM format chunk must precede data")
            file.seek(0)
            return fmt,length,(data_start+length>size or data_start+length>riff_end or length%fmt[3]!=0 or riff_end>size)
        pos=data_start+length+(length&1)
    raise AudioError("missing PCM format/data chunk or chunk limit exceeded")


def decode_pcm(data,width):
    """Integer PCM samples; only retained for one bounded chunk."""
    if width==1:return [b-128 for b in data]
    if width in (2,4):
        values=array("h" if width==2 else "i")
        if values.itemsize==width:
            values.frombytes(data)
            if sys.byteorder!="little":values.byteswap()
            return values
        return [int.from_bytes(data[i:i+width],"little",signed=True) for i in range(0,len(data),width)]
    if width==3:
        result=[]
        for i in range(0,len(data),3):
            n=data[i]|data[i+1]<<8|data[i+2]<<16
            result.append(n-(1<<24) if n&(1<<23) else n)
        return result
    raise AudioError("unsupported PCM sample width")


@dataclass
class Stats:
    count:int=0
    peak:int=0
    square_sum:int=0
    negative_rail:int=0
    positive_rail:int=0

    def add(self,values,scale):
        if not len(values):return
        self.count+=len(values)
        self.peak=max(self.peak,abs(min(values)),abs(max(values)))
        self.square_sum+=sum(v*v for v in values)
        self.negative_rail+=values.count(-scale)
        self.positive_rail+=values.count(scale-1)

    def merge(self,other):
        self.count+=other.count;self.peak=max(self.peak,other.peak);self.square_sum+=other.square_sum
        self.negative_rail+=other.negative_rail;self.positive_rail+=other.positive_rail

    def report(self,scale):
        peak=(20*math.log10(self.peak/scale)) if self.count and self.peak else None
        rms=(10*math.log10(self.square_sum/self.count/(scale*scale))) if self.count and self.square_sum else None
        rail=self.negative_rail+self.positive_rail
        return {"samples":self.count,"peak_dbfs":peak,"rms_dbfs":rms,
                "rail_samples":rail,"negative_rail_samples":self.negative_rail,"positive_rail_samples":self.positive_rail,
                "rail_fraction":rail/self.count if self.count else None}


def aggregate(items):
    total=Stats()
    for x in items:total.merge(x)
    return total


def analyze(path,*,minimum_bin_seconds=1,cancel=lambda:False,progress=lambda done,total:None):
    """Analyze one local WAV file. No audio sample data returned or persisted."""
    if not math.isfinite(minimum_bin_seconds) or not 1<=minimum_bin_seconds<=3600:
        raise AudioError("minimum bin duration must be 1..3600 seconds")
    if cancel():raise Cancelled("analysis cancelled")
    p=Path(path).absolute()
    if p.suffix.lower() not in (".wav",".wave"):raise AudioError("select a PCM WAV file")
    before=p.lstat()
    if reparse(before) or not stat.S_ISREG(before.st_mode):raise AudioError("select a real regular file, not symlink/junction")
    if not 44<=before.st_size<=MAX_FILE:raise AudioError("file size outside supported 44 bytes..512 MiB")
    fd=os.open(p,os.O_RDONLY|getattr(os,"O_BINARY",0)|getattr(os,"O_NOFOLLOW",0)|getattr(os,"O_NONBLOCK",0))
    with os.fdopen(fd,"rb") as f:
        opened=os.fstat(f.fileno())
        if not stat.S_ISREG(opened.st_mode) or (opened.st_dev,opened.st_ino,opened.st_size)!=(before.st_dev,before.st_ino,before.st_size):
            raise AudioError("file changed while opening")
        declared,declared_bytes,header_partial=pcm_header(f,opened.st_size)
        try:
            with wave.open(f,"rb") as wav:
                channels=wav.getnchannels();width=wav.getsampwidth();rate=wav.getframerate();frames=wav.getnframes()
                if wav.getcomptype()!="NONE" or width not in (1,2,3,4):raise AudioError("only integer PCM 8/16/24/32-bit WAV supported")
                if not 1<=channels<=8 or not 1<=rate<=384000:raise AudioError("supported 1..8 channels, 1..384000 Hz")
                if (channels,width,rate)!=(declared[0],declared[1],declared[2]) or frames!=declared_bytes//declared[3]:
                    raise AudioError("inconsistent WAV decoder metadata")
                if frames<0 or frames/rate>4*3600:raise AudioError("duration exceeds 4 hours")
                # Python wave returns data chunk size floor divided by framesize;
                # a declared size beyond physical file is known incomplete.
                physical_truncation=header_partial or frames*channels*width>opened.st_size
                scale=1<<(width*8-1)
                bin_frames=max(1,math.ceil(minimum_bin_seconds*rate),math.ceil(frames/MAX_BINS))
                global_stats=[Stats() for _ in range(channels)]
                bucket=[Stats() for _ in range(channels)]
                bins=[];done=0;bin_start=0;truncated=physical_truncation
                def close_bin():
                    if done<=bin_start:return
                    # Time-binned energy summary only; no waveform or individual amplitudes.
                    bins.append({"start_seconds":bin_start/rate,"end_seconds":done/rate,
                                 "overall":aggregate(bucket).report(scale),
                                 "channels":[x.report(scale) for x in bucket]})
                while done<frames:
                    if cancel():raise Cancelled("analysis cancelled")
                    want=min(CHUNK_FRAMES,frames-done,bin_frames-(done-bin_start))
                    data=wav.readframes(want)
                    block_align=channels*width
                    n=len(data)//block_align
                    if n<want or len(data)%block_align:truncated=True
                    if n==0:break
                    samples=decode_pcm(data[:n*block_align],width)
                    for ch in range(channels):
                        vals=samples[ch::channels]
                        partial=Stats();partial.add(vals,scale)
                        global_stats[ch].merge(partial);bucket[ch].merge(partial)
                    done+=n
                    progress(done,frames)
                    if done-bin_start==bin_frames:
                        close_bin()
                        bucket=[Stats() for _ in range(channels)]
                        bin_start=done
                    if n<want:break
                close_bin()
                if done!=frames:truncated=True
        except (wave.Error,EOFError) as exc:raise AudioError("invalid or unsupported PCM WAV (not an integer PCM stream)") from exc
        after=os.fstat(f.fileno())
        if (opened.st_size,opened.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):raise AudioError("file changed during analysis")
    if cancel():raise Cancelled("analysis cancelled")
    return {"schema":1,"kind":"pcm_wav_level_summary","format":{"channels":channels,"sample_rate_hz":rate,"sample_bits":width*8,
                "declared_frames":frames,"analyzed_frames":done,"declared_duration_seconds":frames/rate,
                "analyzed_duration_seconds":done/rate,"file_bytes":opened.st_size},
            "complete":not truncated,"bin_seconds":bin_frames/rate,"overall":aggregate(global_stats).report(scale),
            "channels":[{"channel":i+1,**x.report(scale)} for i,x in enumerate(global_stats)],"bins":bins,
            "notes":["Integer PCM sample peak and RMS in dBFS, normalized by 2^(bits−1). Null means silence/no sample (never invented zero dBFS).",
                     "Rail samples are values at digital minimum/maximum; they can suggest clipping but do not prove distortion.",
                     "Sample peak only, not true intersample peak, LUFS, perceived loudness, noise or frequency analysis.",
                     "Time bins are aggregate level statistics (normally at least 1 second, max 120), not waveform, phase, pitch, playback or reconstructable audio.",
                     "Incomplete/truncated input statistics cover analyzed frames only. No audio sample data, filenames, paths, recordings or network output."]}


def fmt(value):
    return "−∞ / n/a" if value is None else f"{value:.2f} dBFS"


def describe(report):
    f=report["format"];a=report["overall"]
    lines=[f'{f["channels"]}ch • {f["sample_rate_hz"]} Hz • {f["sample_bits"]}-bit PCM • {f["analyzed_duration_seconds"]:.3f}s measured',
           "COMPLETE" if report["complete"] else "INCOMPLETE — partial analyzed frames only",
           f'Overall: peak {fmt(a["peak_dbfs"])} | RMS {fmt(a["rms_dbfs"])} | rail samples {a["rail_samples"]}/{a["samples"]}']
    for ch in report["channels"]:
        lines.append(f'Channel {ch["channel"]}: peak {fmt(ch["peak_dbfs"])} | RMS {fmt(ch["rms_dbfs"])} | rails {ch["rail_samples"]}/{ch["samples"]}')
    lines.append(f'{len(report["bins"])} aggregate time bins; no audio samples exported.')
    return "\n".join(lines)


def write_report(data,path):
    with Path(path).open("x",encoding="utf-8") as f:json.dump(data,f,indent=2,ensure_ascii=False,allow_nan=False);f.write("\n")
