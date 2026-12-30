import argparse,json,sys
from .core import *
def main(argv=None):
    p=argparse.ArgumentParser(description="Read-only window geometry and fit preview")
    p.add_argument("--version",action="version",version="WindowRescue 0.1.0")
    sub=p.add_subparsers(dest="action")
    for mode in ("scan","demo"):
        s=sub.add_parser(mode);s.add_argument("--export")
    m=sub.add_parser("manual");m.add_argument("--display",type=int,nargs=4,required=True,action="append")
    m.add_argument("--workarea",type=int,nargs=4,required=True,action="append");m.add_argument("--window",type=int,nargs=4,required=True,action="append");m.add_argument("--export")
    a=p.parse_args(argv)
    try:
        if not a.action:
            from .gui import launch
            launch();return 0
        if a.action=="scan":r=collect_windows()
        elif a.action=="demo":r=demo()
        else:
            if len(a.display)!=len(a.workarea):raise ValueError("Provide equal display/workarea counts")
            r=review([Window(0,Rect(*w)) for w in a.window],[Monitor(Rect(*w),Rect(*d)) for d,w in zip(a.display,a.workarea)])
        if a.export:write_report(a.export,r)
        print(json.dumps(r,indent=2));return 0
    except (ValueError,OSError) as exc:print(f"WindowRescue: {exc}",file=sys.stderr);return 2
