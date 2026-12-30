from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
from . import __version__
from .core import ENCODINGS,Options,read_text,compare,render,save_report,save_patch

def main(argv=None):
    cmd=argparse.ArgumentParser(description="DocDiff — local text-file comparison")
    cmd.add_argument("--version",action="version",version=__version__)
    cmd.add_argument("left",type=Path);cmd.add_argument("right",type=Path)
    cmd.add_argument("--left-encoding",choices=ENCODINGS,default="utf-8");cmd.add_argument("--right-encoding",choices=ENCODINGS,default="utf-8")
    cmd.add_argument("--ignore-whitespace",action="store_true");cmd.add_argument("--ignore-line-endings",action="store_true")
    cmd.add_argument("--json",action="store_true");cmd.add_argument("--output",type=Path,help="New redacted JSON report")
    cmd.add_argument("--patch-output",type=Path,help="New content-bearing UTF-8 review patch")
    cmd.add_argument("--include-content",action="store_true",help="Explicit approval to include source content in local patch")
    args=cmd.parse_args(argv)
    try:
        if args.patch_output and not args.include_content:raise ValueError("Patch export requires --include-content; it contains source text")
        if args.include_content and not args.patch_output:raise ValueError("--include-content requires --patch-output")
        for path in (args.output,args.patch_output):
            if path and path.exists():raise FileExistsError("Output exists; choose a different path")
        if args.output and args.patch_output and args.output.resolve()==args.patch_output.resolve():raise ValueError("Report and patch must use separate new paths")
        left,meta_a=read_text(args.left,args.left_encoding);right,meta_b=read_text(args.right,args.right_encoding)
        result=compare(left,right,Options(args.ignore_whitespace,args.ignore_line_endings),meta_a,meta_b)
        if args.output:save_report(result.report,args.output)
        if args.patch_output:save_patch(result,args.patch_output,include_content=args.include_content)
        print(json.dumps(result.report,ensure_ascii=True,indent=2) if args.json else render(result.report),end="\n" if args.json else "")
        return 0 if result.report["equal_under_options"] else 2
    except (OSError,ValueError,RuntimeError) as exc:
        print("DocDiff: invalid source/output encoding" if isinstance(exc,UnicodeError) else f"DocDiff: {exc}",file=sys.stderr)
        return 1
if __name__=="__main__":raise SystemExit(main())
