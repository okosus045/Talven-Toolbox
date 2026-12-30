"""Private, local CSV/TSV comparison by selected unique key columns."""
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
class DiffError(ValueError): pass
@dataclass
class Table:
    headers: tuple[str,...]
    rows: list[tuple[str,...]]
    delimiter: str
    encoding: str

def load(path:Path, delimiter='auto', encoding='auto')->Table:
    if delimiter not in ('auto',*DELIMITERS) or encoding not in ENCODINGS:
        raise DiffError('Unsupported separator or encoding.')
    try:
        if not stat.S_ISREG(path.stat().st_mode):raise DiffError('Choose a regular file.')
        with path.open('rb') as f:
            before=os.fstat(f.fileno())
            raw=f.read(MAX_BYTES+1)
            after=os.fstat(f.fileno())
        final=path.stat()
        def sig(s):return (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
        if sig(before)!=sig(after) or sig(after)!=sig(final):raise DiffError('File changed during reading; retry.')
    except OSError as e:raise DiffError('Unable to read selected file.') from e
    if len(raw)>MAX_BYTES:raise DiffError('File exceeds 16 MiB limit.')
    if encoding=='auto':
        encoding='utf-32' if raw.startswith((b'\xff\xfe\x00\x00',b'\x00\x00\xfe\xff')) else 'utf-16' if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig'
    try:text=raw.decode(encoding)
    except UnicodeError as e:raise DiffError('Encoding could not be decoded; choose it explicitly.') from e
    if '\x00' in text:raise DiffError('Unexpected NUL; check encoding.')
    def parse(name):
        try:
            reader=csv.reader(io.StringIO(text,newline=''),delimiter=DELIMITERS[name],strict=True)
            head=next(reader,None)
            if not head:raise DiffError('Missing header row.')
            if len(head)>MAX_COLUMNS:raise DiffError('Too many columns.')
            rows=[]
            for number,row in enumerate(reader,2):
                if len(row)!=len(head):raise DiffError(f'Column count mismatch at logical record {number}.')
                if len(rows)>=MAX_ROWS or (len(rows)+1)*len(head)>MAX_CELLS:raise DiffError('Table record/cell limit exceeded.')
                rows.append(tuple(row))
            return Table(tuple(head),rows,name,encoding)
        except csv.Error as e:raise DiffError('Malformed CSV or oversized field.') from e
    def validate_header(table):
        if any(not x.strip() for x in table.headers) or len(set(table.headers))!=len(table.headers):
            raise DiffError('Blank or duplicate header names.')
        return table
    if delimiter!='auto':return validate_header(parse(delimiter))
    # Retain only one candidate to bound duplicate in-memory copies.
    result=None
    for name in DELIMITERS:
        try: candidate=parse(name)
        except DiffError:continue
        if len(candidate.headers)>1:
            if result is not None:raise DiffError('Ambiguous separator. Choose it explicitly.')
            result=candidate
    if result is None:raise DiffError('Cannot infer a unique separator. Choose it explicitly.')
    return validate_header(result)

def compare(left:Table,right:Table,keys:list[str],preview=False):
    if not keys or len(set(keys))!=len(keys):raise DiffError('Select one or more distinct key columns.')
    if not all(k in left.headers and k in right.headers for k in keys):
        raise DiffError('A selected key column is missing from one table.')
    def index(table,side):
        cols=[table.headers.index(k) for k in keys];result={}
        for i,row in enumerate(table.rows,2):
            key=tuple(row[c] for c in cols)
            if any(not v.strip() for v in key):raise DiffError(f'{side}: blank key at logical record {i}.')
            if key in result:raise DiffError(f'{side}: duplicate key at logical record {i}.')
            result[key]=row
        return result
    a=index(left,'Left');b=index(right,'Right')
    common=[h for h in left.headers if h in right.headers and h not in keys]
    pairs=[(left.headers.index(h),right.headers.index(h)) for h in common]
    missing=added=changed=unchanged=cells=0;details=[]
    def note(kind,key,diffs=0):
        if preview and len(details)<MAX_PREVIEW:details.append({'status':kind,'key':key,'changed_shared_cells':diffs})
    for key,row in a.items():
        if key not in b:missing+=1;note('missing',key);continue
        diffs=sum(row[i]!=b[key][j] for i,j in pairs)
        if diffs:changed+=1;cells+=diffs;note('changed',key,diffs)
        else:unchanged+=1
    for key in b:
        if key not in a:added+=1;note('new',key)
    return {'left_rows':len(a),'right_rows':len(b),'key_columns':len(keys),'missing_rows':missing,'new_rows':added,'changed_rows':changed,'unchanged_rows':unchanged,'changed_shared_cells':cells,'shared_nonkey_columns':len(common),'columns_only_left':len(set(left.headers)-set(right.headers)),'columns_only_right':len(set(right.headers)-set(left.headers)),'left_separator':left.delimiter,'right_separator':right.delimiter},details

def save_report(report,path):
    # Exclusive creation; failed writes can leave a partial new file, never unlink uncertain paths.
    with Path(path).open('x',encoding='utf-8',newline='\n') as f:json.dump(report,f,indent=2);f.write('\n')

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('left',type=Path);p.add_argument('right',type=Path)
    p.add_argument('--key',action='append',required=True,help='Exact header; repeat for composite key')
    for s in ('left','right'):
        p.add_argument('--'+s+'-separator',choices=('auto',*DELIMITERS),default='auto')
        p.add_argument('--'+s+'-encoding',choices=ENCODINGS,default='auto')
    p.add_argument('--preview',action='store_true',help='Opt in to printing up to 100 changed/missing/new keys locally')
    p.add_argument('--report',type=Path,help='New JSON file; counts only')
    args=p.parse_args(argv)
    try:
        a=load(args.left,args.left_separator,args.left_encoding);b=load(args.right,args.right_separator,args.right_encoding)
        report,details=compare(a,b,args.key,args.preview)
        if args.report:save_report(report,args.report)
        print(json.dumps({'report':report,'local_preview':details} if args.preview else report,ensure_ascii=True,indent=2))
        return 0
    except (DiffError,OSError) as e:
        print(str(e) if isinstance(e,DiffError) else 'Unable to create new report.',file=sys.stderr);return 2

if __name__=='__main__':raise SystemExit(main())
