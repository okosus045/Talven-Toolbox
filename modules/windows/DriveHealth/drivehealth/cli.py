import argparse
from pathlib import Path
import sys
from .core import inventory,describe,write_report,Cancelled

def main(argv=None):
    p=argparse.ArgumentParser(description="Read-only local disk inventory/health evidence; no self-tests.")
    sub=p.add_subparsers(dest="cmd",required=True)
    sub.add_parser("gui")
    q=sub.add_parser("inspect");q.add_argument("--smart",action="store_true",help="Linux ONLY: explicitly permit read-only smartctl query; may wake drive")
    q.add_argument("--output",type=Path)
    args=p.parse_args(argv)
    if args.cmd=="gui":
        from .gui import launch
        return launch()
    try:
        if args.smart:print("Opt-in SMART read-only query; standby guard may not prevent wake.",flush=True)
        report=inventory(smart=args.smart);print(describe(report))
        if args.output:write_report(report,args.output)
        return 0
    except (OSError,ValueError,Cancelled) as exc:
        print("DriveHealth: "+str(exc),file=sys.stderr);return 2
    except KeyboardInterrupt:return 130
