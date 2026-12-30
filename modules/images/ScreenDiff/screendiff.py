#!/usr/bin/env python3
"""ScreenDiff: local visual comparison of two screenshots, not semantic analysis."""
from __future__ import annotations

import argparse
import io
import json
import sys
import warnings
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageChops, ImageOps

VERSION='0.1.0'
MAX_PIXELS=24_000_000
MAX_FILE_BYTES=400*1024*1024
RESAMPLE=Image.Resampling.LANCZOS

class Cancelled(Exception):
    pass

def _cancel(check):
    if check is not None and check():
        raise Cancelled()


def rgb_copy(source: Image.Image) -> Image.Image:
    if source.width * source.height > MAX_PIXELS:
        raise ValueError('Image exceeds safety limit (24 megapixels)')
    target=Image.new('RGB',source.size,'white')
    if source.mode in ('RGBA','LA','PA') or 'transparency' in source.info:
        layer=source.convert('RGBA')
        target.paste(layer.convert('RGB'),mask=layer.getchannel('A'))
    else:
        target.paste(source.convert('RGB'))
    return target


def load_image(path:Path)->Image.Image:
    if path.stat().st_size>MAX_FILE_BYTES:
        raise ValueError('Image exceeds 400 MiB safety limit')
    with warnings.catch_warnings():
        warnings.simplefilter('error',Image.DecompressionBombWarning)
        with Image.open(path) as src:
            if src.width*src.height>MAX_PIXELS:
                raise ValueError('Image exceeds safety limit (24 megapixels)')
            if getattr(src,'n_frames',1)!=1:
                raise ValueError('Animated/multipage images unsupported')
            return rgb_copy(ImageOps.exif_transpose(src))


@dataclass(frozen=True)
class Region:
    bounds:tuple[int,int,int,int]
    pixels:int
    tiles:int
    def to_dict(self):
        return {'bounds':list(self.bounds),'changed_pixels':self.pixels,'occupied_tiles':self.tiles}


def grouped_regions(mask:Image.Image,tile:int=32,cancel=None)->list[Region]:
    """Group occupied adjacent tiles (8-connected). Bounds/pixel count exact
    for each set, while grouping is intentionally coarse, not object detection."""
    if not 8<=tile<=128:raise ValueError('Tile size must be 8..128')
    box=mask.getbbox()
    if box is None:return []
    left,top,right,bottom=box
    active={}
    for y in range((top//tile)*tile,bottom,tile):
        _cancel(cancel)
        for x in range((left//tile)*tile,right,tile):
            patch=mask.crop((x,y,min(mask.width,x+tile),min(mask.height,y+tile)))
            local=patch.getbbox()
            if local:
                active[(x//tile,y//tile)]=((x+local[0],y+local[1],x+local[2],y+local[3]),patch.histogram()[255])
    regions=[]
    while active:
        _cancel(cancel)
        seed=next(iter(active))
        pending=[seed]
        (a,b,c,d),count=active.pop(seed)
        n=1
        while pending:
            if n%128==0:_cancel(cancel)
            x,y=pending.pop()
            for dx in (-1,0,1):
                for dy in (-1,0,1):
                    if dx==dy==0:continue
                    k=(x+dx,y+dy)
                    boxcount=active.pop(k,None)
                    if boxcount is None:continue
                    pending.append(k)
                    (l,t,r,bo),pixels=boxcount
                    a,b,c,d=min(a,l),min(b,t),max(c,r),max(d,bo)
                    count+=pixels;n+=1
        regions.append(Region((a,b,c,d),count,n))
    return sorted(regions,key=lambda r:(-r.pixels,r.bounds))


@dataclass
class Result:
    first:Image.Image
    second:Image.Image   # aligned display, possibly explicitly resized
    heatmap:Image.Image
    mask:Image.Image
    original_second_size:tuple[int,int]
    alignment:str
    threshold:int
    tile_size:int
    changed:int
    mean_delta:float
    max_delta:int
    regions:list[Region]

    def report(self):
        total=self.first.width*self.first.height
        return {'version':VERSION,'first_size':list(self.first.size),'original_second_size':list(self.original_second_size),
                'comparison_size':list(self.second.size),'alignment':self.alignment,
                'approximate':self.alignment=='resize-second','threshold':self.threshold,'tile_size':self.tile_size,
                'total_pixels':total,'changed_pixels':self.changed,'changed_percent':round(100*self.changed/total,6),
                'mean_max_channel_delta':round(self.mean_delta,6),'max_channel_delta':self.max_delta,
                'region_count':len(self.regions),'regions':[r.to_dict() for r in self.regions],
                'note':'Visual pixel differences only. Regions group adjacent occupied tiles; no semantic/legal interpretation.'}


def compare(first:Image.Image,second:Image.Image,threshold=0,alignment='strict',tile=32,cancel=None)->Result:
    if type(threshold) is not int or not 0<=threshold<=255:
        raise ValueError('Threshold must be an integer 0..255')
    if alignment not in ('strict','resize-second'):
        raise ValueError('Alignment must be strict or resize-second')
    if not 8<=tile<=128:raise ValueError('Tile size must be 8..128')
    _cancel(cancel)
    a=rgb_copy(first);original_size=second.size
    b=rgb_copy(second)
    if a.size!=b.size:
        if alignment=='strict':
            raise ValueError(f'Image sizes differ: {a.width}×{a.height} vs {b.width}×{b.height}. Enable explicit approximate resize alignment to compare.')
        b=b.resize(a.size,RESAMPLE)
    used_alignment='resize-second' if alignment=='resize-second' and a.size!=original_size else 'strict'
    _cancel(cancel)
    delta=ImageChops.difference(a,b)
    red,green,blue=delta.split()
    maximum=ImageChops.lighter(ImageChops.lighter(red,green),blue)
    del delta,red,green,blue
    hist=maximum.histogram()
    changed=sum(hist[threshold+1:]);total=a.width*a.height
    magnitude=sum(i*n for i,n in enumerate(hist))/total
    most=max(i for i,n in enumerate(hist) if n)
    mask=maximum.point([0 if i<=threshold else 255 for i in range(256)])
    _cancel(cancel)
    regions=grouped_regions(mask,tile,cancel)
    _cancel(cancel)
    # Dim grayscale reference and highlight changed pixels only. Colors encode
    # magnitude, not direction or meaning. New RGB image has no source metadata.
    background=ImageOps.grayscale(a).point([round(i*0.42) for i in range(256)])
    heat=Image.merge('RGB',(background,background,background))
    tint=ImageOps.colorize(maximum,'#ea5c42','#ffd17a')
    heat.paste(tint,mask=mask)
    return Result(a,b,heat,mask,original_size,used_alignment,threshold,tile,changed,magnitude,most,regions)


def export_report(result:Result,path:Path):
    if path.suffix.lower()!='.json':raise ValueError('Report filename must end in .json')
    data=json.dumps(result.report(),ensure_ascii=False,indent=2)+'\n'
    with path.open('x',encoding='utf-8') as f:f.write(data)


def export_heatmap(result:Result,path:Path):
    if path.suffix.lower()!='.png':raise ValueError('Heatmap filename must end in .png')
    buffer=io.BytesIO();rgb_copy(result.heatmap).save(buffer,'PNG',pnginfo=None)
    with path.open('xb') as f:
        data=buffer.getbuffer()
        if f.write(data)!=len(data):raise OSError('Incomplete output; check available disk space')


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('first',type=Path,nargs='?',help='first image (reference)')
    p.add_argument('second',type=Path,nargs='?',help='second image')
    p.add_argument('--gui',action='store_true',help='native visual comparison desktop')
    p.add_argument('--threshold',type=int,default=0,help='max absolute RGB channel delta above which a pixel counts; 0..255')
    p.add_argument('--align',choices=['strict','resize-second'],default='strict',help='explicit approximate resize of second to first dimensions')
    p.add_argument('--tile',type=int,default=32,help='coarse region adjacency tile size, 8..128')
    p.add_argument('--report',type=Path,help='new .json report; never overwrite')
    p.add_argument('--heatmap',type=Path,help='new .png heatmap; never overwrite')
    p.add_argument('--version',action='version',version=VERSION)
    args=p.parse_args(argv)
    if args.gui or (args.first is None and args.second is None):
        try:
            from screendiff_gui import launch
            return launch(args.first,args.second)
        except (RuntimeError,ImportError) as err:p.error(f'GUI unavailable: {err}')
    if args.first is None or args.second is None:p.error('Select two images')
    try:
        result=compare(load_image(args.first),load_image(args.second),args.threshold,args.align,args.tile)
        if args.report:export_report(result,args.report)
        if args.heatmap:export_heatmap(result,args.heatmap)
    except (OSError,ValueError,Image.DecompressionBombError,Image.DecompressionBombWarning) as err:p.error(str(err))
    metrics=result.report()
    print(f"Changed: {metrics['changed_pixels']:,}/{metrics['total_pixels']:,} pixels ({metrics['changed_percent']:.4f}%)")
    print(f"Regions: {metrics['region_count']}; threshold: {result.threshold}; max delta: {result.max_delta}")
    print('Alignment: approximate second-image resize' if metrics['approximate'] else 'Alignment: strict same-size reference pixels')
    for number,region in enumerate(result.regions[:20],1):print(f'{number}. bounds={region.bounds} changed={region.pixels:,}')
    if len(result.regions)>20:print('More regions available in JSON report.')
    print('Pixel differences only: no conclusion about document meaning or authenticity.')
    return 0

if __name__=='__main__':sys.exit(main())
