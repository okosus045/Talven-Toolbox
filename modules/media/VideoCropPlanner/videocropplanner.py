"""Plan still-image reframing locally; no video/audio processing."""
from __future__ import annotations
import argparse, json, math, sys
from dataclasses import dataclass,asdict
from pathlib import Path
from PIL import Image,ImageOps

MAX_DIM=16384
MAX_PIXELS=24_000_000
MAX_BYTES=32*1024*1024
PRESETS={"Landscape 16:9":(1920,1080),"Portrait 9:16":(1080,1920),"Square 1:1":(1080,1080),"Classic 4:3":(1440,1080)}

def size(w,h):
    if any(type(x) is not int or not 1<=x<=MAX_DIM for x in (w,h)) or w*h>MAX_PIXELS:raise ValueError("Dimensions must be positive integers, <= 16384 each, <= 24 megapixels.")
    return w,h

def round_div(n,d):return (2*n+d)//(2*d)

def bounded_fit(w,h,rw,rh):
    """Maximum area fit, rounding unconstrained dimension to nearest pixel."""
    if w*rh>h*rw:return max(1,min(w,round_div(h*rw,rh))),h
    return w,max(1,min(h,round_div(w*rh,rw)))

@dataclass(frozen=True)
class Plan:
    mode:str
    source:tuple[int,int]
    output:tuple[int,int]
    crop:tuple[int,int,int,int] # left, top, right, bottom, exclusive
    placement:tuple[int,int,int,int]
    scale_x:float
    scale_y:float
    exact_aspect:bool

def plan(w,h,ow,oh,mode="crop",fx=.5,fy=.5):
    size(w,h);size(ow,oh)
    if not all(math.isfinite(v) and 0<=v<=1 for v in (fx,fy)):raise ValueError("Focal position must be within 0..1.")
    if mode=="crop":
        cw,ch=bounded_fit(w,h,ow,oh)
        x=max(0,min(w-cw,math.floor(fx*w-cw/2+.5)))
        y=max(0,min(h-ch,math.floor(fy*h-ch/2+.5)))
        return Plan(mode,(w,h),(ow,oh),(x,y,x+cw,y+ch),(0,0,ow,oh),ow/cw,oh/ch,cw*oh==ch*ow)
    if mode=="letterbox":
        pw,ph=bounded_fit(ow,oh,w,h)
        x=(ow-pw)//2;y=(oh-ph)//2
        return Plan(mode,(w,h),(ow,oh),(0,0,w,h),(x,y,x+pw,y+ph),pw/w,ph/h,pw*h==ph*w)
    raise ValueError("Mode must be crop or letterbox.")

def read_still(path):
    p=Path(path)
    if not p.is_file() or p.stat().st_size>MAX_BYTES:raise ValueError("Select a still image no larger than 32 MiB.")
    with Image.open(p) as im:
        if im.format not in {"PNG","JPEG","WEBP","BMP","TIFF"} or getattr(im,"n_frames",1)!=1:raise ValueError("Only single-frame PNG/JPEG/WebP/BMP/TIFF images are supported.")
        size(*im.size);fixed=ImageOps.exif_transpose(im).convert("RGBA")
        rgb=Image.new("RGB",fixed.size,(0,0,0));rgb.paste(fixed,mask=fixed.getchannel("A"))
        return rgb

def render(image,p):
    if image.size!=p.source:raise ValueError("Source dimensions changed.")
    size(*p.output)
    x,y,r,b=p.placement
    result=Image.new("RGB",p.output,(0,0,0))
    content=image.crop(p.crop).convert("RGB").resize((r-x,b-y),Image.Resampling.LANCZOS)
    result.paste(content,(x,y));return result

def preview_export(image,p,path):
    out=Path(path)
    if out.suffix.lower()!=".png":raise ValueError("Choose a new PNG file.")
    result=render(image,p)
    with out.open("xb") as f:result.save(f,format="PNG")

def main(argv=None):
    a=argparse.ArgumentParser(description=__doc__)
    sub=a.add_subparsers(dest="cmd")
    p=sub.add_parser("plan");src=p.add_mutually_exclusive_group(required=True)
    src.add_argument("--size",type=int,nargs=2,metavar=("WIDTH","HEIGHT"));src.add_argument("--image")
    p.add_argument("--output",type=int,nargs=2,required=True,metavar=("WIDTH","HEIGHT"))
    p.add_argument("--mode",choices=("crop","letterbox"),default="crop")
    p.add_argument("--focal",type=float,nargs=2,default=(.5,.5),metavar=("X","Y"))
    p.add_argument("--preview",help="New PNG file, only for --image.")
    sub.add_parser("gui")
    v=a.parse_args(argv)
    try:
        if v.cmd=="plan":
            image=read_still(v.image) if v.image else None
            if v.preview and image is None:raise ValueError("Preview export requires a local still image.")
            result=plan(*(image.size if image else v.size),*v.output,v.mode,*v.focal)
            if v.preview:preview_export(image,result,v.preview)
            print(json.dumps(asdict(result),indent=2))
        else:
            from videocropplanner_gui import main as gui;gui()
        return 0
    except (ValueError,OSError) as exc:print(str(exc),file=sys.stderr);return 1
if __name__=="__main__":raise SystemExit(main())
