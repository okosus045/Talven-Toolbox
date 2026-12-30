import argparse
from pathlib import Path
import sys
from .core import snapshot,compare,read_snapshot,describe,write_report

def main(argv=None):
    p=argparse.ArgumentParser(description="Local read-only boot/shutdown timing evidence.")
    sub=p.add_subparsers(dest="cmd",required=True)
    sub.add_parser("gui")
    q=sub.add_parser("snapshot");q.add_argument("--count",type=int,default=30);q.add_argument("--output",type=Path)
    q=sub.add_parser("compare");q.add_argument("before",type=Path);q.add_argument("after",type=Path);q.add_argument("--output",type=Path)
    args=p.parse_args(argv)
    if args.cmd=="gui":
        from .gui import launch
        return launch()
    try:
        report=snapshot(count=args.count) if args.cmd=="snapshot" else compare(read_snapshot(args.before),read_snapshot(args.after))
        print(describe(report))
        if args.output:write_report(report,args.output)
        return 0
    except (OSError,ValueError,TypeError,KeyError) as exc:
        print("BootDiary: "+str(exc),file=sys.stderr);return 2
    except KeyboardInterrupt:return 130
