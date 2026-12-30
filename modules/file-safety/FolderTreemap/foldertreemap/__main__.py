from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
from . import __version__
from .core import scan,render,save_new,MAX_ENTRIES,MAX_DEPTH

def main(argv=None):
    cmd=argparse.ArgumentParser(description="FolderTreemap — local static folder sizes")
    cmd.add_argument("--version",action="version",version=__version__)
    cmd.add_argument("folder",type=Path);cmd.add_argument("--max-entries",type=int,default=MAX_ENTRIES);cmd.add_argument("--max-depth",type=int,default=MAX_DEPTH)
    cmd.add_argument("--json",action="store_true");cmd.add_argument("--output",type=Path)
    args=cmd.parse_args(argv)
    try:
        if args.output and args.output.exists():raise FileExistsError("Output exists; choose a different file")
        result=scan(args.folder,max_entries=args.max_entries,max_depth=args.max_depth)
        if args.output:save_new(result.report(),args.output)
        print(json.dumps(result.report(),ensure_ascii=True,indent=2) if args.json else render(result),end="\n" if args.json else "")
        return 0 if result.complete else 2
    except (OSError,ValueError,RuntimeError) as exc:
        print(f"FolderTreemap: {exc}",file=sys.stderr);return 1
if __name__=="__main__":raise SystemExit(main())
