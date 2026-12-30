"""Bounded subprocess worker. Never render HTML, decode attachments, or open links."""
from __future__ import annotations

import json
import re
import sys
import warnings
from collections import Counter
from email import policy
from email.parser import BytesParser
from pathlib import Path
from typing import Any

MAX_SIZE=16*1024*1024
MAX_PARTS=2000
MAX_DEPTH=40
MAX_HEADERS=3000
MAX_AUTH_RESULTS=200
MIME_RE=re.compile(r"^[A-Za-z0-9!#$&^_.+-]{1,60}/[A-Za-z0-9!#$&^_.+-]{1,60}$")
KNOWN_HEADERS={"from","sender","to","cc","bcc","reply-to","subject","date","message-id","mime-version","content-type","content-transfer-encoding","content-disposition","received","return-path","authentication-results","arc-authentication-results","dkim-signature","arc-seal","arc-message-signature","received-spf","list-unsubscribe"}
SINGLETON={"from","sender","subject","date","message-id","mime-version","content-type","content-transfer-encoding"}
EXTENSIONS={".pdf",".png",".jpg",".jpeg",".gif",".webp",".bmp",".tiff",".svg",".txt",".csv",".html",".htm",".xml",".json",".zip",".rar",".7z",".gz",".tar",".doc",".docx",".xls",".xlsx",".ppt",".pptx",".mp3",".wav",".mp4",".mkv",".mov",".eml",".exe",".dll",".msi",".bat",".cmd",".ps1",".js",".jse",".vbs",".scr",".com",".lnk",".url",".apk",".jar",".sh",".iso",".hta",".wsf"}
EXECUTABLES={".exe",".dll",".msi",".bat",".cmd",".ps1",".js",".jse",".vbs",".scr",".com",".lnk",".url",".apk",".jar",".sh",".hta",".wsf"}
EXPECTED={".pdf":{"application/pdf"},".png":{"image/png"},".jpg":{"image/jpeg"},".jpeg":{"image/jpeg"},".gif":{"image/gif"},".webp":{"image/webp"},".svg":{"image/svg+xml"},".html":{"text/html"},".htm":{"text/html"},".zip":{"application/zip","application/x-zip-compressed"},".txt":{"text/plain"},".csv":{"text/csv","text/plain","application/csv"},".eml":{"message/rfc822"}}
AUTH_METHODS={"spf","dkim","dmarc","arc","iprev","auth","compauth"}
AUTH_STATUSES={"pass","fail","softfail","neutral","none","temperror","permerror","policy","hardfail","bestguesspass","nxdomain","unknown"}
AUTH_RE=re.compile(r"^\s*([a-z0-9_-]+)\s*=\s*([a-z0-9_-]+)\b",re.I)
BASE64_RE=re.compile(rb"^[A-Za-z0-9+/]*={0,2}$")

def apply_limits():
    try:
        import resource
        for key,soft in (("RLIMIT_AS",512*1024*1024),("RLIMIT_CPU",50)):
            if not hasattr(resource,key):continue
            category=getattr(resource,key);old_soft,old_hard=resource.getrlimit(category)
            cap=soft if old_soft==resource.RLIM_INFINITY else min(soft,old_soft)
            if old_hard!=resource.RLIM_INFINITY:cap=min(cap,old_hard)
            resource.setrlimit(category,(cap,old_hard))
    except (ImportError,OSError,ValueError):pass

def tidy(s:str,limit=300):
    return "".join(ch if ch.isprintable() else "�" for ch in s[:limit])

def add(out,severity,code,message,part=None):
    row={"severity":severity,"code":code,"message":message}
    if part is not None:row["part"]=part
    out["findings"].append(row)
KNOWN_MIME_TYPES={
    "text/plain","text/html","text/csv","text/markdown","text/xml","text/calendar","text/rtf",
    "application/octet-stream","application/pdf","application/json","application/xml","application/zip","application/x-zip-compressed",
    "application/gzip","application/x-7z-compressed","application/x-rar-compressed","application/msword","application/vnd.ms-excel",
    "application/vnd.ms-powerpoint","application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "application/pkcs7-mime","application/pkcs7-signature","application/pgp-encrypted","application/pgp-signature",
    "image/png","image/jpeg","image/gif","image/webp","image/bmp","image/tiff","image/svg+xml",
    "audio/mpeg","audio/wav","audio/ogg","video/mp4","video/mpeg","video/webm","video/quicktime",
    "multipart/mixed","multipart/alternative","multipart/related","multipart/digest","multipart/report","multipart/signed","multipart/encrypted","multipart/parallel",
    "message/rfc822","message/delivery-status","message/partial","message/external-body",
}
KNOWN_MIME_MAJORS={"text","application","image","audio","video","multipart","message","font","model","example"}
def safe_mime(value)->str:
    val=str(value).lower()[:130]
    if not MIME_RE.fullmatch(val):return "unknown/unknown"
    if val in KNOWN_MIME_TYPES:return val
    major=val.split("/",1)[0]
    return major+"/other" if major in KNOWN_MIME_MAJORS else "unknown/unknown"

def auth_segments(value:str)->list[str]:
    """Split top-level semicolon clauses while ignoring quoted/comment text."""
    result=[];buffer=[];depth=0;quote=False;escape=False
    for ch in value[:65536]:
        if escape:escape=False;continue
        if ch=="\\" and (depth or quote):escape=True;continue
        if depth:
            if ch=="(":depth+=1
            elif ch==")":depth-=1
            continue
        if quote:
            if ch=='"':quote=False
            continue
        if ch=='"':quote=True;continue
        if ch=="(":depth=1;continue
        if ch==";":
            result.append("".join(buffer));buffer=[]
        else:buffer.append(ch)
    result.append("".join(buffer))
    return result

def auth_claims(message,out):
    claims=[];header_counts={}
    for name in ("Authentication-Results","ARC-Authentication-Results"):
        headers=message.get_all(name,[])
        header_counts[name.lower()]=len(headers)
        for header in headers[:MAX_AUTH_RESULTS]:
            for segment in auth_segments(str(header).lower())[1:]:
                match=AUTH_RE.match(segment)
                if match is None:continue
                method,status=match.groups()
                if method in AUTH_METHODS:
                    claims.append({"header":name.lower(),"method":method,"claimed_result":status if status in AUTH_STATUSES else "unknown"})
                    if len(claims)>=MAX_AUTH_RESULTS:return claims,header_counts,True
        if len(headers)>MAX_AUTH_RESULTS:return claims,header_counts,True
    # Received-SPF has a leading status token; never expose parameters or domains.
    headers=message.get_all("Received-SPF",[])
    header_counts["received-spf"]=len(headers)
    for header in headers[:MAX_AUTH_RESULTS]:
        token=str(header).strip().lower().split(None,1)
        if token and token[0] in AUTH_STATUSES:
            claims.append({"header":"received-spf","method":"spf","claimed_result":token[0]})
            if len(claims)>=MAX_AUTH_RESULTS:return claims,header_counts,True
    return claims,header_counts,len(headers)>MAX_AUTH_RESULTS

def filename_indicators(filename:str|None):
    if not filename:return None,False,False,False
    normalized=filename.replace("\\","/").lower()
    parts=normalized.rsplit("/",1)[-1].split(".")
    suffix=("."+parts[-1]) if len(parts)>1 else ""
    extension=suffix if suffix in EXTENSIONS else ("other" if suffix else None)
    executable=suffix in EXECUTABLES
    double=executable and len(parts)>2 and ("."+parts[-2]) in {".pdf",".png",".jpg",".jpeg",".doc",".docx",".txt",".xlsx",".mp3",".mp4"}
    suspicious_path=normalized.startswith("/") or bool(re.match(r"^[a-z]:",normalized)) or ".." in normalized.split("/")
    return extension,executable,double,suspicious_path

def payload_stats(part):
    """Do not decode base64/QP attachment payloads; estimate from encoded syntax only."""
    raw=part.get_payload(decode=False)
    if not isinstance(raw,str):return None,None,None
    try:encoded=raw.encode("ascii","surrogateescape")
    except UnicodeEncodeError:encoded=raw.encode("utf-8","replace")
    encoded_len=len(encoded)
    cte=str(part.get("Content-Transfer-Encoding","7bit")).strip().lower()
    if cte=="base64":
        clean=re.sub(rb"[\r\n\t ]+",b"",encoded)
        if len(clean)%4 or BASE64_RE.fullmatch(clean) is None:
            return encoded_len,None,"invalid-base64-syntax"
        pad=len(clean)-len(clean.rstrip(b"="))
        return encoded_len,len(clean)//4*3-pad,None
    return encoded_len,None,None

def audit(path:Path,include_filenames=False)->dict[str,Any]:
    size=path.stat().st_size
    if size>MAX_SIZE:raise ValueError("EML exceeds 16 MiB")
    with path.open("rb") as f:raw=f.read(MAX_SIZE+1)
    if len(raw)>MAX_SIZE:raise ValueError("EML exceeds 16 MiB")
    out={"schema":1,"file_size":len(raw),"status":"parsed","partial":False,"header_counts":{},"unknown_header_count":0,
         "auth_claims":[],"auth_header_counts":{},"parts":[],"mime_counts":{},"part_count":0,"leaf_count":0,
         "attachment_count":0,"parser_defect_count":0,"filename_disclosure":bool(include_filenames),"findings":[]}
    if b"\r\n\r\n" not in raw and b"\n\n" not in raw:
        add(out,"warning","header-body-separator","No ordinary CRLF/LF header-body separator found.")
    try:message=BytesParser(policy=policy.default).parsebytes(raw)
    except Exception:
        out["status"]="parser failed";out["partial"]=True
        add(out,"risk","parser-error","Email parser could not load the message.")
        return out
    # Enumerate names only; known field values are not copied.
    headers=Counter()
    for i,(name,_) in enumerate(message.raw_items()):
        if i>=MAX_HEADERS:
            out["partial"]=True;add(out,"warning","header-limit","Header enumeration limit exceeded.");break
        key=name.lower()
        if key in KNOWN_HEADERS:headers[key]+=1
        else:out["unknown_header_count"]+=1
    out["header_counts"]=dict(sorted(headers.items()))
    for name in sorted(SINGLETON):
        if headers[name]>1:add(out,"warning","duplicate-header","Duplicate "+name+" field; interpretation may vary.")
    if not headers["from"]:add(out,"info","missing-from","Top-level From field is missing.")
    try:
        claims,counts,truncated=auth_claims(message,out)
        out["auth_claims"]=claims;out["auth_header_counts"]=counts
        if truncated:out["partial"]=True;add(out,"warning","auth-limit","Authentication-result claim enumeration capped.")
        if claims:add(out,"info","unverified-auth","Authentication-result values are unverified header claims, not proof of sender authenticity.")
    except Exception:
        out["partial"]=True;add(out,"warning","auth-parse","Authentication-result header claims could not be enumerated.")
    stack=[(message,0,"1")];mime_counts=Counter()
    while stack:
        if out["part_count"]>=MAX_PARTS:
            out["partial"]=True;add(out,"warning","part-limit","MIME part limit reached.");break
        part,depth,part_id=stack.pop()
        if depth>MAX_DEPTH:
            out["partial"]=True;add(out,"warning","depth-limit","Nested MIME depth limit reached.",part_id);continue
        out["part_count"]+=1
        try:
            typ=safe_mime(part.get_content_type());mime_counts[typ]+=1
            disposition=part.get_content_disposition()
            if disposition not in {"attachment","inline",None}:disposition="other"
            filename=part.get_filename()
            if not isinstance(filename,str):filename=None
            extension,executable,double,suspicious_path=filename_indicators(filename)
            is_attachment=disposition=="attachment" or filename is not None
            if is_attachment:out["attachment_count"]+=1
            row={"part":part_id,"depth":depth,"mime_type":typ,"disposition":disposition,
                 "attachment":is_attachment,"filename_present":filename is not None,"extension_hint":extension}
            if include_filenames and filename is not None:row["filename"]=tidy(filename)
            cte=str(part.get("Content-Transfer-Encoding","7bit")).strip().lower()
            row["transfer_encoding"]=cte if cte in {"7bit","8bit","binary","base64","quoted-printable","x-uuencode","uuencode"} else "other"
            defects=len(getattr(part,"defects",[]));out["parser_defect_count"]+=defects
            if defects:add(out,"warning","mime-defect","Parser reported MIME/header structure defect(s). Raw diagnostics omitted.",part_id)
            if executable:add(out,"warning","executable-name","Filename extension suggests an executable/script; content was not opened.",part_id)
            if double:add(out,"warning","double-extension","Filename ends with executable extension after a document/media-like extension.",part_id)
            if suspicious_path:add(out,"warning","attachment-path","Filename contains path-like or traversal components.",part_id)
            if (extension in EXPECTED and typ not in EXPECTED[extension] and typ!="application/octet-stream") or (executable and (typ.startswith("image/") or typ in {"application/pdf","text/plain"})):
                add(out,"warning","type-discrepancy","Filename extension and declared MIME type differ; this is not content identification.",part_id)
            if typ=="text/html":add(out,"info","html","HTML part present. No rendering, links or remote resources loaded.",part_id)
            if typ=="message/rfc822":add(out,"info","embedded-message","Embedded message structure present. Nested header values not reported.",part_id)
            if part.is_multipart():
                children=part.get_payload()
                if not isinstance(children,list):
                    out["partial"]=True;add(out,"warning","multipart","Multipart payload structure invalid.",part_id)
                else:
                    row["children"]=len(children)
                    allowance=max(0,MAX_PARTS-out["part_count"]-len(stack))
                    safe=children[:allowance]
                    if len(children)>allowance:out["partial"]=True;add(out,"warning","part-limit","Some MIME children omitted due to limit.",part_id)
                    stack.extend((child,depth+1,part_id+"."+str(i+1)) for i,child in reversed(list(enumerate(safe))))
            else:
                out["leaf_count"]+=1
                encoded,decoded,problem=payload_stats(part)
                row["encoded_payload_bytes_approx"]=encoded
                row["base64_decoded_bytes_estimate"]=decoded
                if problem:add(out,"warning",problem,"Base64 alphabet/padding/length is inconsistent; payload was not decoded.",part_id)
                if typ.startswith("multipart/"):
                    add(out,"warning","multipart-boundary","Multipart type declared but no parsed children found.",part_id)
            out["parts"].append(row)
        except Exception:
            out["partial"]=True;add(out,"warning","part-parse","MIME part metadata unavailable.",part_id)
    out["mime_counts"]=dict(sorted(mime_counts.items()))
    return out

if __name__=="__main__":
    apply_limits();warnings.simplefilter("ignore")
    try:
        if len(sys.argv)!=3:raise ValueError("invalid input")
        report=audit(Path(sys.argv[1]),sys.argv[2]=="1")
        print(json.dumps(report,ensure_ascii=True,allow_nan=False,separators=(",",":")))
    except BaseException:
        print(json.dumps({"worker_error":True}))
        raise SystemExit(1)
