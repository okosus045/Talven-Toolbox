"""Split or rejoin selected local files with streamed SHA-256 integrity checks."""
from __future__ import annotations
import argparse,hashlib,json,math,os,re,stat,sys
from pathlib import Path
MAX_FILE=64*1024**3
MAX_PARTS=512
BLOCK=1024*1024
MAX_MANIFEST=1024*1024
HEX=re.compile(r'[0-9a-f]{64}')
class SplitError(ValueError):pass
class Cancelled(SplitError):pass
def check(cancel):
    if cancel is not None and cancel.is_set():raise Cancelled('Operation cancelled.')
def sig(st):return (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns)
def reparse(st):return bool(getattr(st,'st_file_attributes',0)&0x400)
def part_name(i):return f'part-{i:06d}.bin'
def read_file(path):
    before=path.lstat()
    if not stat.S_ISREG(before.st_mode) or reparse(before) or before.st_size>MAX_FILE:raise SplitError('Choose a regular local file up to 64 GiB; links are not supported.')
    fd=os.open(path,os.O_RDONLY|getattr(os,'O_BINARY',0)|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0))
    try:
        if sig(os.fstat(fd))!=sig(before):raise SplitError('Input changed before reading.')
        stream=os.fdopen(fd,'rb');fd=None
        return stream,before
    finally:
        if fd is not None:os.close(fd)
def unchanged(path,stream,before):
    if sig(os.fstat(stream.fileno()))!=sig(before) or sig(path.lstat())!=sig(before):raise SplitError('Input changed during operation.')
def safe_folder(path):
    p=Path(os.path.abspath(path))
    for component in (p,*p.parents):
        st=component.lstat()
        if not stat.S_ISDIR(st.st_mode) or reparse(st):raise SplitError('Select a real folder, without links or reparse points.')
    return p
def output_matches(path,fd):
    a=path.lstat();b=os.fstat(fd)
    return (bool(a.st_ino and b.st_ino) and (a.st_dev,a.st_ino)==(b.st_dev,b.st_ino)
            and stat.S_ISREG(a.st_mode) and not reparse(a))
def remove_owned(path,fd):
    if fd is None:return False
    try:
        if not output_matches(path,fd):return False
        path.unlink();return True
    except FileNotFoundError:return True
    except OSError:return False
def verify_owned_paths(owned):
    for path,fd in owned:
        if not output_matches(path,fd):raise SplitError('Output path changed or its identity cannot be verified.')
def new_stream(path,owned):
    fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY|getattr(os,'O_BINARY',0),0o600)
    try:
        hold=os.dup(fd);owned.append((path,hold))
        stream=os.fdopen(fd,'wb');fd=None
        return stream
    finally:
        if fd is not None:os.close(fd)
def cleanup(owned):
    failed=False
    for p,fd in reversed(owned):
        if not remove_owned(p,fd):failed=True
    return failed
def close_owned(owned):
    for p,fd in owned:os.close(fd)
def validate_manifest(raw):
    if not isinstance(raw,dict) or raw.get('schema')!=1 or raw.get('algorithm')!='sha256':raise SplitError('Unsupported manifest.')
    size,chunk,parts,whole=raw.get('bytes'),raw.get('part_bytes'),raw.get('parts'),raw.get('sha256')
    def integer(x):return isinstance(x,int) and not isinstance(x,bool)
    if not integer(size) or not 0<=size<=MAX_FILE or not integer(chunk) or not 1<=chunk<=MAX_FILE or not isinstance(whole,str) or not HEX.fullmatch(whole):raise SplitError('Invalid manifest size/hash.')
    count=max(1,(size+chunk-1)//chunk)
    if count>MAX_PARTS or not isinstance(parts,list) or len(parts)!=count:raise SplitError('Invalid part count.')
    for i,p in enumerate(parts,1):
        wanted=min(chunk,max(0,size-(i-1)*chunk))
        if not isinstance(p,dict) or p.get('name')!=part_name(i) or not integer(p.get('bytes')) or p['bytes']!=wanted or not isinstance(p.get('sha256'),str) or not HEX.fullmatch(p['sha256']):
            raise SplitError('Invalid, duplicate, or unsafe part entry.')
    return raw
def load_manifest(path):
    path=Path(path);s,before=read_file(path)
    with s:
        raw=s.read(MAX_MANIFEST+1);unchanged(path,s,before)
    if len(raw)>MAX_MANIFEST:raise SplitError('Manifest exceeds limit.')
    try:
        def unique(items):
            result={}
            for key,val in items:
                if key in result:raise SplitError('Duplicate manifest field.')
                result[key]=val
            return result
        data=json.loads(raw,object_pairs_hook=unique)
    except (UnicodeError,json.JSONDecodeError) as e:raise SplitError('Malformed checksum manifest.') from e
    return validate_manifest(data)
def split(source,outdir,part_bytes,cancel=None,progress=None):
    if not isinstance(part_bytes,int) or isinstance(part_bytes,bool) or not 1<=part_bytes<=MAX_FILE:raise SplitError('Part size must be 1 byte to 64 GiB.')
    source=Path(source);outdir=Path(outdir);safe_folder(outdir.parent)
    stream,before=read_file(source);owned=[];whole=hashlib.sha256();parts=[];done=0
    with stream:
        size=before.st_size;count=max(1,(size+part_bytes-1)//part_bytes)
        if count>MAX_PARTS:raise SplitError('Maximum 512 parts. Increase part size.')
        check(cancel);outdir.mkdir()
        try:
            for i in range(1,count+1):
                check(cancel);name=part_name(i);remaining=min(part_bytes,max(0,size-done));written=0;digest=hashlib.sha256()
                with new_stream(outdir/name,owned) as out:
                    while remaining:
                        check(cancel);data=stream.read(min(remaining,BLOCK))
                        if not data:raise SplitError('Source became shorter during splitting.')
                        out.write(data);digest.update(data);whole.update(data);remaining-=len(data);done+=len(data);written+=len(data)
                        if progress:progress(done,size)
                    out.flush()
                parts.append({'name':name,'bytes':written,'sha256':digest.hexdigest()})
            if stream.read(1):raise SplitError('Source grew during splitting.')
            unchanged(source,stream,before);check(cancel)
            manifest={'schema':1,'algorithm':'sha256','bytes':size,'part_bytes':part_bytes,'sha256':whole.hexdigest(),'parts':parts}
            with new_stream(outdir/'manifest.json',owned) as out:out.write((json.dumps(manifest,indent=2)+'\n').encode());out.flush()
            verify_owned_paths(owned)
            return manifest
        except BaseException as e:
            failed=cleanup(owned)
            if failed:raise SplitError('Split failed; uncertain outputs retained. Inspect the new directory manually.') from e
            # Deliberately retain now-empty output directory: directory identity was not pinned.
            raise
        finally:close_owned(owned)
def rejoin(manifest_path,parts_dir,output,cancel=None,progress=None):
    manifest=load_manifest(manifest_path);parts_dir=safe_folder(parts_dir);output=Path(output);safe_folder(output.parent)
    owned=[];whole=hashlib.sha256();total=0
    check(cancel)
    try:
        with new_stream(output,owned) as out:
            for part in manifest['parts']:
                check(cancel);path=parts_dir/part['name']
                try:s,before=read_file(path)
                except OSError as e:raise SplitError(f'Missing or unreadable part {part["name"]}.') from e
                with s:
                    if before.st_size!=part['bytes']:raise SplitError(f'Size mismatch in {part["name"]}.')
                    digest=hashlib.sha256();count=0
                    while True:
                        check(cancel);data=s.read(BLOCK)
                        if not data:break
                        count+=len(data)
                        if count>part['bytes']:raise SplitError(f'Part grew during reading: {part["name"]}.')
                        out.write(data);digest.update(data);whole.update(data);total+=len(data)
                        if progress:progress(total,manifest['bytes'])
                    unchanged(path,s,before)
                    if count!=part['bytes'] or digest.hexdigest()!=part['sha256']:raise SplitError(f'Checksum mismatch in {part["name"]}.')
                check(cancel)
            if total!=manifest['bytes'] or whole.hexdigest()!=manifest['sha256']:raise SplitError('Whole-file checksum mismatch.')
            out.flush()
        verify_owned_paths(owned)
        return {'bytes':total,'sha256':whole.hexdigest(),'parts':len(manifest['parts'])}
    except BaseException as e:
        if cleanup(owned):raise SplitError('Rejoin failed; uncertain output retained. Inspect manually.') from e
        raise
    finally:close_owned(owned)
def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    a=sub.add_parser('split');a.add_argument('source',type=Path);a.add_argument('directory',type=Path);a.add_argument('--part-bytes',required=True,type=int)
    a=sub.add_parser('rejoin');a.add_argument('manifest',type=Path);a.add_argument('parts_directory',type=Path);a.add_argument('output',type=Path)
    args=p.parse_args(argv)
    try:
        data=split(args.source,args.directory,args.part_bytes) if args.command=='split' else rejoin(args.manifest,args.parts_directory,args.output)
        print(json.dumps(data,indent=2));return 0
    except (OSError,SplitError) as e:print(str(e) if isinstance(e,SplitError) else 'Unable to read or create selected path (existing outputs are never overwritten).',file=sys.stderr);return 2
if __name__=='__main__':raise SystemExit(main())
