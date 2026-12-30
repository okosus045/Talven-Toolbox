import argparse,json,sys
from .core import *

def main(argv=None):
    p=argparse.ArgumentParser(description="Exact rational frame and timecode arithmetic")
    p.add_argument("--version",action="version",version="TimecodeDesk 0.1.0")
    sub=p.add_subparsers(dest="action")
    for mode in ("parse","format","seconds","offset","duration"):
        s=sub.add_parser(mode);s.add_argument("--rate",required=True,choices=RATES);s.add_argument("--drop",action="store_true")
        if mode=="parse":s.add_argument("label")
        elif mode=="format":s.add_argument("frame",type=int)
        elif mode=="seconds":s.add_argument("value");s.add_argument("--round",choices=("exact","floor","ceil","nearest"),default="exact")
        elif mode=="offset":s.add_argument("label");s.add_argument("delta",type=int)
        else:s.add_argument("start");s.add_argument("end");s.add_argument("--inclusive",action="store_true")
    a=p.parse_args(argv)
    try:
        if not a.action:
            from .gui import launch
            launch();return 0
        if a.action=="parse":r=result(parse(a.label,a.rate,a.drop),a.rate,a.drop)
        elif a.action=="format":r=result(a.frame,a.rate,a.drop)
        elif a.action=="seconds":r=result(from_seconds(a.value,a.rate,a.round),a.rate,a.drop)
        elif a.action=="offset":r=offset(a.label,a.delta,a.rate,a.drop)
        else:r=duration(a.start,a.end,a.rate,a.drop,a.inclusive)
        print(json.dumps(r,indent=2));return 0
    except (ValueError,TypeError) as exc:print(f"TimecodeDesk: {exc}",file=sys.stderr);return 2
