from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
from . import __version__
from .core import FILESYSTEMS,capacity_bytes,advise,render,save_report,MAX_ENTRIES,MAX_DEPTH

def main(argv=None):
    cmd=argparse.ArgumentParser(description="USBFormatAdvisor — read-only compatibility estimate")
    cmd.add_argument("--version",action="version",version=__version__)
    cmd.add_argument("source",type=Path);cmd.add_argument("--filesystem",choices=FILESYSTEMS,required=True)
    free=cmd.add_mutually_exclusive_group(required=True);free.add_argument("--free-bytes");free.add_argument("--free-gib")
    cmd.add_argument("--cluster-kib",type=int,default=32,help="Assumed allocation unit, power of two; not measured")
    cmd.add_argument("--max-entries",type=int,default=MAX_ENTRIES);cmd.add_argument("--max-depth",type=int,default=MAX_DEPTH)
    cmd.add_argument("--json",action="store_true");cmd.add_argument("--output",type=Path)
    cmd.add_argument("--include-relative-paths",action="store_true",help="Explicitly include filenames/relative paths in local report")
    args=cmd.parse_args(argv)
    try:
        if args.output and args.output.exists():raise FileExistsError("Output exists; choose a different file")
        free_bytes=capacity_bytes(args.free_bytes if args.free_bytes is not None else args.free_gib,"bytes" if args.free_bytes is not None else "GiB")
        result=advise(args.source,args.filesystem,free_bytes,args.cluster_kib,max_entries=args.max_entries,max_depth=args.max_depth)
        if args.output:save_report(result,args.output,args.include_relative_paths)
        print(json.dumps(result.report(args.include_relative_paths),ensure_ascii=True,indent=2) if args.json else render(result,args.include_relative_paths),end="\n" if args.json else "")
        return 2 if not result.summary["inventory_complete"] or result.summary["risk_count"] else 0
    except (OSError,ValueError,RuntimeError) as exc:
        print(f"USBFormatAdvisor: {exc}",file=sys.stderr);return 1
if __name__=="__main__":raise SystemExit(main())
