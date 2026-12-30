"""Generate local, new-only printable label sheets."""
from dataclasses import dataclass
from xml.sax.saxutils import escape
from pathlib import Path
import math
import os
import unicodedata
from io import BytesIO

PAPERS={"A4":(210.,297.),"Letter":(215.9,279.4)}
MAX_LABELS=300
MAX_CHARS=1000

@dataclass(frozen=True)
class Layout:
    paper: str="A4"
    rows: int=8
    columns: int=3
    margin_mm: float=10
    gap_mm: float=2
    padding_mm: float=2
    font_pt: float=12
    dpi: int=300

    def geometry(self):
        if self.paper not in PAPERS: raise ValueError("Choose A4 or Letter")
        if type(self.rows) is not int or type(self.columns) is not int or not (1<=self.rows<=100 and 1<=self.columns<=100 and self.rows*self.columns<=MAX_LABELS):
            raise ValueError("Rows/columns must be positive and total cells at most 300")
        if not all(math.isfinite(x) for x in (self.margin_mm,self.gap_mm,self.padding_mm,self.font_pt)):
            raise ValueError("Geometry must be finite")
        if min(self.margin_mm,self.gap_mm,self.padding_mm)<0 or not 4<=self.font_pt<=72:
            raise ValueError("Nonnegative margins/gaps/padding and 4–72 pt font required")
        if type(self.dpi) is not int or not 72<=self.dpi<=300: raise ValueError("DPI must be 72–300")
        w,h=PAPERS[self.paper]
        cw=(w-2*self.margin_mm-(self.columns-1)*self.gap_mm)/self.columns
        ch=(h-2*self.margin_mm-(self.rows-1)*self.gap_mm)/self.rows
        if cw-2*self.padding_mm<=0 or ch-2*self.padding_mm<=0: raise ValueError("Margins/gaps/padding leave no printable space")
        return w,h,cw,ch

    def cell(self,i):
        w,h,cw,ch=self.geometry()
        row,col=divmod(i,self.columns)
        return self.margin_mm+col*(cw+self.gap_mm),self.margin_mm+row*(ch+self.gap_mm),cw,ch

def validate_labels(labels):
    if len(labels)>MAX_LABELS: raise ValueError("At most 300 labels")
    for item in labels:
        if len(item)>MAX_CHARS: raise ValueError("At most 1000 characters per label")
        if any((ord(c)<32 and c not in "\t\n\r") or (0xD800<=ord(c)<=0xDFFF) or ord(c) in (0xFFFE,0xFFFF) for c in item):
            raise ValueError("Unsupported control or invalid XML character")
    # Keep one physical cell per entered line; no hidden multiline layout.
    return [s.replace("\t","    ").replace("\r"," ").replace("\n"," ") for s in labels]

def _font(layout):
    try:
        from PIL import ImageFont
    except ImportError: return None
    size=max(1,round(layout.font_pt*layout.dpi/72))
    windows=Path(os.environ.get("WINDIR","C:/Windows"))/"Fonts"
    for src in ("DejaVuSans.ttf",str(windows/"segoeui.ttf"),str(windows/"arial.ttf"),"/System/Library/Fonts/Supplemental/Arial.ttf"):
        try: return ImageFont.truetype(src,size)
        except OSError: pass
    return None

def assess(layout:Layout,labels):
    labels=validate_labels(labels)
    w,h,cw,ch=layout.geometry()
    font=_font(layout); overflow=[]
    px_per_mm=layout.dpi/25.4
    for i,label in enumerate(labels):
        if font is not None:
            bbox=font.getbbox(label)
            tw=(bbox[2]-bbox[0])/px_per_mm; th=(bbox[3]-bbox[1])/px_per_mm
        else:
            em=layout.font_pt*25.4/72
            tw=sum(0 if unicodedata.combining(c) else 1.15 if unicodedata.east_asian_width(c) in ("W","F") else 1.0 for c in label)*em
            th=em*1.3
        if tw>cw-2*layout.padding_mm or th>ch-2*layout.padding_mm: overflow.append(i+1)
    return {"paper":layout.paper,"width_mm":w,"height_mm":h,"cell_width_mm":cw,"cell_height_mm":ch,"capacity":layout.rows*layout.columns,
        "label_count":len(labels),"extra_labels":max(0,len(labels)-layout.rows*layout.columns),
        "overflow_labels":overflow,"measurement":"Pillow font metrics; actual SVG/Tk fonts may differ" if font else "Conservative width estimate; actual fonts may differ"}

def _validate_export(layout,labels,allow_overflow):
    labels=validate_labels(labels); report=assess(layout,labels)
    if report["extra_labels"]: raise ValueError("More labels than sheet cells; change geometry or reduce labels")
    if report["overflow_labels"] and not allow_overflow: raise ValueError("Some text may not fit. Adjust layout or explicitly allow clipping.")
    return labels

def svg(layout,labels,allow_overflow=False):
    labels=_validate_export(layout,labels,allow_overflow)
    w,h,cw,ch=layout.geometry(); font=_font(layout)
    # Font family is obtained from a local system font, not user text.
    family=escape(font.getname()[0] if font else "sans-serif", {'"':"&quot;"})
    fs=layout.font_pt*25.4/72
    a=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:g}mm" height="{h:g}mm" viewBox="0 0 {w:g} {h:g}">',
       '<title>Label sheet</title>',f'<rect width="{w:g}" height="{h:g}" fill="white"/>','<defs>']
    for i in range(len(labels)):
        x,y,cw,ch=layout.cell(i); p=layout.padding_mm
        a.append(f'<clipPath id="cell{i}"><rect x="{x+p:.6f}" y="{y+p:.6f}" width="{cw-2*p:.6f}" height="{ch-2*p:.6f}"/></clipPath>')
    a.append('</defs>')
    for i in range(layout.rows*layout.columns):
        x,y,cw,ch=layout.cell(i)
        a.append(f'<rect x="{x:.6f}" y="{y:.6f}" width="{cw:.6f}" height="{ch:.6f}" fill="none" stroke="#7b8590" stroke-width="0.18"/>')
        if i<len(labels):
            a.append(f'<text x="{x+cw/2:.6f}" y="{y+ch/2:.6f}" dominant-baseline="middle" text-anchor="middle" clip-path="url(#cell{i})" font-family="{family}, sans-serif" font-size="{fs:.6f}" fill="#111">{escape(labels[i])}</text>')
    a.append("</svg>")
    return ("\n".join(a)+"\n").encode("utf-8")

def png(layout,labels,allow_overflow=False):
    labels=_validate_export(layout,labels,allow_overflow)
    try: from PIL import Image,ImageDraw
    except ImportError: raise ValueError("PNG export requires Pillow") from None
    font=_font(layout)
    if font is None: raise ValueError("PNG export needs DejaVu Sans, Segoe UI or Arial system font")
    w,h,_,_=layout.geometry(); scale=layout.dpi/25.4
    im=Image.new("RGB",(round(w*scale),round(h*scale)),"white"); draw=ImageDraw.Draw(im)
    for i in range(layout.rows*layout.columns):
        x,y,cw,ch=layout.cell(i)
        box=tuple(round(v*scale) for v in (x,y,x+cw,y+ch))
        if i<len(labels):
            p=layout.padding_mm; l,t,r,b=map(lambda v:round(v*scale),(x+p,y+p,x+cw-p,y+ch-p))
            if r<=l or b<=t: raise ValueError("Printable region smaller than one pixel")
            tile=Image.new("RGB",(r-l,b-t),"white"); td=ImageDraw.Draw(tile)
            bb=font.getbbox(labels[i])
            td.text(((tile.width-(bb[2]-bb[0]))/2-bb[0],(tile.height-(bb[3]-bb[1]))/2-bb[1]),labels[i],font=font,fill="#111")
            im.paste(tile,(l,t))
        draw.rectangle(box,outline="#7b8590",width=max(1,round(0.18*scale)))
    out=BytesIO(); im.save(out,format="PNG",dpi=(layout.dpi,layout.dpi))
    return out.getvalue()

def save_new(path,content):
    p=Path(path)
    if os.name=="nt" and str(p).startswith(("\\\\","//")): raise ValueError("Remote paths unsupported")
    try:
        with p.open("xb") as f: f.write(content)
    except FileExistsError: raise ValueError("Destination exists; select a new filename") from None
    except OSError: raise ValueError("Unable to save selected destination") from None
