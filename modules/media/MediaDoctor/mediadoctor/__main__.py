from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
from . import __version__
from .core import inspect,render,save_new

def main(argv=None):
    cmd=argparse.ArgumentParser(description="MediaDoctor — local media metadata and optional packet walk")
    cmd.add_argument("--version",action="version",version=__version__)
    cmd.add_argument("media",type=Path)
    cmd.add_argument("--packet-check",action="store_true",help="Walk packets, without rendering audio/video")
    cmd.add_argument("--timeout",type=float,default=30)
    cmd.add_argument("--json",action="store_true")
    cmd.add_argument("--output",type=Path,help="Create new local JSON report")
    args=cmd.parse_args(argv)
    try:
        if args.output and args.output.exists():raise FileExistsError("Output exists; choose a different file")
        report=inspect(args.media,args.packet_check,args.timeout)
        if args.output:save_new(report,args.output)
        print(json.dumps(report,ensure_ascii=False,indent=2) if args.json else render(report),end="\n" if args.json else "")
        return 2 if report["integrity"]=="diagnostics reported" or any(f["severity"]=="risk" for f in report["findings"]) else 0
    except (OSError,ValueError,RuntimeError) as exc:
        print(f"MediaDoctor: {exc}",file=sys.stderr);return 1
if __name__=="__main__":raise SystemExit(main())
