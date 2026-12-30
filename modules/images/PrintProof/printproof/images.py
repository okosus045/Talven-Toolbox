"""Optional Pillow image intake and bounded PNG preview export."""
from __future__ import annotations
import io
import math
import warnings
from pathlib import Path
from .core import Layout,MM_PER_INCH
MAX_PIXELS=60_000_000
MAX_SIDE=30_000
MAX_INPUT=256*1024*1024
MAX_PREVIEW=10_000_000
def pillow():
    try:
        from PIL import Image,ImageOps,ImageDraw
    except ImportError as exc:
        raise RuntimeError("Image preview requires Pillow; install the optional image dependency.") from exc
    return Image,ImageOps,ImageDraw
def open_image(path:Path):
    Image,ImageOps,_=pillow()
    if path.stat().st_size>MAX_INPUT:raise ValueError("Image file exceeds the 256 MiB local preview limit")
    with warnings.catch_warnings():
        warnings.simplefilter("error",Image.DecompressionBombWarning)
        try:
            with Image.open(path) as original:
                w,h=original.size
                if w*h>MAX_PIXELS or max(w,h)>MAX_SIDE:
                    raise ValueError("Image dimensions exceed the safe preview limit")
                if getattr(original,"n_frames",1)>1:
                    raise ValueError("Multi-frame images are not supported; choose a single image")
                oriented=ImageOps.exif_transpose(original)
                # Own the decoded pixels; do not retain EXIF or other metadata.
                image=oriented.convert("RGBA")
                image.load()
                image.info.clear()
                return image
        except (Image.DecompressionBombWarning,Image.DecompressionBombError) as exc:
            raise ValueError("Image exceeds decompression safety limit") from exc
def render_page(image,layout:Layout,dpi:int=96,overlay:bool=True):
    Image,_,ImageDraw=pillow()
    if not isinstance(dpi,int) or not 36<=dpi<=144:raise ValueError("Preview raster DPI must be an integer from 36 to 144")
    if image.size!=layout.pixels:raise ValueError("Image dimensions do not match layout")
    factor=dpi/MM_PER_INCH
    pw,ph=max(1,round(layout.paper.w*factor)),max(1,round(layout.paper.h*factor))
    if pw*ph>MAX_PREVIEW:raise ValueError("Rendered preview exceeds safe pixel limit")
    page=Image.new("RGB",(pw,ph),"white")
    v=layout.visible
    x0=max(0,round(v.x*factor));y0=max(0,round(v.y*factor))
    x1=min(pw,round((v.x+v.w)*factor));y1=min(ph,round((v.y+v.h)*factor))
    if x1>x0 and y1>y0:
        # Resample only the visible source crop. Never allocate a giant off-paper image.
        left,top,right,bottom=layout.source_box
        tile=image.resize((x1-x0,y1-y0),Image.Resampling.LANCZOS,box=(left,top,right,bottom))
        page.paste(tile,(x0,y0),tile.getchannel("A"))
    if overlay:
        draw=ImageDraw.Draw(page)
        r=layout.printable
        bx0=max(0,min(pw-1,round(r.x*factor)));by0=max(0,min(ph-1,round(r.y*factor)))
        bx1=max(0,min(pw-1,round((r.x+r.w)*factor)-1));by1=max(0,min(ph-1,round((r.y+r.h)*factor)-1))
        color="#d04a42" if layout.retained_percent<99.999 else "#6487a7"
        step=9
        for x in range(bx0,bx1+1,step):
            draw.line((x,by0,min(x+4,bx1),by0),fill=color,width=1)
            draw.line((x,by1,min(x+4,bx1),by1),fill=color,width=1)
        for y in range(by0,by1+1,step):
            draw.line((bx0,y,bx0,min(y+4,by1)),fill=color,width=1)
            draw.line((bx1,y,bx1,min(y+4,by1)),fill=color,width=1)
    return page
def export_png(image,layout:Layout,path:Path,dpi:int=96,overlay:bool=True):
    page=render_page(image,layout,dpi,overlay)
    # Encode fully before exclusive creation. On a write/close failure, leave
    # the partial new file rather than unlinking a path that may now belong to
    # another process. The user can inspect/remove any partial file manually.
    buffer=io.BytesIO()
    page.save(buffer,format="PNG",dpi=(dpi,dpi))
    with path.open("xb") as file:
        data=buffer.getbuffer()
        if file.write(data)!=len(data):
            raise OSError("Incomplete PNG export; a new partial file may remain.")
