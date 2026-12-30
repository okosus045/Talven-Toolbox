"""Presence-only raster metadata audit and verified fresh RGBA PNG export."""
from __future__ import annotations

import hashlib
import json
import os
import stat
import struct
import threading
import warnings
import zlib
from pathlib import Path
from dataclasses import dataclass

MAX_INPUT=128*1024*1024
MAX_PIXELS=40_000_000
MAX_SIDE=20_000
FORMATS={"PNG","JPEG","WEBP"}
EXTENSIONS={".png",".jpg",".jpeg",".webp"}
KNOWN_INFO={"exif","icc_profile","dpi","xmp","XML:com.adobe.xmp","comment","transparency","gamma","chromaticity","srgb","jfif","jfif_version","jfif_unit","jfif_density","photoshop","adobe","adobe_transform","background","duration","loop","aspect","bits","progressive","progression"}
TEXT_KEYS={"Title","Author","Description","Copyright","Creation Time","Software","Disclaimer","Warning","Source","Comment"}
# Static known label IDs only; unknown custom tags are counted, never exposed by name or value.
EXIF_KNOWN={271:"Make",272:"Model",274:"Orientation",282:"XResolution",283:"YResolution",296:"ResolutionUnit",
            305:"Software",306:"DateTime",315:"Artist",33432:"Copyright",34665:"ExifIFD",34853:"GPSInfo",
            37500:"MakerNote",37510:"UserComment",36867:"DateTimeOriginal",36868:"DateTimeDigitized",
            42016:"ImageUniqueID",42032:"CameraOwnerName",42033:"BodySerialNumber",42034:"LensSpecification",
            42035:"LensMake",42036:"LensModel",42037:"LensSerialNumber",40965:"InteropIFD"}
EXIF_IFD=34665
GPS_IFD=34853
class Cancelled(RuntimeError):pass
class AuditInputError(ValueError):pass

def check_cancel(event):
    if event is not None and event.is_set():raise Cancelled("Operation cancelled")
def pillow():
    try:from PIL import Image,ImageOps
    except ImportError as exc:raise RuntimeError("Image audit requires optional Pillow") from exc
    return Image,ImageOps
@dataclass
class Audit:
    image:object
    report:dict

def pixel_checksum(image,event=None)->str:
    if image.mode!="RGBA":raise ValueError("Checksum expects normalized RGBA pixels")
    h=hashlib.sha256();h.update(b"MetaScrub-RGBA-v1\0");h.update(struct.pack(">II",*image.size))
    rows=max(1,min(128,1024*1024//max(1,image.width*4)))
    for y in range(0,image.height,rows):
        check_cancel(event)
        h.update(image.crop((0,y,image.width,min(image.height,y+rows))).tobytes())
    return h.hexdigest()
def validate_source(path:Path):
    if path.suffix.lower() not in EXTENSIONS:raise AuditInputError("Choose a local PNG, JPEG or WebP image")
    st=path.lstat()
    if not stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode) or getattr(st,"st_file_attributes",0)&getattr(stat,"FILE_ATTRIBUTE_REPARSE_POINT",0x400):
        raise AuditInputError("Select a regular local image, not a link/reparse point")
    if st.st_size>MAX_INPUT:raise AuditInputError("Image exceeds 128 MiB input limit")
    return st
def audit(path:Path,event:threading.Event|None=None)->Audit:
    check_cancel(event);before=validate_source(path);Image,ImageOps=pillow()
    with warnings.catch_warnings():
        warnings.simplefilter("error",Image.DecompressionBombWarning)
        try:
            with Image.open(path) as raw:
                if raw.format not in FORMATS:raise AuditInputError("Only PNG, JPEG and WebP decoded formats are supported")
                w,h=raw.size
                if max(w,h)>MAX_SIDE or w*h>MAX_PIXELS:raise AuditInputError("Image exceeds bounded pixel dimensions")
                if getattr(raw,"n_frames",1)>1:raise AuditInputError("Multi-frame/animated images are not supported")
                fmt=raw.format;mode=raw.mode
                # Names only. Never return metadata values or arbitrary custom key names.
                info_keys={str(k) for k in raw.info.keys()}
                png_text=getattr(raw,"text",{}) if fmt=="PNG" else {}
                text_keys={str(k) for k in png_text.keys()} if isinstance(png_text,dict) else set()
                report={"schema":1,"format":fmt,"source_mode":mode,"source_pixels":[w,h],"source_bytes":before.st_size,
                        "known_info_keys":sorted(info_keys&KNOWN_INFO),"other_info_key_count":len(info_keys-KNOWN_INFO-text_keys),
                        "known_text_keys":sorted(text_keys&TEXT_KEYS),"other_text_key_count":len(text_keys-TEXT_KEYS),
                        "exif_keys":[],"other_exif_key_count":0,"gps_present":None,
                        "exif_structure_available":True,"warnings":[]}
                try:
                    exif=raw.getexif()
                    keys={int(k) for k in exif.keys()}
                    report["gps_present"]=GPS_IFD in keys
                    # Inspect Exif IFD key presence but never GPS sub-IFD or metadata values.
                    if EXIF_IFD in keys:
                        try:
                            nested=exif.get_ifd(EXIF_IFD)
                            if isinstance(nested,dict):keys.update(int(k) for k in nested.keys())
                        except Exception:
                            report["exif_structure_available"]=False
                            report["warnings"].append("Nested EXIF key enumeration was incomplete.")
                    report["exif_keys"]=sorted(EXIF_KNOWN[k] for k in keys if k in EXIF_KNOWN)
                    report["other_exif_key_count"]=len(keys-EXIF_KNOWN.keys())
                except Exception:
                    report["exif_structure_available"]=False
                    report["warnings"].append("EXIF structure could not be fully enumerated; absence of listed tags is not proof of no metadata.")
                # Pillow applies orientation internally; the orientation numeric tag is not exported.
                oriented=ImageOps.exif_transpose(raw)
                check_cancel(event)
                decoded=oriented.convert("RGBA");decoded.load();decoded.info.clear()
                # PNG text after IDAT may only become visible when the decoder loads the image.
                # Re-enumerate known names only after load; no text values are retained.
                if fmt=="PNG":
                    extra=getattr(raw,"text",{})
                    if isinstance(extra,dict):text_keys.update(str(k) for k in extra.keys())
                    info_keys.update(str(k) for k in raw.info.keys())
                    report["known_text_keys"]=sorted(text_keys&TEXT_KEYS)
                    report["other_text_key_count"]=len(text_keys-TEXT_KEYS)
                    report["known_info_keys"]=sorted(info_keys&KNOWN_INFO)
                    report["other_info_key_count"]=len(info_keys-KNOWN_INFO-text_keys)
                report["decoded_pixels"]=list(decoded.size);report["normalized_mode"]="RGBA8"
                report["decoded_rgba_sha256"]=pixel_checksum(decoded,event)
        except (Image.DecompressionBombWarning,Image.DecompressionBombError) as exc:raise AuditInputError("Image exceeds decompression safety limit") from exc
        except (AuditInputError,Cancelled):raise
        except Exception as exc:raise AuditInputError("Image could not be safely decoded") from exc
    after=path.stat()
    if (before.st_size,before.st_mtime_ns,before.st_ino)!=(after.st_size,after.st_mtime_ns,after.st_ino):raise RuntimeError("Source changed during audit")
    report["warnings"].append("PNG export preserves normalized decoded RGBA8 pixels, not original file bytes, original encoding/bit depth, color profiles or calibrated rendering.")
    if fmt in {"JPEG","WEBP"}:report["warnings"].append("Format conversion to PNG; original JPEG/WebP compressed bytes are not retained.")
    if "icc_profile" in info_keys or mode not in {"RGB","RGBA"}:report["warnings"].append("Color profile or source mode conversion may change rendering; review the local preview.")
    report["warnings"].append("Visible private information inside the image is not redacted.")
    return Audit(decoded,report)

def verify_png_chunks(path:Path,event=None)->dict:
    count=0;idat=0;seen_ihdr=False;seen_iend=False
    with path.open("rb") as f:
        if f.read(8)!=b"\x89PNG\r\n\x1a\n":raise ValueError("Export is not a PNG")
        while not seen_iend:
            check_cancel(event)
            header=f.read(8)
            if len(header)!=8:raise ValueError("Truncated PNG chunk")
            length,kind=struct.unpack(">I4s",header)
            if kind not in {b"IHDR",b"IDAT",b"IEND"}:raise ValueError("Unexpected PNG ancillary/other chunk detected")
            if count==0 and kind!=b"IHDR":raise ValueError("PNG header order invalid")
            if kind==b"IHDR":
                if seen_ihdr or length!=13:raise ValueError("Invalid PNG header")
                seen_ihdr=True
            if kind==b"IDAT":idat+=1
            if kind==b"IEND" and length!=0:raise ValueError("Invalid PNG IEND")
            if length>MAX_PIXELS*5+1024*1024:raise ValueError("Oversize PNG chunk")
            remaining=length;crc=zlib.crc32(kind)
            while remaining:
                check_cancel(event);data=f.read(min(1024*1024,remaining))
                if not data:raise ValueError("Truncated PNG data")
                remaining-=len(data);crc=zlib.crc32(data,crc)
            encoded=f.read(4)
            if len(encoded)!=4 or struct.unpack(">I",encoded)[0]!=crc&0xffffffff:raise ValueError("PNG chunk CRC mismatch")
            count+=1
            if count>100_000:raise ValueError("Too many PNG chunks")
            if kind==b"IEND":seen_iend=True
        if not seen_ihdr or idat<1 or f.read(1):raise ValueError("Invalid or trailing data in exported PNG")
    return {"chunk_count":count,"idat_chunks":idat,"only_ihdr_idat_iend":True}

def export_png(item:Audit,path:Path,event=None)->dict:
    if path.suffix.lower()!=".png":raise ValueError("Choose a new .png output file")
    check_cancel(event);Image,_=pillow()
    # Make a fresh image from pixel values only, with no inherited image.info/EXIF/ICC.
    fresh=Image.new("RGBA",item.image.size);fresh.paste(item.image);fresh.info.clear()
    check_cancel(event)
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,"wb") as file:fresh.save(file,format="PNG",compress_level=6)
        check_cancel(event)
        chunks=verify_png_chunks(path,event)
        with Image.open(path) as result:
            if result.format!="PNG" or result.size!=item.image.size or result.mode!="RGBA":raise ValueError("Export format/pixel dimensions differ")
            actual=pixel_checksum(result,event)
        if actual!=item.report["decoded_rgba_sha256"]:raise ValueError("Decoded RGBA checksum mismatch")
        check_cancel(event)
        return {"format":"PNG","decoded_rgba_sha256":actual,"decoded_pixels_match":True,"bytes":path.stat().st_size,**chunks,
                "warning":"Verified normalized decoded RGBA8 equality and chunk allowlist. Visible personal details remain; no byte-for-byte JPEG or color-calibration guarantee."}
    except BaseException:
        path.unlink(missing_ok=True);raise

def render(report):
    lines=[f"MetaScrub | {report['format']} | {report['source_mode']} | {report['source_pixels'][0]} × {report['source_pixels'][1]} px",
           f"Known info fields: {', '.join(report['known_info_keys']) or 'none'}; other count: {report['other_info_key_count']}",
           f"Known text fields: {', '.join(report['known_text_keys']) or 'none'}; other count: {report['other_text_key_count']}",
           f"Known EXIF fields: {', '.join(report['exif_keys']) or 'none'}; other count: {report['other_exif_key_count']}",
           f"GPS field present: {report['gps_present']}; EXIF structure available: {report['exif_structure_available']}",
           f"Normalized RGBA8: {report['decoded_pixels'][0]} × {report['decoded_pixels'][1]} px",
           "Decoded pixel SHA-256: "+report["decoded_rgba_sha256"]]
    for warning in report["warnings"]:lines.append("! "+warning)
    return "\n".join(lines)+"\n"
def save_report(report,path):
    content=(json.dumps(report,ensure_ascii=True,indent=2,allow_nan=False)+"\n").encode("utf-8")
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,"wb") as file:file.write(content)
    except BaseException:
        path.unlink(missing_ok=True);raise
