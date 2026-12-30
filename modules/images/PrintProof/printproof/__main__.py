from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
from . import __version__
from .core import compute,describe,PAPERS,MODES
from .images import open_image,export_png
def main(argv=None):
    cmd=argparse.ArgumentParser(description="PrintProof — computed paper layout preview")
    cmd.add_argument("--version",action="version",version=__version__)
    sub=cmd.add_subparsers(dest="command",required=True)
    layout=sub.add_parser("layout",help="Compute geometry from pixel dimensions without Pillow")
    layout.add_argument("width",type=int);layout.add_argument("height",type=int)
    preview=sub.add_parser("preview",help="Inspect selected raster and optionally export PNG")
    preview.add_argument("image",type=Path);preview.add_argument("--output",type=Path)
    preview.add_argument("--preview-dpi",type=int,default=96)
    preview.add_argument("--no-guides",action="store_true")
    for p in (layout,preview):
        p.add_argument("--paper",choices=PAPERS,default="A4")
        p.add_argument("--orientation",choices=("portrait","landscape"),default="portrait")
        p.add_argument("--mode",choices=MODES,default="fit")
        p.add_argument("--margins",type=float,nargs=4,metavar=("TOP","RIGHT","BOTTOM","LEFT"),default=(5,5,5,5))
        p.add_argument("--source-dpi",type=float,default=300)
        p.add_argument("--json",action="store_true")
    args=cmd.parse_args(argv)
    try:
        if args.command=="preview":
            if args.output and args.output.exists():raise FileExistsError("Output exists; choose a different file")
            image=open_image(args.image);size=image.size
        else:size=(args.width,args.height)
        plan=compute(*size,args.paper,args.orientation,args.mode,args.margins,args.source_dpi)
        if args.command=="preview" and args.output:export_png(image,plan,args.output,args.preview_dpi,not args.no_guides)
        print(json.dumps(plan.obj(),indent=2) if args.json else describe(plan),end="\n" if args.json else "")
        return 0
    except (OSError,ValueError,RuntimeError) as exc:
        print(f"PrintProof: {exc}",file=sys.stderr);return 1
if __name__=="__main__":raise SystemExit(main())
