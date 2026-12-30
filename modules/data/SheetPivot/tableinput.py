"""Strict bounded local CSV/TSV reader."""
from __future__ import annotations
import argparse, csv, io, json, os, stat, sys
from pathlib import Path
from dataclasses import dataclass

DELIMITERS={'comma':',','tab':'\t','semicolon':';','pipe':'|'}
ENCODINGS=('auto','utf-8','utf-8-sig','utf-16','utf-32','cp1251','cp1252')
MAX_BYTES=16*1024*1024
MAX_ROWS=100_000
MAX_COLUMNS=256
MAX_CELLS=1_000_000
MAX_PREVIEW=100
class TableError(ValueError): pass
@dataclass
class Table:
    headers: tuple[str,...]
    rows: list[tuple[str,...]]
    delimiter: str
    encoding: str

def load(path:Path, delimiter='auto', encoding='auto')->Table:
    if delimiter not in ('auto',*DELIMITERS) or encoding not in ENCODINGS:
        raise TableError('Unsupported separator or encoding.')
    try:
        if not stat.S_ISREG(path.stat().st_mode):raise TableError('Choose a regular file.')
        with path.open('rb') as f:
            before=os.fstat(f.fileno())
            raw=f.read(MAX_BYTES+1)
            after=os.fstat(f.fileno())
        final=path.stat()
        def sig(s):return (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
        if sig(before)!=sig(after) or sig(after)!=sig(final):raise TableError('File changed during reading; retry.')
    except OSError as e:raise TableError('Unable to read selected file.') from e
    if len(raw)>MAX_BYTES:raise TableError('File exceeds 16 MiB limit.')
    if encoding=='auto':
        encoding='utf-32' if raw.startswith((b'\xff\xfe\x00\x00',b'\x00\x00\xfe\xff')) else 'utf-16' if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig'
    try:text=raw.decode(encoding)
    except UnicodeError as e:raise TableError('Encoding could not be decoded; choose it explicitly.') from e
    if '\x00' in text:raise TableError('Unexpected NUL; check encoding.')
    def parse(name):
        try:
            reader=csv.reader(io.StringIO(text,newline=''),delimiter=DELIMITERS[name],strict=True)
            head=next(reader,None)
            if not head:raise TableError('Missing header row.')
            if len(head)>MAX_COLUMNS:raise TableError('Too many columns.')
            rows=[]
            for number,row in enumerate(reader,2):
                if len(row)!=len(head):raise TableError(f'Column count mismatch at logical record {number}.')
                if len(rows)>=MAX_ROWS or (len(rows)+1)*len(head)>MAX_CELLS:raise TableError('Table record/cell limit exceeded.')
                rows.append(tuple(row))
            return Table(tuple(head),rows,name,encoding)
        except csv.Error as e:raise TableError('Malformed CSV or oversized field.') from e
    def validate_header(table):
        if any(not x.strip() for x in table.headers) or len(set(table.headers))!=len(table.headers):
            raise TableError('Blank or duplicate header names.')
        return table
    if delimiter!='auto':return validate_header(parse(delimiter))
    # Retain only one candidate to bound duplicate in-memory copies.
    result=None
    for name in DELIMITERS:
        try: candidate=parse(name)
        except TableError:continue
        if len(candidate.headers)>1:
            if result is not None:raise TableError('Ambiguous separator. Choose it explicitly.')
            result=candidate
    if result is None:raise TableError('Cannot infer a unique separator. Choose it explicitly.')
    return validate_header(result)

