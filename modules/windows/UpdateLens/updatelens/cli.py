import argparse
from pathlib import Path
import signal
import sys
import threading
from .core import Command,compare,describe,write_report

def main(argv=None):
    p=argparse.ArgumentParser(description="Compare two explicitly trusted direct-executable benchmark commands.")
    sub=p.add_subparsers(dest="cmd",required=True)
    sub.add_parser("gui")
    c=sub.add_parser("compare")
    c.add_argument("--before",type=Path,required=True)
    c.add_argument("--after",type=Path,required=True)
    c.add_argument("--before-arg",action="append",default=[],help="repeat for each argument; use --before-arg=--flag")
    c.add_argument("--after-arg",action="append",default=[])
    c.add_argument("--trusted-executables",action="store_true",help="explicitly authorize running both commands")
    c.add_argument("--rounds",type=int,default=3);c.add_argument("--timeout",type=float,default=10)
    c.add_argument("--interval",type=float,default=.1);c.add_argument("--output",type=Path)
    args=p.parse_args(argv)
    if args.cmd=="gui":
        from .gui import launch
        return launch()
    if not args.trusted_executables:p.error("--trusted-executables is required; chosen apps run with your permissions")
    cancel=threading.Event()
    # Catch Ctrl+C as explicit cooperative cancellation, ensuring owned child cleanup.
    old=signal.signal(signal.SIGINT,lambda *_:cancel.set())
    try:
        report=compare(Command(args.before,tuple(args.before_arg)),Command(args.after,tuple(args.after_arg)),
                       rounds=args.rounds,timeout=args.timeout,interval=args.interval,
                       trusted=True,cancel=cancel.is_set,
                       progress=lambda r:print(f"{r.round} {r.label}: {r.status} ({r.samples} samples)",flush=True))
        print(describe(report))
        if args.output:write_report(report,args.output)
        return 130 if cancel.is_set() else 0
    except (OSError,ValueError,TypeError) as exc:
        print(f"UpdateLens: {exc}",file=sys.stderr);return 2
    finally:
        signal.signal(signal.SIGINT,old)
