"""Local streamed SHA-256/SHA-512 verification, with no network or execution."""
from __future__ import annotations
import argparse,hashlib,json,os,re,stat,sys
from pathlib import Path
from dataclasses import dataclass
ALGORITHMS={'sha256':64,'sha512':128}
MAX_MANIFEST=4*1024*1024
MAX_ENTRIES=20000
MAX_FILE=64*1024**3
NOTICE='Checksum matching proves byte equality to the supplied digest, not publisher identity or safety. Verify the checksum through a trusted independent source. Without a trusted expected size, truncation cannot be distinguished from another checksum mismatch.'
class ProofError(ValueError):pass
@dataclass(frozen=True)
class Expected:
    algorithm:str
    digest:str
    size:int|None=None

def expected(digest,algorithm='auto',size=None):
    value=digest.strip().lower()
    if not re.fullmatch('[a-f0-9]+',value):raise ProofError('Expected checksum must be hexadecimal.')
    if algorithm=='auto':algorithm=next((a for a,n in ALGORITHMS.items() if n==len(value)),'')
    if algorithm not in ALGORITHMS or len(value)!=ALGORITHMS[algorithm]:raise ProofError('Checksum length must match SHA-256 or SHA-512.')
    if size is not None and (not isinstance(size,int) or isinstance(size,bool) or size<0):raise ProofError('Expected size must be a nonnegative byte count.')
    return Expected(algorithm,value,size)

def parse_manifest(path):
    try:
        if not stat.S_ISREG(Path(path).stat().st_mode):raise ProofError('Choose a regular checksum manifest.')
        with Path(path).open('rb') as f:raw=f.read(MAX_MANIFEST+1)
    except OSError as e:raise ProofError('Unable to read manifest.') from e
    if len(raw)>MAX_MANIFEST:raise ProofError('Manifest exceeds 4 MiB limit.')
    try:text=raw.decode('utf-8-sig')
    except UnicodeError as e:raise ProofError('Use a UTF-8 checksum manifest.') from e
    records={};count=0
    for i,line in enumerate(text.splitlines(),1):
        if not line.strip() or line.lstrip().startswith('#'):continue
        # GNU sha256sum/sha512sum and BSD SHA256(name) = digest.
        g=re.fullmatch(r'([A-Fa-f0-9]{64}|[A-Fa-f0-9]{128}) [ *](.+)',line)
        b=re.fullmatch(r'(SHA256|SHA512) \((.+)\) = ([A-Fa-f0-9]+)',line,re.I)
        if b:
            algo,name,digest=b.groups();e=expected(digest,algo.lower())
        elif g:
            digest,name=g.groups();e=expected(digest)
        else:raise ProofError(f'Unsupported checksum entry at line {i}.')
        # Never interpret supplied manifest filenames as paths to open.
        if '\x00' in name or not name.strip():raise ProofError(f'Invalid checksum filename at line {i}.')
        basename=name.replace('\\','/').rsplit('/',1)[-1]
        if not basename or basename in ('.','..'):raise ProofError(f'Invalid checksum filename at line {i}.')
        records.setdefault(basename,[]).append(e)
        count+=1
        if count>MAX_ENTRIES:raise ProofError('Manifest entry limit exceeded.')
    if not records:raise ProofError('Manifest contains no supported checksums.')
    return records

def resolve(records,filename,algorithm='auto'):
    # Treat case-folded alternatives as uncertain, even on case-sensitive hosts.
    matching=[e for n,entries in records.items() if n.casefold()==filename.casefold() for e in entries]
    if algorithm!='auto':matching=[e for e in matching if e.algorithm==algorithm]
    if not matching:return 'missing',None
    if len(matching)!=1:return 'ambiguous',None
    # Require exact spelling as well as an unambiguous entry.
    if not any(n==filename and matching[0] in entries for n,entries in records.items()):return 'ambiguous',None
    return 'resolved',matching[0]

def verify(path,reference,progress=None,cancel=None):
    p=Path(path);digest=hashlib.new(reference.algorithm);total=0
    def sig(s):return (s.st_dev,s.st_ino,s.st_size,s.st_ctime_ns,s.st_mtime_ns)
    try:
        initial=p.stat()
        if not stat.S_ISREG(initial.st_mode) or initial.st_size>MAX_FILE:raise ProofError('Choose a regular file up to 64 GiB.')
        with p.open('rb') as f:
            before=os.fstat(f.fileno())
            if sig(initial)!=sig(before):raise ProofError('File changed before verification.')
            while True:
                if cancel and cancel.is_set():raise ProofError('Verification cancelled.')
                chunk=f.read(1024*1024)
                if not chunk:break
                total+=len(chunk)
                if total>MAX_FILE:raise ProofError('File exceeds size limit.')
                digest.update(chunk)
                if progress:progress(total,initial.st_size)
            after=os.fstat(f.fileno())
        final=p.stat()
        if sig(before)!=sig(after) or sig(after)!=sig(final) or total!=initial.st_size:raise ProofError('File changed during verification.')
    except OSError as e:raise ProofError('Unable to read selected file.') from e
    actual=digest.hexdigest()
    status=('truncated-relative-to-expected-size' if reference.size is not None and total<reference.size else
            'size-mismatch' if reference.size is not None and total!=reference.size else
            'match' if actual==reference.digest else 'checksum-mismatch')
    return {'status':status,'algorithm':reference.algorithm,'bytes':total,'expected_bytes':reference.size,'digest_matches':actual==reference.digest,
            'expected_sha':reference.digest,'actual_sha':actual}
def report_files(paths,reference=None,records=None,algorithm='auto',include_names=False,progress=None,cancel=None):
    rows=[]
    for i,p in enumerate(paths,1):
        if cancel and cancel.is_set():raise ProofError('Verification cancelled.')
        e=reference;state='resolved'
        if records is not None:state,e=resolve(records,Path(p).name,algorithm)
        if state!='resolved':row={'status':state+'-manifest-name','algorithm':None,'digest_matches':None}
        else:row=verify(p,e,lambda x,y:progress(i,x,y) if progress else None,cancel)
        row['file_number']=i
        if include_names:row['basename']=Path(p).name
        rows.append(row)
    return {'schema':1,'files':rows,'notice':NOTICE}

def save_report(report,path):
    with Path(path).open('x',encoding='utf-8') as f:json.dump(report,f,indent=2);f.write('\n')
def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('files',type=Path,nargs='+')
    group=p.add_mutually_exclusive_group(required=True);group.add_argument('--checksum');group.add_argument('--manifest',type=Path)
    p.add_argument('--algorithm',choices=('auto',*ALGORITHMS),default='auto');p.add_argument('--expected-bytes',type=int)
    p.add_argument('--include-names',action='store_true');p.add_argument('--report',type=Path)
    a=p.parse_args(argv)
    try:
        if a.checksum:
            if len(a.files)!=1:raise ProofError('Pasted checksum requires exactly one file.')
            ref=expected(a.checksum,a.algorithm,a.expected_bytes);records=None
        else:
            if a.expected_bytes is not None:raise ProofError('Expected byte count requires a pasted checksum.')
            records=parse_manifest(a.manifest);ref=None
        report=report_files(a.files,ref,records,a.algorithm,a.include_names)
        if a.report:save_report(report,a.report)
        print(json.dumps(report,indent=2));return 0 if all(r['status']=='match' for r in report['files']) else 1
    except (ProofError,OSError) as e:
        print(str(e) if isinstance(e,ProofError) else 'Unable to create new report.',file=sys.stderr);return 2
if __name__=='__main__':raise SystemExit(main())
