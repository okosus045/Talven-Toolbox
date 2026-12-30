#!/usr/bin/env python3
"""PhotoContactSheet — local printable image sheets, no source modification."""
from __future__ import annotations

import argparse
import io
import math
import os
import stat
import sys
import unicodedata
import warnings
from dataclasses import dataclass
from pathlib import Path

from PIL import Image,ImageOps,ImageDraw,ImageFont

VERSION='0.1.0'
MAX_FILES=200
MAX_ENTRIES=10_000
MAX_IMAGE_PIXELS=24_000_000
MAX_PAGE_PIXELS=24_000_000
MAX_SIDE=12_000
MAX_FILE_BYTES=128*1024*1024
EXT={'.png','.jpg','.jpeg','.webp','.bmp','.gif','.tif','.tiff','.avif'}
# Approximate 300 pixels per inch dimensions; output intentionally has no DPI
# metadata, so select actual paper size and print scaling in the print dialog.
PRESETS={'A4 portrait':(2480,3508),'A4 landscape':(3508,2480),'Letter portrait':(2550,3300),'Letter landscape':(3300,2550)}
MODES=('fit','cover')

class Cancelled(Exception):pass


def _cancel(check):
    if check is not None and check():raise Cancelled()


def _link(st):return stat.S_ISLNK(st.st_mode) or bool(getattr(st,'st_file_attributes',0)&0x400)


def safe_basename(path):
    name=Path(path).name
    return ''.join('?' if unicodedata.category(c) in ('Cc','Cf','Cs') else c for c in name)[:240]


def collect_folder(folder:Path,recursive=False):
    """Explicit, bounded folder enumeration; sorted relative paths; no image reads."""
    root=folder.expanduser().absolute();st=root.lstat()
    if _link(st) or not stat.S_ISDIR(st.st_mode):raise ValueError('Choose a real directory, not a symlink/junction')
    root=root.resolve(strict=True);stack=[(root,0)];found=[];seen=0;limited=False
    while stack and len(found)<MAX_FILES and seen<MAX_ENTRIES:
        directory,depth=stack.pop()
        try:
            info=directory.lstat()
            if _link(info) or not stat.S_ISDIR(info.st_mode) or not directory.resolve(strict=True).is_relative_to(root):continue
            with os.scandir(directory) as scan:
                entries=[]
                for item in scan:
                    if seen>=MAX_ENTRIES:limited=True;break
                    seen+=1;entries.append(item)
            folders=[]
            for item in sorted(entries,key=lambda e:(e.name.casefold(),e.name)):
                if len(found)>=MAX_FILES:limited=True;break
                try:
                    path=Path(item.path);s=item.stat(follow_symlinks=False)
                    if _link(s):continue
                    if stat.S_ISDIR(s.st_mode):
                        if recursive and depth<16:folders.append((path,depth+1))
                        elif recursive:limited=True
                    elif stat.S_ISREG(s.st_mode) and path.suffix.casefold() in EXT:found.append(path)
                except OSError:continue
            stack.extend(reversed(folders))
        except OSError:continue
    if stack or seen>=MAX_ENTRIES or len(found)>=MAX_FILES:limited=True
    return sorted(found,key=lambda p:(str(p.relative_to(root)).casefold(),str(p.relative_to(root)))),limited


def ordered_unique(paths):
    result=[];keys=set()
    for input_ in paths:
        path=Path(input_).expanduser().absolute()
        # Do not dereference link targets merely to order selections. Windows
        # case-insensitive path duplicates are removed; other spelling aliases
        # may remain and are never silently rewritten.
        key=os.path.normcase(os.path.normpath(str(path)))
        if key in keys:continue
        keys.add(key);result.append(path)
        if len(result)>MAX_FILES:raise ValueError(f'Select at most {MAX_FILES} images')
    return result


def load_image(path:Path)->Image.Image:
    before=path.lstat()
    if _link(before) or not stat.S_ISREG(before.st_mode):raise ValueError('Not a regular image file')
    if before.st_size>MAX_FILE_BYTES:raise ValueError('File exceeds 128 MiB limit')
    flags=os.O_RDONLY|getattr(os,'O_BINARY',0)|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0)
    fd=os.open(path,flags)
    with os.fdopen(fd,'rb') as f:
        opened=os.fstat(f.fileno())
        def identity(st):return st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns
        if not stat.S_ISREG(opened.st_mode) or identity(opened)!=identity(before):raise ValueError('Image changed before reading')
        with warnings.catch_warnings():
            warnings.simplefilter('error',Image.DecompressionBombWarning)
            with Image.open(f) as src:
                if src.width*src.height>MAX_IMAGE_PIXELS or max(src.size)>MAX_SIDE:
                    raise ValueError('Image exceeds 24 MP / 12,000 px limit')
                if getattr(src,'n_frames',1)!=1:raise ValueError('Animated/multipage file')
                oriented=ImageOps.exif_transpose(src)
                rgb=Image.new('RGB',oriented.size,'white')
                if oriented.mode in ('RGBA','LA','PA') or 'transparency' in oriented.info:
                    layer=oriented.convert('RGBA');rgb.paste(layer.convert('RGB'),mask=layer.getchannel('A'))
                else:rgb.paste(oriented.convert('RGB'))
        actual=path.lstat()
        if _link(actual) or identity(opened)!=identity(os.fstat(f.fileno())) or identity(opened)!=identity(actual):raise ValueError('Image changed during reading')
    return rgb


@dataclass(frozen=True)
class Layout:
    width:int=2480
    height:int=3508
    rows:int=4
    cols:int=3
    margin:int=120
    gap:int=36
    mode:str='fit'
    labels:bool=False
    def validate(self):
        if any(type(x) is not int for x in (self.width,self.height,self.rows,self.cols,self.margin,self.gap)):
            raise ValueError('Layout dimensions must be integers')
        if not (64<=self.width<=MAX_SIDE and 64<=self.height<=MAX_SIDE) or self.width*self.height>MAX_PAGE_PIXELS:
            raise ValueError('Sheet must be 64–12,000 pixels per side and at most 24 megapixels')
        if not 1<=self.rows<=10 or not 1<=self.cols<=10:raise ValueError('Rows and columns must be 1–10')
        if not 0<=self.margin<=1000 or not 0<=self.gap<=500:raise ValueError('Margin must be 0–1000 px; gap 0–500 px')
        if self.mode not in MODES:raise ValueError('Choose fit or cover')
        w=self.width-2*self.margin-(self.cols-1)*self.gap
        h=self.height-2*self.margin-(self.rows-1)*self.gap
        if w//self.cols<32 or h//self.rows<32:raise ValueError('Cells too small; decrease rows, columns, margin or gap')
        return self
    @property
    def capacity(self):return self.rows*self.cols
    def pages(self,n):
        self.validate();return max(1,math.ceil(n/self.capacity))
    def boxes(self):
        self.validate();w=self.width-2*self.margin-(self.cols-1)*self.gap;h=self.height-2*self.margin-(self.rows-1)*self.gap
        return [(self.margin+c*self.gap+(c*w)//self.cols,self.margin+r*self.gap+(r*h)//self.rows,
                 self.margin+c*self.gap+((c+1)*w)//self.cols,self.margin+r*self.gap+((r+1)*h)//self.rows)
                for r in range(self.rows) for c in range(self.cols)]


@dataclass(frozen=True)
class Issue:
    slot:int
    basename:str
    reason:str

@dataclass
class Sheet:
    image:Image.Image
    page:int
    page_count:int
    count:int
    issues:list[Issue]


def _font(size):
    size=max(8,min(80,size))
    for name in ('DejaVuSans.ttf','arial.ttf','segoeui.ttf'):
        try:return ImageFont.truetype(name,size)
        except OSError:pass
    return ImageFont.load_default(size=size)


def _fit_text(draw,text,font,maxwidth):
    # Fit the safe basename in the label band; fall back gracefully if a font
    # doesn't represent a particular character. Labels are off by default.
    if maxwidth<=0:return ''
    try:
        if draw.textlength(text,font=font)<=maxwidth:return text
        for i in range(len(text)-1,-1,-1):
            shortened=text[:i]+'…'
            if draw.textlength(shortened,font=font)<=maxwidth:return shortened
    except (UnicodeError,ValueError):
        return _fit_text(draw,text.encode('ascii','replace').decode('ascii'),font,maxwidth) if any(ord(c)>127 for c in text) else ''
    return ''


def _text_center(draw,rect,text,color,size):
    l,t,r,b=rect
    if r-l<14 or b-t<9:return
    font=_font(size);value=_fit_text(draw,text,font,r-l-6)
    if not value:return
    try:
        box=draw.textbbox((0,0),value,font=font);width=box[2]-box[0];height=box[3]-box[1]
        if height>b-t:return
        draw.text((l+(r-l-width)//2-box[0],t+(b-t-height)//2-box[1]),value,font=font,fill=color)
    except (UnicodeError,ValueError):pass


def render_sheet(paths,layout:Layout,page=1,preview_max=None,cancel=None,progress=None)->Sheet:
    layout.validate();files=list(paths)
    if not files:raise ValueError('Choose at least one image')
    if len(files)>MAX_FILES:raise ValueError(f'Select at most {MAX_FILES} images')
    page_count=layout.pages(len(files))
    if type(page) is not int or not 1<=page<=page_count:raise ValueError(f'Page must be 1..{page_count}')
    _cancel(cancel)
    if preview_max is None:width,height=layout.width,layout.height
    else:
        if type(preview_max) is not int or not 200<=preview_max<=1600:raise ValueError('Preview limit must be 200–1600 px')
        ratio=min(1,preview_max/max(layout.width,layout.height));width=max(1,round(layout.width*ratio));height=max(1,round(layout.height*ratio))
    sx=width/layout.width;sy=height/layout.height
    out=Image.new('RGB',(width,height),'white');draw=ImageDraw.Draw(out);issues=[]
    start=(page-1)*layout.capacity;page_files=files[start:start+layout.capacity]
    for idx,(path,full_box) in enumerate(zip(page_files,layout.boxes())):
        _cancel(cancel)
        fl,ft,fr,fb=full_box;l,t,r,b=round(fl*sx),round(ft*sy),round(fr*sx),round(fb*sy)
        cw,ch=max(1,r-l),max(1,b-t)
        # Reserve a small bounded band for optional filename labels; never
        # shrink the photo to zero. Preview scales geometry from the full page.
        full_label=min(80,max(18,round((fb-ft)*0.10)),(fb-ft)//3) if layout.labels else 0
        label_h=min(ch-1,max(1,round(full_label*sy))) if full_label else 0
        photo_h=max(1,ch-label_h);photo_rect=(l,t,l+cw,t+photo_h)
        draw.rectangle((l,t,l+cw-1,t+photo_h-1),fill='#f2f4f5')
        try:
            image=load_image(Path(path))
            if layout.mode=='fit':
                rendered=ImageOps.contain(image,(cw,photo_h),Image.Resampling.LANCZOS)
                out.paste(rendered,(l+(cw-rendered.width)//2,t+(photo_h-rendered.height)//2))
            else:
                rendered=ImageOps.fit(image,(cw,photo_h),Image.Resampling.LANCZOS,centering=(.5,.5))
                out.paste(rendered,(l,t))
        except (OSError,ValueError,SyntaxError,Image.DecompressionBombError,Image.DecompressionBombWarning) as exc:
            code=str(exc) if isinstance(exc,ValueError) else 'Unreadable image'
            # Avoid leaking absolute paths/exception text into exported pixels.
            if code not in ('Not a regular image file','File exceeds 128 MiB limit','Image changed before reading','Image exceeds 24 MP / 12,000 px limit','Animated/multipage file','Image changed during reading'):code='Unreadable or unsupported image'
            issues.append(Issue(start+idx+1,safe_basename(path),code))
            draw.rectangle((l,t,l+cw-1,t+photo_h-1),fill='#fcecec',outline='#c04e4e')
            _text_center(draw,photo_rect,'Unavailable','#9a3030',max(9,min(24,photo_h//5)))
        if label_h:
            draw.rectangle((l,t+photo_h,l+cw-1,t+ch-1),fill='#ffffff')
            _text_center(draw,(l,t+photo_h,l+cw,t+ch),safe_basename(path),'#303840',max(8,int(label_h*.62)))
        if progress:progress(idx+1,len(page_files))
    _cancel(cancel)
    return Sheet(out,page,page_count,len(page_files),issues)


def export_png(sheet:Sheet,path:Path,*,allow_missing=False):
    if path.suffix.lower()!='.png':raise ValueError('Choose a new .png filename')
    if sheet.issues and not allow_missing:raise ValueError('Page has unavailable images; explicitly confirm placeholder export or fix selection')
    if sheet.image.width*sheet.image.height>MAX_PAGE_PIXELS or max(sheet.image.size)>MAX_SIDE:
        raise ValueError('Output dimensions exceed sheet limits')
    clean=Image.new('RGB',sheet.image.size,'white');clean.paste(sheet.image.convert('RGB'))
    buffer=io.BytesIO();clean.save(buffer,'PNG',pnginfo=None)
    with path.open('xb') as f:
        data=buffer.getbuffer()
        if f.write(data)!=len(data):raise OSError('Incomplete output; check disk space')


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('images',type=Path,nargs='*',help='ordered explicit image files')
    p.add_argument('--folder',type=Path,help='explicit photo folder; sorted by relative name')
    p.add_argument('--recursive',action='store_true',help='opt into subfolders of --folder')
    p.add_argument('--gui',action='store_true')
    p.add_argument('--preset',choices=tuple(PRESETS),default='A4 portrait')
    p.add_argument('--width',type=int);p.add_argument('--height',type=int)
    p.add_argument('--rows',type=int,default=4);p.add_argument('--cols',type=int,default=3)
    p.add_argument('--margin',type=int,default=120);p.add_argument('--gap',type=int,default=36)
    p.add_argument('--mode',choices=MODES,default='fit');p.add_argument('--labels',action='store_true',help='include basenames (off by default)')
    p.add_argument('--page',type=int,default=1);p.add_argument('--output',type=Path,help='new PNG for the selected page')
    p.add_argument('--allow-missing',action='store_true',help='explicitly export with unavailable-image placeholder cells')
    p.add_argument('--version',action='version',version=VERSION)
    args=p.parse_args(argv)
    try:
        paths=list(args.images)
        if args.folder:
            selected,limited=collect_folder(args.folder,args.recursive);paths+=selected
            if limited:print('Directory safety limit reached; folder selection may be incomplete.',file=sys.stderr)
        paths=ordered_unique(paths)
        width,height=PRESETS[args.preset]
        layout=Layout(args.width if args.width is not None else width,args.height if args.height is not None else height,args.rows,args.cols,args.margin,args.gap,args.mode,args.labels).validate()
        if args.gui or not paths:
            if args.output:p.error('Choose at least one image before exporting')
            from photocontactsheet_gui import launch
            return launch(paths,layout)
        if args.output is None:p.error('Specify --output for a new PNG or --gui to preview')
        sheet=render_sheet(paths,layout,args.page)
        if sheet.issues:
            for issue in sheet.issues:print(f'Image #{issue.slot}: {issue.reason}',file=sys.stderr)
        export_png(sheet,args.output,allow_missing=args.allow_missing)
    except (OSError,ValueError,RuntimeError,ImportError) as err:p.error(str(err))
    print(f'Created page {sheet.page}/{sheet.page_count}: {sheet.count} selected images, {len(sheet.issues)} placeholders, {sheet.image.width}×{sheet.image.height} px. Original files unchanged.')
    if sheet.page_count>1:print('Export another page explicitly with --page and a new filename.')
    return 0

if __name__=='__main__':sys.exit(main())
