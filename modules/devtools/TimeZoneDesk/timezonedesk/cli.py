import argparse
from pathlib import Path
import sys
from .core import convert,overlap,parse_rule,conversion_text,overlap_text,write_text,zones

def main(argv=None):
    p=argparse.ArgumentParser(description="Offline IANA timezone meeting planner.")
    sub=p.add_subparsers(dest="cmd",required=True)
    sub.add_parser("gui");sub.add_parser("zones")
    q=sub.add_parser("convert");q.add_argument("--source",required=True);q.add_argument("--date",required=True)
    q.add_argument("--time",required=True);q.add_argument("--zone",action="append",required=True)
    q.add_argument("--choice",choices=("earlier","later"));q.add_argument("--output",type=Path)
    q=sub.add_parser("overlap");q.add_argument("--source",required=True);q.add_argument("--date",required=True)
    q.add_argument("--work",action="append",required=True);q.add_argument("--weekdays-only",action="store_true")
    q.add_argument("--minimum-minutes",type=int,default=30);q.add_argument("--output",type=Path)
    args=p.parse_args(argv)
    if args.cmd=="gui":
        from .gui import launch
        return launch()
    if args.cmd=="zones":
        print("\n".join(zones()));return 0
    try:
        if args.cmd=="convert":
            r=convert(args.source,args.date,args.time,args.zone,args.choice);text=conversion_text(r)
            complete=r["status"]=="resolved"
        else:
            r=overlap(args.source,args.date,[parse_rule(x,args.weekdays_only) for x in args.work],args.minimum_minutes)
            text=overlap_text(r);complete=r["coverage_complete"]
        print(text)
        if args.output:write_text(text,args.output)
        return 0 if complete else 1
    except (ValueError,OSError) as exc:
        print("TimeZoneDesk: "+str(exc),file=sys.stderr);return 2
