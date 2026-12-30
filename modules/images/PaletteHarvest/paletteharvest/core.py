"""Bounded deterministic weighted median-cut palette and swatch exports."""
from __future__ import annotations

import json
import math
import os
import re
import struct
import warnings
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

MAX_PIXELS=60_000_000
MAX_SIDE=30_000
MAX_INPUT=256*1024*1024
MAX_SAMPLES=65_536
MAX_COLORS=24
HEX=re.compile(r"^#[0-9A-Fa-f]{6}$")
@dataclass(frozen=True)
class Color:
    hex:str
    weight:int
    percentage:float
    original_hex:str
    edited:bool=False
    def __post_init__(self):
        if not HEX.fullmatch(self.hex) or not HEX.fullmatch(self.original_hex):raise ValueError("Invalid color hex")
        if type(self.weight) is not int or self.weight<=0 or not math.isfinite(self.percentage) or not 0<=self.percentage<=100:raise ValueError("Invalid palette weight")
    def obj(self):return {"hex":self.hex,"weight":self.weight,"percentage":self.percentage,"original_hex":self.original_hex,"edited":self.edited}

@dataclass
class Palette:
    colors:list[Color]
    image_size:tuple[int,int]
    sample_size:tuple[int,int]
    included_samples:int
    excluded_samples:int
    alpha_min:int
    total_weight:int
    def edit(self,index:int,new_hex:str):
        if not HEX.fullmatch(new_hex):raise ValueError("Color must be #RRGGBB")
        old=self.colors[index]
        new=new_hex.upper()
        self.colors[index]=Color(new,old.weight,old.percentage,old.original_hex,new!=old.original_hex)
    def obj(self):
        return {"schema":1,"algorithm":"deterministic alpha-weighted RGB median cut","image_pixels":list(self.image_size),
                "sample_pixels":list(self.sample_size),"included_samples":self.included_samples,"excluded_samples":self.excluded_samples,
                "alpha_min":self.alpha_min,"total_alpha_weight":self.total_weight,"colors":[c.obj() for c in self.colors],
                "warning":"Approximate sampled cluster shares, weighted by alpha. Edited colors retain the original cluster share; not an exact post-edit pixel count."}

def pillow():
    try:from PIL import Image,ImageOps
    except ImportError as exc:raise RuntimeError("Image palette extraction requires optional Pillow.") from exc
    return Image,ImageOps

def open_image(path:Path):
    Image,ImageOps=pillow()
    if path.stat().st_size>MAX_INPUT:raise ValueError("Image exceeds 256 MiB local input limit")
    with warnings.catch_warnings():
        warnings.simplefilter("error",Image.DecompressionBombWarning)
        try:
            with Image.open(path) as raw:
                w,h=raw.size
                if w*h>MAX_PIXELS or max(w,h)>MAX_SIDE:raise ValueError("Image exceeds safe pixel dimensions")
                if getattr(raw,"n_frames",1)>1:raise ValueError("Choose a single-frame image, not animation/multi-page input")
                corrected=ImageOps.exif_transpose(raw)
                image=corrected.convert("RGBA");image.load();image.info.clear();return image
        except (Image.DecompressionBombWarning,Image.DecompressionBombError) as exc:raise ValueError("Image exceeds decompression safety limit") from exc

def sample_dimensions(w:int,h:int)->tuple[int,int]:
    if w<1 or h<1:raise ValueError("Image dimensions must be positive")
    if w*h<=MAX_SAMPLES:return w,h
    ratio=math.sqrt(MAX_SAMPLES/(w*h))
    sw=max(1,int(w*ratio));sh=max(1,int(h*ratio))
    # Extreme aspect ratio can round the shorter side up from <1.
    while sw*sh>MAX_SAMPLES:
        if sw>=sh:sw=max(1,MAX_SAMPLES//sh)
        else:sh=max(1,MAX_SAMPLES//sw)
    return sw,sh

def box_range(box):
    lows=[min(rgb[c] for rgb,_ in box) for c in range(3)]
    highs=[max(rgb[c] for rgb,_ in box) for c in range(3)]
    return [highs[c]-lows[c] for c in range(3)]
def split_box(box):
    ranges=box_range(box);axis=max(range(3),key=lambda c:(ranges[c],-c))
    ordered=sorted(box,key=lambda item:(item[0][axis],item[0]))
    total=sum(weight for _,weight in ordered);cumulative=0
    best=1;distance=math.inf
    for i,(_,weight) in enumerate(ordered[:-1],1):
        cumulative+=weight
        diff=abs(total-2*cumulative)
        if diff<distance:distance=diff;best=i
    return ordered[:best],ordered[best:]
def color_hex(rgb):return "#"+"".join(f"{v:02X}" for v in rgb)

def quantize(pixels:Iterable[tuple[int,int,int,int]],count:int=8,alpha_min:int=1,
             image_size:tuple[int,int]=(0,0),sample_size:tuple[int,int]=(0,0))->Palette:
    if type(count) is not int or not 1<=count<=MAX_COLORS:raise ValueError("Palette size must be 1–24")
    if type(alpha_min) is not int or not 1<=alpha_min<=255:raise ValueError("Minimum alpha must be 1–255")
    histogram=Counter();included=excluded=0
    for index,pixel in enumerate(pixels):
        if index>=MAX_SAMPLES:raise ValueError("Color sample exceeds bounded pixel count")
        if len(pixel)!=4 or any(type(v) is not int or not 0<=v<=255 for v in pixel):raise ValueError("Invalid RGBA sample")
        r,g,b,a=pixel
        if a<alpha_min:excluded+=1;continue
        included+=1;histogram[(r,g,b)]+=a
    total=sum(histogram.values())
    if not histogram:raise ValueError("No visible sampled pixels meet the alpha threshold")
    boxes=[sorted(histogram.items())]
    while len(boxes)<count:
        best=None;best_score=None
        for index,box in enumerate(boxes):
            if len(box)<2:continue
            spread=max(box_range(box));weight=sum(w for _,w in box)
            score=(spread*weight,spread,weight,-index)
            if best_score is None or score>best_score:best_score=score;best=index
        if best is None:break
        a,b=split_box(boxes[best]);boxes[best:best+1]=[a,b]
    merged=Counter()
    for box in boxes:
        weight=sum(w for _,w in box)
        rgb=tuple((sum(rgb[c]*w for rgb,w in box)+weight//2)//weight for c in range(3))
        merged[color_hex(rgb)]+=weight
    colors=[]
    for name,weight in sorted(merged.items(),key=lambda x:(-x[1],x[0])):
        colors.append(Color(name,weight,weight*100/total,name))
    return Palette(colors,image_size,sample_size,included,excluded,alpha_min,total)

def harvest(image,count=8,alpha_min=1)->Palette:
    Image,_=pillow();w,h=image.size
    sw,sh=sample_dimensions(w,h)
    # Nearest-neighbor deterministic grid: never introduce interpolated colors before quantization.
    sample=image if (sw,sh)==(w,h) else image.resize((sw,sh),Image.Resampling.NEAREST)
    if sample.mode!="RGBA":sample=sample.convert("RGBA")
    pixels=sample.get_flattened_data() if hasattr(sample,"get_flattened_data") else sample.getdata()
    return quantize(pixels,count,alpha_min,(w,h),(sw,sh))

def render(palette:Palette)->str:
    lines=[f"PaletteHarvest | {palette.image_size[0]} × {palette.image_size[1]} pixels",
           f"Samples: {palette.sample_size[0]} × {palette.sample_size[1]} | Included {palette.included_samples:,} | Excluded {palette.excluded_samples:,}"]
    for color in palette.colors:lines.append(f"{color.hex}  {color.percentage:7.3f}%"+(" (edited; original share)" if color.edited else ""))
    lines.append(palette.obj()["warning"])
    return "\n".join(lines)+"\n"

def svg(palette:Palette)->bytes:
    width=800;height=max(120,72*len(palette.colors)+32)
    rows=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
          '<rect width="100%" height="100%" fill="#ffffff"/>']
    for i,color in enumerate(palette.colors):
        y=16+i*72
        rows.append(f'<rect x="16" y="{y}" width="238" height="58" rx="4" fill="{color.hex}"/>')
        rows.append(f'<text x="275" y="{y+36}" font-family="sans-serif" font-size="21" fill="#222222">{color.hex} · {color.percentage:.2f}%</text>')
    rows.append("</svg>")
    return ("\n".join(rows)+"\n").encode("utf-8")
def ase(palette:Palette)->bytes:
    out=bytearray(struct.pack(">4sHHI",b"ASEF",1,0,len(palette.colors)))
    for color in palette.colors:
        name=(color.hex+"\0").encode("utf-16-be");rgb=tuple(int(color.hex[i:i+2],16)/255 for i in (1,3,5))
        body=struct.pack(">H",len(name)//2)+name+b"RGB "+struct.pack(">3fH",*rgb,2)
        out.extend(struct.pack(">HI",1,len(body)));out.extend(body)
    return bytes(out)
def save_new(palette:Palette,path:Path):
    ext=path.suffix.lower()
    if ext==".json":data=(json.dumps(palette.obj(),ensure_ascii=True,indent=2,allow_nan=False)+"\n").encode("utf-8")
    elif ext==".svg":data=svg(palette)
    elif ext==".ase":data=ase(palette)
    else:raise ValueError("Export extension must be .json, .svg or .ase")
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,"wb") as file:file.write(data)
    except BaseException:
        path.unlink(missing_ok=True);raise
