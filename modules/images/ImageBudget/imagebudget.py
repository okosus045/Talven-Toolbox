#!/usr/bin/env python3
"""Local image conversion with verified byte budget and explicit new-file export."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import io
import json
import math
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import threading
import time
import warnings

VERSION='0.1.0'
MAX_INPUT_BYTES=48*1024*1024
MAX_OUTPUT_BYTES=32*1024*1024
MAX_PIXELS=25_000_000
MAX_DIMENSION=8192
MAX_ATTEMPTS=14

class BudgetError(Exception):pass
class Cancelled(Exception):pass

@dataclass(frozen=True)
class Options:
    format:str='jpeg'
    target_bytes:int=500*1024
    max_width:int=8192
    max_height:int=8192
    quality_min:int=35
    quality_max:int=95
    matte:str|None=None
    keep_dimensions:bool=False
    keep_metadata:bool=False

@dataclass
class Preview:
    data:bytes
    report:dict


def validate(options:Options):
    if options.format not in ('jpeg','png'):raise BudgetError('Output format must be JPEG or PNG.')
    if not isinstance(options.target_bytes,int) or not 1<=options.target_bytes<=MAX_OUTPUT_BYTES:raise BudgetError('Target must be 1 byte–32 MiB.')
    if not all(isinstance(n,int) and 1<=n<=MAX_DIMENSION for n in (options.max_width,options.max_height)):raise BudgetError('Maximum dimensions must be 1–8192 pixels.')
    if not 1<=options.quality_min<=options.quality_max<=95:raise BudgetError('JPEG quality range must be 1–95, minimum no greater than maximum.')
    if options.matte is not None and not re.fullmatch(r'#[0-9a-fA-F]{6}',options.matte):raise BudgetError('Matte must be a color such as #ffffff.')


def source_stat(path:Path):
    attrs=path.stat()
    if not stat.S_ISREG(attrs.st_mode) or attrs.st_size<=0 or attrs.st_size>MAX_INPUT_BYTES:raise BudgetError('Choose a regular nonempty image up to 48 MiB.')
    return (attrs.st_dev,attrs.st_ino,attrs.st_size,attrs.st_mtime_ns,attrs.st_ctime_ns)


def pillow():
    try:
        from PIL import Image,ImageOps,UnidentifiedImageError
        return Image,ImageOps,UnidentifiedImageError
    except (ImportError,OSError) as exc:raise BudgetError('ImageBudget requires Pillow. Install requirements.txt.') from exc


def fit(w:int,h:int,max_w:int,max_h:int)->tuple[int,int]:
    scale=min(1.0,max_w/w,max_h/h)
    return max(1,min(max_w,int(w*scale))),max(1,min(max_h,int(h*scale)))


def shrink(original:tuple[int,int],current:tuple[int,int],size:int,target:int)->tuple[int,int]:
    factor=min(.90,max(.18,math.sqrt(target/max(1,size))*.93))
    w,h=current;limit_w=max(1,int(w*factor));limit_h=max(1,int(h*factor))
    return fit(*original,limit_w,limit_h)


def encode(pixels,fmt:str,quality:int|None,meta:dict)->bytes:
    sink=io.BytesIO()
    if fmt=='jpeg':pixels.save(sink,format='JPEG',quality=quality,optimize=True,progressive=True,**meta)
    else:pixels.save(sink,format='PNG',optimize=True,compress_level=9,**meta)
    return sink.getvalue()


def jpeg_search(pixels,options:Options,meta:dict)->tuple[bytes|None,int|None,int,int]:
    """Binary search qualities, retaining only actual encoded candidates under budget.

    Encoder size is not guaranteed strictly monotonic; best tested candidate only.
    Returns data, quality, smallest tested byte count, number of encodes.
    """
    target=options.target_bytes;lo=options.quality_min;hi=options.quality_max
    high=encode(pixels,'jpeg',hi,meta);attempts=1
    if len(high)<=target:return high,hi,len(high),attempts
    if lo==hi:return None,None,len(high),attempts
    low=encode(pixels,'jpeg',lo,meta);attempts+=1;smallest=min(len(low),len(high))
    if len(low)>target:return None,None,smallest,attempts
    best,best_q=low,lo;left=lo+1;right=hi-1
    while left<=right:
        mid=(left+right)//2;candidate=encode(pixels,'jpeg',mid,meta);attempts+=1;smallest=min(smallest,len(candidate))
        if len(candidate)<=target:
            if mid>best_q:best,best_q=candidate,mid
            left=mid+1
        else:right=mid-1
    return best,best_q,smallest,attempts


def prepare(source,options,Image,ImageOps):
    raw_size=source.size;source_format=source.format;notes=[]
    if source_format not in {'JPEG','PNG','WEBP','BMP','GIF','TIFF'}:raise BudgetError('Unsupported input format; select JPEG, PNG, WebP, BMP, GIF or TIFF.')
    if getattr(source,'n_frames',1)!=1:raise BudgetError('Animated/multi-frame images are not supported; no frame is discarded silently.')
    if source.width>MAX_DIMENSION or source.height>MAX_DIMENSION or source.width*source.height>MAX_PIXELS:raise BudgetError('Image exceeds 8192 pixels per side or 25 million pixels.')
    source.load()
    try:orientation=source.getexif().get(274,1)
    except (ValueError,OSError,TypeError):orientation=1
    oriented=ImageOps.exif_transpose(source)
    if orientation in (2,3,4,5,6,7,8):notes.append('EXIF orientation was applied before aspect-ratio calculation.')
    if oriented.mode not in ('RGB','RGBA','L','LA','P','1','CMYK','I;16','I;16B','I;16L'):
        raise BudgetError('Unsupported pixel mode; convert explicitly to an ordinary RGB/RGBA image first.')
    high_depth=oriented.mode.startswith('I;16')
    if high_depth and options.format!='png':raise BudgetError('16-bit grayscale is only supported for PNG output without resizing.')
    alpha_mode=oriented.mode in ('RGBA','LA') or 'transparency' in oriented.info
    if alpha_mode:
        rgba=oriented.convert('RGBA');has_transparency=rgba.getchannel('A').getextrema()[0]<255
    else:rgba=None;has_transparency=False
    matte_used=None
    if options.format=='jpeg':
        if has_transparency:
            if options.matte is None:raise BudgetError('JPEG cannot store transparency. Choose an explicit matte color or PNG output.')
            canvas=Image.new('RGBA',oriented.size,options.matte+'ff');canvas=Image.alpha_composite(canvas,rgba);pixels=canvas.convert('RGB');matte_used=options.matte
            notes.append('Transparency composited onto the selected matte; JPEG has no alpha channel.')
        else:
            pixels=oriented.convert('RGB') if oriented.mode!='L' else oriented.copy()
            if oriented.mode=='CMYK':notes.append('CMYK converted to RGB; original color interpretation may differ.')
    else:
        if alpha_mode:pixels=rgba
        elif oriented.mode in ('RGB','L'):pixels=oriented.copy()
        elif oriented.mode=='1':pixels=oriented.convert('L')
        elif high_depth:
            # Pillow accepts native I;16 for PNG; convert endian variants without reducing depth.
            pixels=oriented.convert('I;16') if oriented.mode!='I;16' else oriented.copy()
        else:
            pixels=oriented.convert('RGB')
            if oriented.mode=='CMYK':notes.append('CMYK converted to RGB; original color interpretation may differ.')
    # Copy pixels into fresh image to avoid implicit metadata inheritance.
    fresh=Image.new(pixels.mode,pixels.size);fresh.paste(pixels);pixels=fresh
    metadata={};kept=[]
    if options.keep_metadata:
        profile=oriented.info.get('icc_profile')
        if isinstance(profile,bytes) and len(profile)<=2*1024*1024 and oriented.mode!='CMYK':metadata['icc_profile']=profile;kept.append('ICC')
        try:
            exif=oriented.getexif()
            if exif:
                exif_bytes=exif.tobytes()
                if len(exif_bytes)<=2*1024*1024:metadata['exif']=exif_bytes;kept.append('EXIF')
        except (ValueError,OSError,TypeError):notes.append('EXIF metadata could not be preserved.')
        dpi=oriented.info.get('dpi')
        if isinstance(dpi,(tuple,list)) and len(dpi)==2 and all(isinstance(x,(int,float)) and math.isfinite(x) and 0<x<=100000 for x in dpi):metadata['dpi']=tuple(dpi);kept.append('DPI')
        notes.append('Metadata preservation is explicit/best-effort and may retain private EXIF/GPS. Unsupported text/chunks are not copied.')
    elif oriented.info.get('icc_profile'):
        notes.append('Source color profile removed with metadata; viewing colors may differ.')
    return pixels,metadata,kept,notes,source_format,raw_size,oriented.size,has_transparency,matte_used,high_depth


def make_preview(path:Path,options:Options)->Preview:
    validate(options);before=source_stat(path);Image,ImageOps,UnidentifiedImageError=pillow();Image.MAX_IMAGE_PIXELS=MAX_PIXELS
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error',Image.DecompressionBombWarning)
            with Image.open(path) as source:
                prepared=prepare(source,options,Image,ImageOps)
    except (Image.DecompressionBombError,Image.DecompressionBombWarning,UnidentifiedImageError,OSError,ValueError) as exc:
        raise BudgetError('Image is damaged, unsupported, or exceeds safe decoding limits.') from exc
    pixels,meta,kept,notes,source_format,raw_size,oriented_size,has_alpha,matte_used,high_depth=prepared
    initial=fit(*oriented_size,options.max_width,options.max_height);size=initial
    if options.keep_dimensions and initial!=oriented_size:raise BudgetError('Dimension limit conflicts with Keep dimensions.')
    if high_depth and initial!=oriented_size:raise BudgetError('16-bit grayscale PNG requires original dimensions.')
    attempts=0;quality=None;output=None
    for _ in range(MAX_ATTEMPTS):
        if size!=oriented_size:
            if options.keep_dimensions or high_depth:raise BudgetError('Target cannot be met without reducing dimensions.')
            current=pixels.resize(size,Image.Resampling.LANCZOS)
        else:current=pixels
        try:
            if options.format=='jpeg':
                output,quality,smallest,count=jpeg_search(current,options,meta);attempts+=count
                if output is not None:break
            else:
                data=encode(current,'png',None,meta);attempts+=1;smallest=len(data)
                if smallest<=options.target_bytes:output=data;break
        except (OSError,ValueError,TypeError) as exc:raise BudgetError('Encoder could not write selected image/metadata format. Try stripping metadata.') from exc
        if options.keep_dimensions or high_depth or size==(1,1):break
        new_size=shrink(oriented_size,size,smallest,options.target_bytes)
        if new_size==size:break
        size=new_size
    if output is None:raise BudgetError('Target cannot be met under the selected quality/dimension limits. Try a larger target or allow resizing.')
    if len(output)>options.target_bytes:raise BudgetError('Internal target verification failed; no output produced.')
    if source_stat(path)!=before:raise BudgetError('Source file changed while calculating preview; retry.')
    if size!=oriented_size:notes.append('Resolution reduced with Lanczos; aspect ratio preserved to integer-pixel rounding. Resizing changes pixels, even for PNG.')
    if options.format=='png':notes.append('PNG compression is lossless for the resulting pixel buffer; no palette quantization was used.')
    else:notes.append('JPEG quality is the highest fitting tested candidate, not an exhaustive/global optimum.')
    report={'version':VERSION,'source_format':source_format,'source_bytes':before[2],'source_dimensions':list(raw_size),'oriented_dimensions':list(oriented_size),
            'format':options.format,'target_bytes':options.target_bytes,'output_bytes':len(output),'within_budget':True,'output_dimensions':list(size),
            'jpeg_quality':quality,'encodes':attempts,'resized':size!=oriented_size,'source_transparency':has_alpha,'matte':matte_used,
            'metadata_policy':'keep-supported' if options.keep_metadata else 'strip-source','supported_metadata_kept':kept,'notes':notes}
    return Preview(output,report)


def run_worker(path:Path,options:Options,cancel:threading.Event|None=None,timeout=45)->Preview:
    validate(options);source_stat(path)
    if cancel is not None and cancel.is_set():raise Cancelled('Cancelled')
    from dataclasses import asdict
    with tempfile.TemporaryDirectory(prefix='imagebudget-') as name:
        dest=Path(name)/'encoded.bin'
        payload=json.dumps({'input':str(path.resolve()),'output':str(dest),'options':asdict(options)},ensure_ascii=True)
        cmd=[sys.executable,str(Path(__file__).resolve()),'--_worker',payload]
        flags=getattr(subprocess,'CREATE_NO_WINDOW',0) if os.name=='nt' else 0
        try:proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=flags)
        except OSError as exc:raise BudgetError('Could not launch image worker.') from exc
        deadline=time.monotonic()+timeout
        try:
            while True:
                if cancel is not None and cancel.is_set():raise Cancelled('Cancelled')
                remaining=deadline-time.monotonic()
                if remaining<=0:raise BudgetError('Image processing timed out; no output exported.')
                try:out,_=proc.communicate(timeout=min(.12,remaining));break
                except subprocess.TimeoutExpired:pass
            try:r=json.loads(out.decode('utf-8'))
            except (UnicodeError,json.JSONDecodeError) as exc:raise BudgetError('Local image worker did not return valid results.') from exc
            if proc.returncode or 'error' in r:raise BudgetError(str(r.get('error','Image worker failed.')))
            if not dest.is_file() or dest.stat().st_size>options.target_bytes:raise BudgetError('Encoded preview failed output-size verification.')
            data=dest.read_bytes()
            if len(data)!=r['output_bytes'] or len(data)>options.target_bytes:raise BudgetError('Encoded preview size mismatch.')
            if options.format=='png' and not data.startswith(b'\x89PNG\r\n\x1a\n') or options.format=='jpeg' and not data.startswith(b'\xff\xd8'):
                raise BudgetError('Encoded preview has invalid format signature.')
            return Preview(data,r)
        finally:
            if proc.poll() is None:proc.kill()
            proc.wait()


def save_new(source:Path,dest:Path,preview:Preview):
    fmt=preview.report['format']
    if dest.suffix.lower() not in ({'.jpg','.jpeg'} if fmt=='jpeg' else {'.png'}):raise BudgetError('Destination extension must match encoded format.')
    if source.resolve()==dest.resolve() or dest.exists() or dest.is_symlink():raise BudgetError('Choose a new file, not the original or an existing path.')
    if len(preview.data)!=preview.report['output_bytes'] or len(preview.data)>preview.report['target_bytes']:raise BudgetError('Preview size does not match verified report.')
    identity=None
    try:
        with dest.open('xb') as f:
            attrs=os.fstat(f.fileno());identity=(attrs.st_dev,attrs.st_ino)
            f.write(preview.data);f.flush();os.fsync(f.fileno())
    except OSError:
        if identity:
            try:
                attrs=dest.lstat()
                if attrs.st_ino and (attrs.st_dev,attrs.st_ino)==identity:dest.unlink()
            except OSError:pass
        raise


def main(argv=None):
    argv=list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0]=='--_worker':
        try:
            if len(argv)!=2:raise BudgetError('Invalid worker request.')
            cfg=json.loads(argv[1]);result=make_preview(Path(cfg['input']),Options(**cfg['options']))
            with Path(cfg['output']).open('xb') as f:f.write(result.data)
            print(json.dumps(result.report,ensure_ascii=True));return 0
        except (BudgetError,OSError,ValueError,TypeError,KeyError) as exc:print(json.dumps({'error':str(exc)},ensure_ascii=True));return 2
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(errors='replace')
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--version',action='version',version=VERSION);sub=p.add_subparsers(dest='operation',required=True)
    def common(parser):
        parser.add_argument('--input',required=True,type=Path);parser.add_argument('--format',choices=['jpeg','png'],default='jpeg');budget=parser.add_mutually_exclusive_group(required=True);budget.add_argument('--target-kib',type=float);budget.add_argument('--target-bytes',type=int)
        parser.add_argument('--max-width',type=int,default=8192);parser.add_argument('--max-height',type=int,default=8192);parser.add_argument('--quality-min',type=int,default=35);parser.add_argument('--quality-max',type=int,default=95);parser.add_argument('--matte',help='Explicit #RRGGBB background for transparent JPEG');parser.add_argument('--keep-dimensions',action='store_true');parser.add_argument('--keep-metadata',action='store_true',help='Explicitly preserve supported metadata, may contain GPS/personal details')
    a=sub.add_parser('preview');common(a);b=sub.add_parser('convert');common(b);b.add_argument('--output',type=Path,required=True)
    args=p.parse_args(argv)
    try:
        target=args.target_bytes if args.target_bytes is not None else int(args.target_kib*1024)
        options=Options(args.format,target,args.max_width,args.max_height,args.quality_min,args.quality_max,args.matte,args.keep_dimensions,args.keep_metadata)
        if options.keep_metadata:print('Warning: supported source metadata may contain GPS or personal information.',file=sys.stderr)
        preview=run_worker(args.input,options)
        if args.operation=='convert':save_new(args.input,args.output,preview)
        print(json.dumps(preview.report,ensure_ascii=True,indent=2));return 0
    except (BudgetError,OSError,ValueError,OverflowError) as exc:print('ImageBudget: '+str(exc),file=sys.stderr);return 2
    except KeyboardInterrupt:return 130

if __name__=='__main__':raise SystemExit(main())
