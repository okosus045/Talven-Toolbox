#!/usr/bin/env python3
"""Local CSV/TSV slicing with exact byte-budget previews and new-directory export."""
from __future__ import annotations

import argparse
import codecs
from collections import Counter
import csv
from dataclasses import dataclass
import hashlib
import io
import itertools
import json
from pathlib import Path
import os
import shutil
import stat
import sys
import tempfile
import threading
import unicodedata

VERSION='0.1.0'
ENCODINGS=('auto','utf-8','utf-8-sig','utf-16','utf-16-le','utf-16-be','utf-32','cp1251','cp1252','latin-1')
DELIMITERS={'comma':',','tab':'\t','semicolon':';','pipe':'|'}
MAX_INPUT=128*1024*1024
MAX_TOTAL=512*1024*1024
MAX_RECORD=16*1024*1024
MAX_FIELD=1024*1024
MAX_COLUMNS=1024
MAX_ROWS=200_000
MAX_PARTS=4096

class SliceError(Exception):pass
class Cancelled(Exception):pass

@dataclass(frozen=True)
class Options:
    rows_per_part:int|None=1000
    byte_budget:int|None=None
    encoding:str='auto'
    delimiter:str='auto'
    output_delimiter:str='same'
    header:bool=True
    bom:bool=True
    escape_formulas:bool=False
    max_rows:int=MAX_ROWS
    max_parts:int=MAX_PARTS

@dataclass
class Plan:
    report:dict
    signature:tuple
    digests:list[str]  # internal exact preview verification; never exported as public report
    options:Options


def check_cancel(cancel):
    if cancel is not None and cancel.is_set():raise Cancelled('Operation cancelled')

def source_signature(path:Path):
    attrs=path.stat()
    if not stat.S_ISREG(attrs.st_mode) or attrs.st_size>MAX_INPUT:raise SliceError('Choose a regular local table up to 128 MiB.')
    return (attrs.st_dev,attrs.st_ino,attrs.st_size,attrs.st_mtime_ns,attrs.st_ctime_ns)

def validate(options:Options):
    if (options.rows_per_part is None)==(options.byte_budget is None):raise SliceError('Specify exactly one criterion: rows per part or byte budget.')
    if options.rows_per_part is not None and not 1<=options.rows_per_part<=1_000_000:raise SliceError('Rows per part must be 1–1,000,000.')
    if options.byte_budget is not None and not 1<=options.byte_budget<=MAX_INPUT:raise SliceError('Part budget must be 1 byte–128 MiB.')
    if options.encoding not in ENCODINGS or options.delimiter not in ('auto',*DELIMITERS) or options.output_delimiter not in ('same',*DELIMITERS):raise SliceError('Unsupported input/output format option.')
    if not 1<=options.max_rows<=1_000_000 or not 1<=options.max_parts<=10_000:raise SliceError('Limits must be 1–1,000,000 rows and 1–10,000 parts.')


def detect_format(path:Path,options:Options):
    with path.open('rb') as f:raw=f.read(65536)
    bom=None
    for mark,enc in ((codecs.BOM_UTF32_LE,'utf-32'),(codecs.BOM_UTF32_BE,'utf-32'),(codecs.BOM_UTF8,'utf-8-sig'),(codecs.BOM_UTF16_LE,'utf-16'),(codecs.BOM_UTF16_BE,'utf-16')):
        if raw.startswith(mark):bom=enc;break
    encoding=(bom or 'utf-8') if options.encoding=='auto' else options.encoding
    if options.encoding=='auto' and not bom and b'\x00' in raw:raise SliceError('BOM-less NUL bytes in sample; choose known encoding explicitly.')
    try:sample=codecs.getincrementaldecoder(encoding)(errors='strict').decode(raw,final=len(raw)<65536)
    except UnicodeError as exc:raise SliceError('Could not decode sample. Choose the known encoding; legacy encodings are not guessed.') from exc
    notes=[];delimiter=options.delimiter
    if delimiter=='auto':
        scores=[]
        for name,char in DELIMITERS.items():
            widths=[]
            try:
                for i,row in enumerate(csv.reader(io.StringIO(sample,newline=''),delimiter=char,strict=False)):
                    if i>=40:break
                    if row:widths.append(len(row))
            except csv.Error:pass
            multi=[(n,width) for width,n in Counter(widths).items() if width>1]
            if multi:
                support,width=max(multi);scores.append((support,support/max(1,len(widths)),name))
        scores.sort(reverse=True)
        # Competing delimiters can parse different numbers of logical records,
        # especially with multiline quoted fields. A larger support count is
        # not evidence that the delimiter is correct when both shapes agree.
        plausible=[name for support,ratio,name in scores if support>=1 and ratio>=0.9]
        if len(plausible)>1:
            raise SliceError('Multiple plausible delimiters in sample. Select the known source delimiter explicitly and preview again.')
        if not scores:
            delimiter='tab' if path.suffix.casefold()=='.tsv' else 'comma';notes.append('No multi-column delimiter identified; using extension convention for single-column data.')
        elif len(scores)>1 and scores[0][:2]==scores[1][:2]:raise SliceError('Ambiguous delimiter sample. Select the known delimiter explicitly.')
        else:
            delimiter=scores[0][2]
            if scores[0][0]<2:notes.append('Only one multi-column sample record; confirm delimiter manually if uncertain.')
    out=delimiter if options.output_delimiter=='same' else options.output_delimiter
    return encoding,delimiter,out,notes


def formula_risky(value:str)->bool:
    i=0
    while i<len(value) and (value[i].isspace() or unicodedata.category(value[i]) in ('Cf','Cc')):
        if value[i] in '\t\r\n':return True
        i+=1
    return i<len(value) and value[i] in '=+-@＝＋－＠'


def serialize(row:list[str],delimiter:str,escape:bool)->tuple[bytes,int]:
    if len(row)>MAX_COLUMNS:raise SliceError('Record exceeds the 1,024-column limit.')
    risky=sum(formula_risky(value) for value in row)
    if escape:row=["'"+value if formula_risky(value) else value for value in row]
    text=io.StringIO(newline='');csv.writer(text,delimiter=delimiter,quoting=csv.QUOTE_ALL,lineterminator='\r\n').writerow(row)
    data=text.getvalue().encode('utf-8')
    if len(data)>MAX_RECORD:raise SliceError('Encoded logical record exceeds 16 MiB.')
    return data,risky


def process(source:Path,options:Options,stage:Path|None=None,cancel=None,progress=None)->Plan:
    validate(options);check_cancel(cancel);initial=source_signature(source);csv.field_size_limit(MAX_FIELD)
    encoding,delimiter,out,notes=detect_format(source,options);parts=[];digests=[];total=0;records=0;data_rows=0;ragged=0;source_formula=0;header_formula=0;escaped=0
    header_bytes=b'';prefix=codecs.BOM_UTF8 if options.bom else b'';expected=None;part_rows=0;part_size=0;digest=None;part_file=None;filename=''
    ext='.tsv' if out=='tab' else '.csv'
    def add(data):
        nonlocal part_size,total
        if total+len(data)>MAX_TOTAL:raise SliceError('Total serialized output would exceed 512 MiB.')
        if options.byte_budget is not None and part_size+len(data)>options.byte_budget:raise SliceError('One logical record plus repeated header/BOM exceeds the target byte budget.')
        digest.update(data);part_size+=len(data);total+=len(data)
        if part_file is not None:part_file.write(data)
    def start_part():
        nonlocal part_rows,part_size,digest,part_file,filename,escaped
        check_cancel(cancel)
        if len(parts)>=options.max_parts:raise SliceError('Part count limit reached; no output published.')
        filename=f'part-{len(parts)+1:06d}{ext}';part_rows=0;part_size=0;digest=hashlib.sha256()
        if stage is not None:part_file=(stage/filename).open('xb')
        add(prefix);add(header_bytes)
        if options.escape_formulas:escaped+=header_formula
    def finish_part():
        nonlocal part_file
        if part_file is not None:
            part_file.flush();part_file.close();part_file=None
            if (stage/filename).stat().st_size!=part_size:raise SliceError('Staged output length does not match preview count.')
        parts.append({'part':len(parts)+1,'filename':filename,'data_rows':part_rows,'bytes':part_size});digests.append(digest.hexdigest())
    try:
        with source.open('r',encoding=encoding,newline='',errors='strict') as f:
            reader=csv.reader(f,delimiter=DELIMITERS[delimiter],strict=True)
            first=next(reader,None)
            if first is None:raise SliceError('Input contains no logical records.')
            expected=len(first)
            if options.header:
                records=1;header_bytes,header_formula=serialize(first,DELIMITERS[out],options.escape_formulas);source_formula+=header_formula
                rows=reader
                if not first:notes.append('First logical record is an empty header; it will be repeated as selected.')
            else:rows=itertools.chain([first],reader)
            start_part()
            for row in rows:
                check_cancel(cancel);records+=1
                if records>options.max_rows:raise SliceError('Record limit reached; no complete preview/export.')
                if progress and records%1000==1:progress('records',records)
                data,risky=serialize(row,DELIMITERS[out],options.escape_formulas);source_formula+=risky
                if len(row)!=expected:ragged+=1
                if (options.rows_per_part is not None and part_rows>=options.rows_per_part) or (options.byte_budget is not None and part_rows>0 and part_size+len(data)>options.byte_budget):
                    finish_part();start_part()
                if options.byte_budget is not None and part_size+len(data)>options.byte_budget:
                    raise SliceError(f'Logical record {records} plus repeated header/BOM exceeds the part budget. Increase target or use row-count mode.')
                add(data);part_rows+=1;data_rows+=1
                if options.escape_formulas:escaped+=risky
            finish_part()
    except UnicodeError as exc:raise SliceError('Input could not be decoded using the selected encoding; no output published.') from exc
    except csv.Error as exc:raise SliceError('CSV quoting or field-size error; no output published.') from exc
    finally:
        if part_file is not None:part_file.close()
    if source_signature(source)!=initial:raise SliceError('Source file changed during processing; retry.')
    if records==0:raise SliceError('No records to split.')
    if ragged:notes.append('Uneven row lengths detected; every logical field/row is kept. No cells are silently padded or truncated.')
    if source_formula:notes.append('Formula-like cells detected. '+'Apostrophes will be added to flagged values.' if options.escape_formulas else 'Formula-like cells detected and preserved by default. Treat untrusted spreadsheet data cautiously.')
    notes.append('Output uses UTF-8, standard double-quote escaping and CRLF record separators; logical fields are preserved except explicit formula escaping.')
    report={'version':VERSION,'source_bytes':initial[2],'input_encoding':encoding,'input_delimiter':delimiter,'output_encoding':'utf-8-sig' if options.bom else 'utf-8',
            'output_delimiter':out,'header_repeated':options.header,'records':records,'data_rows':data_rows,'expected_columns':expected,'ragged_data_rows':ragged,
            'formula_like_source_cells':source_formula,'formula_like_header_cells':header_formula,'formula_cells_escaped_in_output':escaped,'formula_policy':'escape' if options.escape_formulas else 'preserve',
            'split_mode':'rows' if options.rows_per_part is not None else 'bytes','rows_per_part':options.rows_per_part,'byte_budget':options.byte_budget,
            'part_count':len(parts),'total_bytes':total,'parts':parts,'notes':notes}
    return Plan(report,initial,digests,options)


def preview(source:Path,options:Options,cancel=None,progress=None)->Plan:return process(source,options,None,cancel,progress)


def file_identity(path:Path):
    attrs=path.lstat();return (attrs.st_dev,attrs.st_ino)


def verify_file(path:Path,expected_bytes:int,expected_hash:str,cancel):
    if path.stat().st_size!=expected_bytes:raise SliceError('Published part byte length differs from verified preview.')
    h=hashlib.sha256()
    with path.open('rb') as f:
        while True:
            check_cancel(cancel);chunk=f.read(1024*1024)
            if not chunk:break
            h.update(chunk)
    if h.hexdigest()!=expected_hash:raise SliceError('Published part content differs from verified preview.')


def publish(stage:Path,dest:Path,plan:Plan,cancel=None,progress=None):
    # Never rename over a pre-existing directory (POSIX rename could replace empty dir).
    check_cancel(cancel);dest.mkdir();directory_id=file_identity(dest);owned=[];completed=False
    def ensure_dest():
        attrs=dest.lstat()
        if not stat.S_ISDIR(attrs.st_mode) or (attrs.st_dev,attrs.st_ino)!=directory_id:
            raise SliceError('New output directory changed during publication; stopped.')
    try:
        for i,(part,expected_digest) in enumerate(zip(plan.report['parts'],plan.digests),1):
            check_cancel(cancel);ensure_dest();source=stage/part['filename'];target=dest/part['filename']
            try:
                identity=file_identity(source);os.link(source,target);owned.append((target,identity))
            except FileExistsError:raise SliceError('A destination entry appeared while publishing; not overwritten.')
            except OSError:
                # On filesystems without hard links, use exclusive creation then verification.
                with source.open('rb') as src,target.open('xb') as out:
                    attrs=os.fstat(out.fileno());owned.append((target,(attrs.st_dev,attrs.st_ino)))
                    while True:
                        check_cancel(cancel);chunk=src.read(1024*1024)
                        if not chunk:break
                        out.write(chunk)
                    out.flush()
            verify_file(target,part['bytes'],expected_digest,cancel)
            if progress:progress('publish',i)
        check_cancel(cancel);ensure_dest()
        # Completion marker is written last. It includes no personal row values, hashes, or source path.
        marker=dest/'COMPLETE.json'
        with marker.open('xb') as f:
            attrs=os.fstat(f.fileno());owned.append((marker,(attrs.st_dev,attrs.st_ino)))
            f.write((json.dumps(plan.report,ensure_ascii=True,indent=2)+'\n').encode('utf-8'));f.flush();os.fsync(f.fileno())
        completed=True
    finally:
        if not completed:
            failed=False
            for path,identity in reversed(owned):
                try:
                    if identity[1] and file_identity(path)==identity:path.unlink()
                    else:failed=True
                except FileNotFoundError:pass
                except OSError:failed=True
            try:
                if directory_id[1] and file_identity(dest)==directory_id:dest.rmdir()
                else:failed=True
            except FileNotFoundError:pass
            except OSError:failed=True
            if failed:raise SliceError('Output cleanup could not be fully verified. Incomplete folder may remain; foreign entries were not removed.')


def split(source:Path,dest:Path,options:Options,expected:Plan|None=None,cancel=None,progress=None)->dict:
    validate(options);check_cancel(cancel)
    if dest.exists() or dest.is_symlink():raise SliceError('Choose a new output directory; existing directories are never overwritten.')
    if not dest.parent.is_dir():raise SliceError('Destination parent folder must already exist.')
    expected=expected or preview(source,options,cancel,progress)
    if expected.options!=options or expected.signature!=source_signature(source):raise SliceError('Source or options changed since preview. Generate a new preview.')
    with tempfile.TemporaryDirectory(prefix='.dataslice-',dir=dest.parent) as temp:
        stage=Path(temp);actual=process(source,options,stage,cancel,progress)
        if actual.signature!=expected.signature or actual.report!=expected.report or actual.digests!=expected.digests:
            raise SliceError('Encoded parts differ from the verified preview; no output published.')
        check_cancel(cancel);publish(stage,dest,actual,cancel,progress)
    return actual.report


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--version',action='version',version=VERSION);sub=p.add_subparsers(dest='operation',required=True)
    def common(parser):
        parser.add_argument('--file',required=True,type=Path);mode=parser.add_mutually_exclusive_group(required=True);mode.add_argument('--rows',type=int);mode.add_argument('--target-bytes',type=int);mode.add_argument('--target-kib',type=float)
        parser.add_argument('--encoding',choices=ENCODINGS,default='auto');parser.add_argument('--delimiter',choices=['auto',*DELIMITERS],default='auto');parser.add_argument('--out-delimiter',choices=['same',*DELIMITERS],default='same');parser.add_argument('--no-header',action='store_true');parser.add_argument('--no-bom',action='store_true');parser.add_argument('--escape-formulas',action='store_true');parser.add_argument('--max-rows',type=int,default=MAX_ROWS);parser.add_argument('--max-parts',type=int,default=MAX_PARTS)
    a=sub.add_parser('preview');common(a);b=sub.add_parser('split');common(b);b.add_argument('--output-dir',required=True,type=Path)
    args=p.parse_args(argv)
    try:
        budget=args.target_bytes if args.target_bytes is not None else int(args.target_kib*1024) if args.target_kib is not None else None
        options=Options(args.rows,budget,args.encoding,args.delimiter,args.out_delimiter,not args.no_header,not args.no_bom,args.escape_formulas,args.max_rows,args.max_parts)
        if args.operation=='preview':r=preview(args.file,options).report
        else:r=split(args.file,args.output_dir,options)
        if r['formula_like_source_cells'] and r['formula_policy']=='preserve':print('Warning: formula-like cells preserved; treat spreadsheet data cautiously.',file=sys.stderr)
        print(json.dumps(r,ensure_ascii=True,indent=2));return 0
    except (SliceError,ValueError,OSError,OverflowError) as err:print('DataSlice: '+str(err),file=sys.stderr);return 2
    except KeyboardInterrupt:return 130

if __name__=='__main__':raise SystemExit(main())
