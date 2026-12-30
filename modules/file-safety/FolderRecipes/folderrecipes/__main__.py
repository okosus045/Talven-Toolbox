from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
from . import __version__
from .core import builtin,parse_rules,plan,render,save_report,MAX_ENTRIES,MAX_DEPTH

def main(argv=None):
    cmd=argparse.ArgumentParser(description="FolderRecipes — preview-only folder organization")
    cmd.add_argument("--version",action="version",version=__version__)
    cmd.add_argument("folder",type=Path)
    rules=cmd.add_mutually_exclusive_group();rules.add_argument("--recipe",choices=("type","date","extension"),default="type")
    rules.add_argument("--rules",type=Path,help="Local text recipe file: kind|pattern|destination")
    cmd.add_argument("--recursive",action="store_true",help="Include nested files as proposal sources")
    cmd.add_argument("--max-entries",type=int,default=MAX_ENTRIES);cmd.add_argument("--max-depth",type=int,default=MAX_DEPTH)
    cmd.add_argument("--json",action="store_true");cmd.add_argument("--output",type=Path)
    args=cmd.parse_args(argv)
    try:
        if args.output and args.output.exists():raise FileExistsError("Output exists; choose a different file")
        if args.rules:
            with args.rules.open("rb") as file:data=file.read(65537)
            if len(data)>65536:raise ValueError("Rule file exceeds 64 KiB")
            rules=parse_rules(data.decode("utf-8"))
        else:rules=builtin(args.recipe)
        report=plan(args.folder,rules,args.recursive,max_entries=args.max_entries,max_depth=args.max_depth)
        if args.output:save_report(report,args.output)
        print(json.dumps(report,ensure_ascii=True,indent=2) if args.json else render(report),end="\n" if args.json else "")
        return 2 if not report["inventory_complete"] or report["counts"].get("conflict",0) else 0
    except (OSError,ValueError,RuntimeError) as exc:
        print(f"FolderRecipes: {exc}",file=sys.stderr);return 1
if __name__=="__main__":raise SystemExit(main())
