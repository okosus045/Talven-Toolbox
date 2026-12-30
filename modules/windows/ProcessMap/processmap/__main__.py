from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
from . import __version__
from .core import sample,tree_text,save_aggregate

def main(argv=None):
    cmd=argparse.ArgumentParser(description="ProcessMap — read-only local process tree")
    cmd.add_argument("--version",action="version",version=__version__)
    cmd.add_argument("--interval",type=float,default=.5)
    cmd.add_argument("--search",default="",help="Local name substring or exact PID filter with ancestors")
    cmd.add_argument("--json",action="store_true",help="Redacted aggregate only, no PID or names")
    cmd.add_argument("--output",type=Path,help="New redacted aggregate JSON report")
    args=cmd.parse_args(argv)
    try:
        if args.output and args.output.exists():raise FileExistsError("Output exists; choose a different file")
        result=sample(args.interval)
        if args.output:save_aggregate(result,args.output)
        print(json.dumps(result.aggregate(),ensure_ascii=True,indent=2) if args.json else tree_text(result,args.search),end="\n" if args.json else "")
        return 0 if result.complete else 2
    except (OSError,ValueError,RuntimeError) as exc:
        print(f"ProcessMap: {exc}",file=sys.stderr);return 1
if __name__=="__main__":raise SystemExit(main())
