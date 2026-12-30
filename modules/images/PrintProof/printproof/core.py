"""Exact physical page layout, independent from GUI/image rendering."""
from __future__ import annotations
from dataclasses import dataclass,asdict
import math
PAPERS={"A3":(297.0,420.0),"A4":(210.0,297.0),"A5":(148.0,210.0),
        "Letter":(215.9,279.4),"Legal":(215.9,355.6),"4x6":(101.6,152.4),"5x7":(127.0,177.8)}
MODES=("fit","fill","actual")
MM_PER_INCH=25.4
@dataclass(frozen=True)
class Rect:
    x:float;y:float;w:float;h:float
    def intersect(self,other:"Rect")->"Rect":
        left=max(self.x,other.x);top=max(self.y,other.y)
        right=min(self.x+self.w,other.x+other.w);bottom=min(self.y+self.h,other.y+other.h)
        return Rect(left,top,max(0.0,right-left),max(0.0,bottom-top))
@dataclass(frozen=True)
class Layout:
    pixels:tuple[int,int]
    size:str
    orientation:str
    mode:str
    paper:Rect
    printable:Rect
    image:Rect
    visible:Rect
    margins:tuple[float,float,float,float]
    effective_dpi:float
    source_dpi:float
    scale_percent:float
    retained_percent:float
    source_box:tuple[float,float,float,float]
    warnings:tuple[str,...]
    def obj(self):return asdict(self)
def compute(width:int,height:int,paper:str="A4",orientation:str="portrait",mode:str="fit",
            margins=(5.0,5.0,5.0,5.0),source_dpi:float=300.0)->Layout:
    if type(width) is not int or type(height) is not int or not 1<=width<=1_000_000 or not 1<=height<=1_000_000:
        raise ValueError("Pixel dimensions must be positive integers, maximum 1,000,000 each.")
    if paper not in PAPERS or orientation not in ("portrait","landscape") or mode not in MODES:
        raise ValueError("Unknown paper size, orientation or mode")
    if len(margins)!=4 or any(not math.isfinite(float(x)) or float(x)<0 for x in margins):
        raise ValueError("Margins must be four finite nonnegative millimeter values")
    top,right,bottom,left=map(float,margins)
    if not math.isfinite(source_dpi) or not 1<=source_dpi<=10_000:raise ValueError("Source DPI must be between 1 and 10000")
    pw,ph=PAPERS[paper]
    if orientation=="landscape":pw,ph=ph,pw
    inner=Rect(left,top,pw-left-right,ph-top-bottom)
    if inner.w<=0 or inner.h<=0:raise ValueError("Margins leave no printable area")
    if mode=="fit":mm_px=min(inner.w/width,inner.h/height)
    elif mode=="fill":mm_px=max(inner.w/width,inner.h/height)
    else:mm_px=MM_PER_INCH/source_dpi
    iw,ih=width*mm_px,height*mm_px
    image=Rect(inner.x+(inner.w-iw)/2,inner.y+(inner.h-ih)/2,iw,ih)
    visible=image.intersect(inner)
    box=(max(0,(visible.x-image.x)/mm_px),max(0,(visible.y-image.y)/mm_px),
         min(width,(visible.x+visible.w-image.x)/mm_px),min(height,(visible.y+visible.h-image.y)/mm_px))
    retained=max(0.0,min(100.0,visible.w*visible.h/(iw*ih)*100))
    dpi=MM_PER_INCH/mm_px;scale=source_dpi/dpi*100
    warnings=[]
    if retained<99.999:warnings.append("Image is cropped by the chosen printable area.")
    if dpi<150:warnings.append("Effective resolution is below 150 DPI; printed detail may appear soft.")
    elif dpi<300:warnings.append("Effective resolution is below 300 DPI.")
    if scale>100.01:warnings.append("Image is physically enlarged relative to the selected source DPI.")
    if any(x==0 for x in (top,right,bottom,left)):warnings.append("Zero margin assumes borderless printing support; this is not calibrated to a real printer.")
    return Layout((width,height),paper,orientation,mode,Rect(0,0,pw,ph),inner,image,visible,(top,right,bottom,left),dpi,source_dpi,scale,retained,box,tuple(warnings))
def describe(layout:Layout)->str:
    l=layout
    lines=[f"{l.size} / {l.orientation} / {l.mode}",f"Paper: {l.paper.w:.2f} × {l.paper.h:.2f} mm",
           f"Printable: {l.printable.w:.2f} × {l.printable.h:.2f} mm",
           f"Image scale: {l.image.w:.2f} × {l.image.h:.2f} mm ({l.scale_percent:.1f}%)",
           f"Visible: {l.visible.w:.2f} × {l.visible.h:.2f} mm ({l.retained_percent:.2f}% image area)",
           f"Effective DPI: {l.effective_dpi:.1f} (source assumption: {l.source_dpi:.1f})"]
    lines.extend("! "+warning for warning in l.warnings)
    lines.append("Computed plan only. Printer margins, drivers, color and physical scaling are not calibrated.")
    return "\n".join(lines)+"\n"
