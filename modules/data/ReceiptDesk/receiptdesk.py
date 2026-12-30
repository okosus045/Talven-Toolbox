"""Local receipt candidate extraction and explicitly reviewed CSV export."""
from __future__ import annotations
import argparse, csv, datetime as dt, decimal, io, json, os, re, shutil, subprocess, sys, threading, time
from dataclasses import dataclass, asdict
from pathlib import Path
from PIL import Image, ImageOps

MAX_BYTES=24*1024*1024
MAX_PIXELS=16_000_000
MAX_TEXT=100_000
MAX_ROWS=2000
CURRENCIES=("USD","EUR","GBP","RUB","CAD","AUD","CHF","JPY","CNY","INR","PLN","SEK","NOK","DKK","KZT","UAH","TRY","OTHER")
DATE_RE=re.compile(r"(?<!\d)(\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4})(?!\d)")
TOTAL_RE=re.compile(r"\b(?:grand\s+total|amount\s+due|total|sum|итого|всего|к\s+оплате)\b", re.I)
EXCLUDE_RE=re.compile(r"\b(?:sub\s*total|subtotal|tax|vat|change|cash|discount|ндс|сдача|скидка)\b",re.I)
AMOUNT_RE=re.compile(r"(?<![\w\d.,-])\d{1,9}(?:[.,]\d{2})?(?![\w\d.,])")
CURRENCY_RE=re.compile(r"\b(?:"+"|".join(CURRENCIES[:-1])+r")\b|[€£₽\$¥₹]",re.I)
SYMBOLS={"€":"EUR","£":"GBP","₽":"RUB","₹":"INR","$":"$ (ambiguous)","¥":"¥ (ambiguous)"}

@dataclass(frozen=True)
class Candidate:
    kind:str
    value:str
    line:int
    context:str

@dataclass(frozen=True)
class Row:
    date:str
    total:str
    currency:str

def image_from(path):
    p=Path(path)
    if not p.is_file() or p.stat().st_size>MAX_BYTES:
        raise ValueError("Select an image file no larger than 24 MiB.")
    with Image.open(p) as im:
        if im.format not in {"PNG","JPEG","WEBP","BMP","TIFF"}:
            raise ValueError("Supported formats: PNG/JPEG/WebP/BMP/TIFF.")
        if im.width*im.height>MAX_PIXELS: raise ValueError("Image exceeds 16 megapixels.")
        clean=ImageOps.exif_transpose(im).convert("RGB")
        clean.info.clear()
        return clean.copy()

def ocr(path, cancel=None, timeout=30, lang="eng"):
    if not re.fullmatch(r"[a-zA-Z0-9_+]{1,60}",lang): raise ValueError("Invalid OCR language.")
    exe=shutil.which("tesseract")
    if not exe: raise RuntimeError("Optional local Tesseract is not installed/on PATH.")
    if cancel is not None and cancel.is_set(): raise InterruptedError("Cancelled")
    img=image_from(path); img.thumbnail((3000,3000))
    data=io.BytesIO(); img.save(data,format="PNG")
    if cancel is not None and cancel.is_set(): raise InterruptedError("Cancelled")
    proc=subprocess.Popen([exe,"stdin","stdout","-l",lang,"--psm","6"],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    deadline=time.monotonic()+timeout
    first=True
    try:
        while True:
            if cancel is not None and cancel.is_set(): raise InterruptedError("Cancelled")
            remaining=deadline-time.monotonic()
            if remaining<=0: raise TimeoutError("OCR exceeded time limit")
            try:
                output,err=proc.communicate(input=data.getvalue() if first else None,timeout=min(.15,remaining))
                break
            except subprocess.TimeoutExpired: first=False
        if proc.returncode: raise RuntimeError("Local OCR failed; check installed language and image.")
        if len(output)>MAX_TEXT: raise ValueError("OCR result exceeds text limit.")
        return output.decode("utf-8","replace")
    finally:
        if proc.poll() is None: proc.kill(); proc.communicate()

def parsed_dates(raw):
    parts=re.split(r"[-/.]", raw)
    vals=list(map(int,parts))
    try:
        if len(parts[0])==4:
            return [dt.date(*vals).isoformat()]
        a,b,y=vals
        if y<100: return []  # never infer century
        results=[]
        for m,d in ((b,a),(a,b)):
            try: value=dt.date(y,m,d).isoformat()
            except ValueError: continue
            if value not in results: results.append(value)
        return results
    except ValueError: return []

def candidates(text):
    if len(text)>MAX_TEXT: raise ValueError("Text limit exceeded.")
    out=[]
    for n,line in enumerate(text.splitlines()[:1000],1):
        line=line[:500]
        for m in DATE_RE.finditer(line):
            for d in parsed_dates(m.group()): out.append(Candidate("date",d,n,line))
        if TOTAL_RE.search(line) and not EXCLUDE_RE.search(line):
            tail=line[TOTAL_RE.search(line).end():]
            matches=list(AMOUNT_RE.finditer(tail))
            if len(matches)==1:
                out.append(Candidate("total",matches[0].group().replace(",","."),n,line))
        for m in CURRENCY_RE.finditer(line):
            value=SYMBOLS.get(m.group(),m.group().upper())
            out.append(Candidate("currency",value,n,line))
    return list(dict.fromkeys(out))[:300]

def reviewed(date,total,currency):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}",date): raise ValueError("Use date YYYY-MM-DD.")
    try: date=dt.date.fromisoformat(date).isoformat()
    except ValueError: raise ValueError("Invalid calendar date.") from None
    if not re.fullmatch(r"\d{1,9}(?:[.]\d{1,2})?",total):
        raise ValueError("Use non-negative total up to 9 digits and two decimal places (e.g. 12.30).")
    total=format(decimal.Decimal(total),".2f")
    if currency not in CURRENCIES: raise ValueError("Choose currency explicitly.")
    return Row(date,total,currency)

def export(rows,dest):
    if len(rows)<1 or len(rows)>MAX_ROWS: raise ValueError("Export 1–2000 reviewed rows.")
    safe=[reviewed(r.date,r.total,r.currency) for r in rows]
    path=Path(dest)
    if path.suffix.lower()!=".csv": raise ValueError("Output must have .csv extension.")
    with path.open("x",encoding="utf-8",newline="") as f:
        writer=csv.writer(f); writer.writerow(["date","total","currency"])
        for r in safe: writer.writerow([r.date,r.total,r.currency])

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command")
    p=sub.add_parser("inspect",help="Local OCR suggestions (not confirmed).")
    p.add_argument("image"); p.add_argument("--lang",default="eng")
    p.add_argument("--context",action="store_true",help="Print source lines; may include sensitive text.")
    p=sub.add_parser("export",help="Export manually reviewed values only.")
    p.add_argument("output"); p.add_argument("--row",action="append",nargs=3,metavar=("DATE","TOTAL","CURRENCY"),required=True)
    sub.add_parser("gui")
    a=parser.parse_args(argv)
    try:
        if a.command=="inspect":
            print("Unverified OCR suggestions. Confirm manually.",file=sys.stderr)
            rows=[asdict(c) for c in candidates(ocr(a.image,lang=a.lang))]
            if not a.context:
                for r in rows: r.pop("context")
            print(json.dumps(rows,ensure_ascii=True,indent=2))
        elif a.command=="export":
            export([reviewed(*r) for r in a.row],a.output)
        else:
            from receiptdesk_gui import main as gui; gui()
        return 0
    except (OSError,ValueError,RuntimeError,InterruptedError) as err:
        print(str(err),file=sys.stderr); return 1
if __name__=="__main__": raise SystemExit(main())
