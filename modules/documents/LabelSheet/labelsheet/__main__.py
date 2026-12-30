import argparse
import json
import sys
from .core import Layout,assess,svg,png,save_new,MAX_LABELS,MAX_CHARS

def main():
    p=argparse.ArgumentParser(description="Preview printable local label sheets")
    p.add_argument("--gui",action="store_true")
    p.add_argument("--paper",choices=["A4","Letter"],default="A4")
    p.add_argument("--rows",type=int,default=8); p.add_argument("--columns",type=int,default=3)
    p.add_argument("--margin-mm",type=float,default=10); p.add_argument("--gap-mm",type=float,default=2)
    p.add_argument("--padding-mm",type=float,default=2); p.add_argument("--font-pt",type=float,default=12); p.add_argument("--dpi",type=int,default=300)
    p.add_argument("--label",action="append",default=[]); p.add_argument("--stdin",action="store_true")
    p.add_argument("--output",help="New .svg or .png file"); p.add_argument("--allow-overflow",action="store_true")
    args=p.parse_args()
    if args.gui:
        from .gui import run
        run(); return 0
    try:
        layout=Layout(args.paper,args.rows,args.columns,args.margin_mm,args.gap_mm,args.padding_mm,args.font_pt,args.dpi)
        labels=args.label
        if args.stdin:
            bound=MAX_LABELS*(MAX_CHARS*4+2)
            data=sys.stdin.buffer.read(bound+1)
            if len(data)>bound: raise ValueError("Input too large")
            try: labels+=data.decode("utf-8-sig").splitlines()
            except UnicodeError: raise ValueError("Use UTF-8 input") from None
        report=assess(layout,labels)
        if args.output:
            ext=args.output.rsplit(".",1)[-1].lower()
            if ext=="svg": content=svg(layout,labels,args.allow_overflow)
            elif ext=="png": content=png(layout,labels,args.allow_overflow)
            else: raise ValueError("Output must be .svg or .png")
            save_new(args.output,content)
        print(json.dumps(report,indent=2))
    except ValueError as exc:
        print(str(exc),file=sys.stderr); return 2
    return 0
if __name__=="__main__": raise SystemExit(main())
