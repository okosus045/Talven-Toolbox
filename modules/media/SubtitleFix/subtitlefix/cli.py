import argparse
from pathlib import Path
import sys
from .core import load_document,inspect,retime,describe,export


def main(argv=None):
    p=argparse.ArgumentParser(description="Inspect and retime user-selected SRT/WebVTT. Preview and export to a new file.")
    sub=p.add_subparsers(dest="cmd",required=True)
    sub.add_parser("gui")
    for mode in ("inspect","preview","export"):
        q=sub.add_parser(mode);q.add_argument("input",type=Path);q.add_argument("--reading-limit",type=float,default=20)
        if mode!="inspect":
            q.add_argument("--shift-ms",type=int,default=0);q.add_argument("--stretch",default="1")
        if mode=="export":
            q.add_argument("output",type=Path)
            q.add_argument("--apply",action="store_true",help="explicitly apply the previewed transform")
    args=p.parse_args(argv)
    if args.cmd=="gui":
        from .gui import launch
        return launch()
    try:
        before=load_document(args.input)
        after=retime(before,args.shift_ms,args.stretch) if args.cmd!="inspect" else before
        print(describe(before,after,args.reading_limit),flush=True)
        if args.cmd=="export":
            if not args.apply:
                print("Preview only; pass --apply after reviewing the transformation.",file=sys.stderr)
                return 2
            export(after,args.output)
            print("Exported new file. Original untouched.")
        return 0
    except (OSError,ValueError) as exc:
        print("SubtitleFix: "+str(exc),file=sys.stderr);return 2
