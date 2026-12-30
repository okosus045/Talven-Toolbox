import argparse
from pathlib import Path
import math
import sys
import time
from .core import inspect,parse_ports,redacted,describe,write_report

def main(argv=None):
    p=argparse.ArgumentParser(description="Explicit local TCP listener / UDP bound-port observations, no network probes.")
    sub=p.add_subparsers(dest="cmd",required=True)
    sub.add_parser("gui")
    for mode in ("inspect","watch"):
        q=sub.add_parser(mode);q.add_argument("--ports",required=True)
        q.add_argument("--protocol",choices=("tcp","udp","both"),default="both")
        q.add_argument("--redacted",action="store_true");q.add_argument("--output",type=Path)
        if mode=="watch":
            q.add_argument("--seconds",type=float,default=10);q.add_argument("--interval",type=float,default=2)
    args=p.parse_args(argv)
    if args.cmd=="gui":
        from .gui import launch
        return launch()
    try:
        ports=parse_ports(args.ports)
        if args.cmd=="watch" and (not math.isfinite(args.seconds) or not 1<=args.seconds<=3600 or not math.isfinite(args.interval) or not 1<=args.interval<=60):
            raise ValueError("watch seconds must be 1..3600; interval 1..60")
        report=None;start=time.monotonic()
        try:
            while True:
                report=inspect(ports,args.protocol)
                if args.redacted:report=redacted(report)
                print(report["captured_utc"]+"\n"+describe(report),flush=True)
                if args.cmd=="inspect":break
                remaining=args.seconds-(time.monotonic()-start)
                if remaining<=0:break
                time.sleep(min(args.interval,remaining))
                if time.monotonic()-start>=args.seconds:break
        except KeyboardInterrupt:
            pass
        if args.output and report is not None:write_report(report,args.output)
        return 0
    except (OSError,ValueError,TypeError) as exc:
        print("PortWatch: "+str(exc),file=sys.stderr);return 2
