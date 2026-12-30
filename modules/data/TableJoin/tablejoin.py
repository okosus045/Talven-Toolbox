"""Private local inner/left CSV/TSV joins by unique exact keys."""
from __future__ import annotations
import argparse,csv,io,json,sys
from pathlib import Path
from dataclasses import dataclass
from tableinput import load,TableError,DELIMITERS,ENCODINGS
MAX_OUTPUT=64*1024*1024
MAX_OUTPUT_CELLS=2_000_000
class JoinError(ValueError):pass

def escape(value):
    # Text-only table: potentially interpreted formulas are prefixed.
    return "'"+value if value.startswith(('\t','\n','\r')) or value.lstrip().startswith(('=','+','-','@')) else value
@dataclass
class Plan:
    left:object
    right:object
    left_keys:tuple
    right_keys:tuple
    right_index:dict
    right_columns:tuple
    headers:tuple
    report:dict
    mode:str

def index(table,keys,side):
    if not keys or len(set(keys))!=len(keys) or any(k not in table.headers for k in keys):
        raise JoinError(f'{side}: choose distinct existing key column(s).')
    cols=tuple(table.headers.index(k) for k in keys);result={}
    for i,row in enumerate(table.rows,2):
        key=tuple(row[c] for c in cols)
        if any(not value.strip() for value in key):raise JoinError(f'{side}: blank key at logical record {i}.')
        if key in result:raise JoinError(f'{side}: duplicate key at logical record {i}.')
        result[key]=row
    return cols,result

def plan(left,right,left_keys,right_keys=None,mode='inner'):
    right_keys=left_keys if right_keys is None else right_keys
    if mode not in ('inner','left') or len(left_keys)!=len(right_keys):raise JoinError('Choose join mode and equally many left/right key columns.')
    li,a=index(left,left_keys,'Left');ri,b=index(right,right_keys,'Right')
    matched=sum(key in b for key in a);missing=len(a)-matched;right_only=len(b)-matched
    right_cols=tuple(i for i in range(len(right.headers)) if i not in ri)
    # Retain left keys; right key columns are omitted by the join contract.
    out_headers=[];used=set();collisions=0;formula_headers=0
    def add(name,right_side=False):
        nonlocal collisions,formula_headers
        base=escape(name)
        if base!=name:formula_headers+=1
        candidate=base
        if candidate in used:
            collisions+=1
            base=('right.'+name if right_side else 'left.'+name)
            candidate=escape(base);n=2
            while candidate in used:candidate=escape(base+f'_{n}');n+=1
        used.add(candidate);out_headers.append(candidate)
    for name in left.headers:add(name)
    for i in right_cols:add(right.headers[i],True)
    outrows=matched if mode=='inner' else len(a)
    if outrows*len(out_headers)>MAX_OUTPUT_CELLS:raise JoinError('Output cell limit exceeded.')
    result={'join':mode,'left_rows':len(a),'right_rows':len(b),'matched_rows':matched,'left_unmatched':missing,'right_unmatched':right_only,'output_rows':outrows,'output_columns':len(out_headers),'key_columns':len(left_keys),'header_collisions_renamed':collisions,'formula_like_headers_escaped':formula_headers,'left_separator':left.delimiter,'right_separator':right.delimiter}
    return Plan(left,right,li,ri,b,right_cols,tuple(out_headers),result,mode)

def rows(p):
    for row in p.left.rows:
        key=tuple(row[i] for i in p.left_keys);match=p.right_index.get(key)
        if match is None and p.mode=='inner':continue
        values=row+tuple(match[i] for i in p.right_columns) if match is not None else row+('',)*len(p.right_columns)
        yield tuple(escape(value) for value in values)

def encode_row(row):
    buf=io.StringIO(newline='');csv.writer(buf,lineterminator='\r\n').writerow(row);return buf.getvalue().encode('utf-8')

def export(p,path):
    # Preflight encoded output size prior to creation; stream rows a second time.
    size=3+len(encode_row(p.headers))
    for row in rows(p):
        size+=len(encode_row(row))
        if size>MAX_OUTPUT:raise JoinError('Encoded output exceeds 64 MiB limit.')
    with Path(path).open('xb') as f:
        f.write(b'\xef\xbb\xbf');f.write(encode_row(p.headers))
        for row in rows(p):f.write(encode_row(row))

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('left',type=Path);p.add_argument('right',type=Path)
    p.add_argument('--key',action='append',required=True,help='Left key, repeat in order');p.add_argument('--right-key',action='append',help='Optional paired right key, repeat in same order')
    p.add_argument('--join',choices=('inner','left'),default='inner')
    for s in ('left','right'):
        p.add_argument('--'+s+'-separator',choices=('auto',*DELIMITERS),default='auto');p.add_argument('--'+s+'-encoding',choices=ENCODINGS,default='auto')
    p.add_argument('--export',type=Path,help='Explicitly create a new formula-escaped joined CSV')
    p.add_argument('--report',type=Path)
    a=p.parse_args(argv)
    try:
        l=load(a.left,a.left_separator,a.left_encoding);r=load(a.right,a.right_separator,a.right_encoding)
        result=plan(l,r,a.key,a.right_key,a.join)
        if a.export:
            export(result,a.export)
            print('Exported aggregate join data; spreadsheet-like text was escaped. Review before sharing.',file=sys.stderr)
        if a.report:
            with a.report.open('x',encoding='utf-8') as f:json.dump(result.report,f,indent=2);f.write('\n')
        print(json.dumps(result.report,indent=2));return 0
    except (TableError,JoinError,OSError) as e:
        print(str(e) if isinstance(e,(TableError,JoinError)) else 'Cannot read or create new output.',file=sys.stderr);return 2
if __name__=='__main__':raise SystemExit(main())
