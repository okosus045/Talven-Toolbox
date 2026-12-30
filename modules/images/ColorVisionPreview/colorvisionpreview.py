#!/usr/bin/env python3
"""ColorVisionPreview: local approximate color-vision simulation for design review."""
from __future__ import annotations

import argparse
import io
import sys
import warnings
from functools import lru_cache
from pathlib import Path

from PIL import Image,ImageOps

VERSION='0.1.0'
MAX_PIXELS=24_000_000
MAX_SIDE=12_000
MAX_BYTES=400*1024*1024
# Published endpoint transformation coefficients (Machado, Oliveira & Fernandes,
# 2009, DOI 10.1109/TVCG.2009.113; endpoint values cross-checked against the
# documented colorspace package table). These are factual
# 3x3 matrix values, not copied implementation code. See README for sources.
# We interpolate linearly from identity to these endpoint matrices for a useful
# preview amount; this is deliberately not their complete severity model.
ENDPOINTS={
    'protan':((0.152286,1.052583,-0.204868),(0.114503,0.786281,0.099216),(-0.003882,-0.048116,1.051998)),
    'deutan':((0.367322,0.860646,-0.227968),(0.280085,0.672501,0.047413),(-0.011820,0.042940,0.968881)),
    'tritan':((1.255528,-0.076749,-0.178779),(-0.078411,0.930809,0.147602),(0.004733,0.691367,0.303900)),
}
LABELS={'protan':'Protan · L-cone approximation','deutan':'Deutan · M-cone approximation','tritan':'Tritan · S-cone approximation'}

class Cancelled(Exception):pass


def _cancel(check):
    if check is not None and check():raise Cancelled()


def _bounds(image):
    if image.width>MAX_SIDE or image.height>MAX_SIDE or image.width*image.height>MAX_PIXELS:
        raise ValueError('Image exceeds safety limit (24 megapixels / 12,000 pixels per side)')


def clean_rgb(source:Image.Image)->Image.Image:
    """New RGB pixels without source metadata; alpha flattened against white."""
    _bounds(source)
    rgb=Image.new('RGB',source.size,'white')
    if source.mode in ('RGBA','LA','PA') or 'transparency' in source.info:
        layer=source.convert('RGBA');rgb.paste(layer.convert('RGB'),mask=layer.getchannel('A'))
    else:rgb.paste(source.convert('RGB'))
    return rgb


def load_image(path:Path)->Image.Image:
    if path.stat().st_size>MAX_BYTES:raise ValueError('Image exceeds file safety limit (400 MiB)')
    with warnings.catch_warnings():
        warnings.simplefilter('error',Image.DecompressionBombWarning)
        with Image.open(path) as src:
            _bounds(src)
            if getattr(src,'n_frames',1)!=1:raise ValueError('Animated or multipage images are unsupported')
            return clean_rgb(ImageOps.exif_transpose(src))


def matrix(mode:str,amount:int):
    if mode not in ENDPOINTS:raise ValueError('Choose protan, deutan or tritan')
    if type(amount) is not int or not 0<=amount<=100:raise ValueError('Simulation amount must be an integer 0..100')
    a=amount/100; endpoint=ENDPOINTS[mode]
    return tuple(tuple((1-a)*(1 if i==j else 0)+a*endpoint[i][j] for j in range(3)) for i in range(3))


def srgb_decode(value):
    """Decode normalized gamma-encoded sRGB to linear-light RGB."""
    return value/12.92 if value<=0.04045 else ((value+0.055)/1.055)**2.4


def srgb_encode(value):
    """Clip to display gamut, encode linear-light RGB and round to 8 bits."""
    value=max(0.0,min(1.0,value))
    gamma=12.92*value if value<=0.0031308 else 1.055*value**(1/2.4)-0.055
    return max(0,min(255,int(gamma*255+0.5)))

LINEAR=tuple(srgb_decode(i/255) for i in range(256))


def transform_color(rgb,mode='deutan',amount=100):
    if len(rgb)!=3 or any(type(c) is not int or not 0<=c<=255 for c in rgb):raise ValueError('RGB channels must be integers 0..255')
    mat=matrix(mode,amount)
    if not amount:return tuple(rgb)
    r,g,b=(LINEAR[c] for c in rgb)
    return tuple(srgb_encode(row[0]*r+row[1]*g+row[2]*b) for row in mat)


def _scalar(rgb,mat,cancel,progress):
    # Cache identical colors (e.g. UI screenshots); cache is bounded per call.
    # Process strips to avoid constructing a giant Python list of pixels.
    a,b,c=mat[0];d,e,f=mat[1];g,h,i=mat[2]
    @lru_cache(maxsize=16384)
    def mapped(r,gr,bl):
        lr,lg,lb=LINEAR[r],LINEAR[gr],LINEAR[bl]
        return (srgb_encode(a*lr+b*lg+c*lb),srgb_encode(d*lr+e*lg+f*lb),srgb_encode(g*lr+h*lg+i*lb))
    result=Image.new('RGB',rgb.size)
    rows=max(1,min(128,160_000//rgb.width))
    for y in range(0,rgb.height,rows):
        _cancel(cancel)
        strip=rgb.crop((0,y,rgb.width,min(rgb.height,y+rows)))
        raw=strip.tobytes();out=bytearray(len(raw))
        for p in range(0,len(raw),3):
            if p%48000==0:_cancel(cancel)
            r,gr,bl=mapped(raw[p],raw[p+1],raw[p+2]);out[p]=r;out[p+1]=gr;out[p+2]=bl
        result.paste(Image.frombytes('RGB',strip.size,bytes(out)),(0,y))
        if progress:progress(min(rgb.height,y+rows),rgb.height)
    _cancel(cancel)
    return result


def _numpy(rgb,mat,np,cancel,progress):
    # Optional vectorized implementation; no BLAS matrix product/thread pool.
    # Work in small strips to bound memory and enable cooperative cancellation.
    lut=np.asarray(LINEAR,dtype=np.float64)
    result=Image.new('RGB',rgb.size)
    rows=max(1,min(128,180_000//rgb.width))
    for y in range(0,rgb.height,rows):
        _cancel(cancel)
        strip=rgb.crop((0,y,rgb.width,min(rgb.height,y+rows)))
        src=np.frombuffer(strip.tobytes(),dtype=np.uint8).reshape((-1,3));lin=lut[src]
        out=np.empty_like(lin)
        for channel,row in enumerate(mat):out[:,channel]=row[0]*lin[:,0]+row[1]*lin[:,1]+row[2]*lin[:,2]
        np.clip(out,0.0,1.0,out=out)
        encoded=np.where(out<=0.0031308,out*12.92,1.055*out**(1/2.4)-0.055)
        values=np.clip(np.floor(encoded*255+0.5),0,255).astype(np.uint8)
        result.paste(Image.frombytes('RGB',strip.size,values.tobytes()),(0,y))
        if progress:progress(min(rgb.height,y+rows),rgb.height)
    _cancel(cancel);return result


def simulate(source:Image.Image,mode='deutan',amount=100,backend='auto',cancel=None,progress=None):
    mat=matrix(mode,amount)
    if backend not in ('auto','scalar','numpy'):raise ValueError('Backend must be auto, scalar or numpy')
    _cancel(cancel);rgb=clean_rgb(source)
    if not amount:
        if progress:progress(rgb.height,rgb.height)
        _cancel(cancel);return rgb
    if backend!='scalar':
        try:import numpy as np
        except ImportError:
            if backend=='numpy':raise RuntimeError('Optional NumPy is not installed; use scalar backend') from None
        else:return _numpy(rgb,mat,np,cancel,progress)
    return _scalar(rgb,mat,cancel,progress)


def export_png(image:Image.Image,path:Path):
    if path.suffix.lower()!='.png':raise ValueError('Only new .png output is supported')
    buffer=io.BytesIO();clean_rgb(image).save(buffer,'PNG',pnginfo=None)
    with path.open('xb') as f:
        data=buffer.getbuffer()
        if f.write(data)!=len(data):raise OSError('Incomplete output; check disk space')


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('image',type=Path,nargs='?',help='explicit input image (read-only)')
    p.add_argument('--gui',action='store_true',help='native desktop side-by-side preview')
    p.add_argument('--mode',choices=ENDPOINTS,default='deutan')
    p.add_argument('--amount',type=int,default=100,help='approximate simulation amount, integer 0–100; not clinical severity')
    p.add_argument('--backend',choices=['auto','scalar','numpy'],default='auto',help='NumPy is optional')
    p.add_argument('--output',type=Path,help='new flattened RGB PNG; never overwrite')
    p.add_argument('--version',action='version',version=VERSION)
    args=p.parse_args(argv)
    try:matrix(args.mode,args.amount)
    except ValueError as err:p.error(str(err))
    if args.gui or args.image is None:
        try:
            from colorvisionpreview_gui import launch
            return launch(args.image,args.mode,args.amount)
        except (RuntimeError,ImportError) as err:p.error(f'GUI unavailable: {err}')
    if args.output is None:p.error('Specify --output for a new PNG or use --gui')
    try:
        image=simulate(load_image(args.image),args.mode,args.amount,args.backend)
        export_png(image,args.output)
    except (OSError,ValueError,RuntimeError,Image.DecompressionBombError,Image.DecompressionBombWarning) as err:p.error(str(err))
    print(f'Created approximate {args.mode} preview at amount {args.amount}% ({image.width}×{image.height}). Original unchanged.')
    print('Design visualization only; not a medical test or an exact individual view.')
    return 0

if __name__=='__main__':sys.exit(main())
