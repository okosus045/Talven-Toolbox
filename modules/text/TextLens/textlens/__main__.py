from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
from . import __version__
from .core import ENCODINGS,MAX_BYTES,Cleanup,load_text,from_bytes,analyze,cleanup,render,save_report,save_cleaned
def main(argv=None):
    cmd=argparse.ArgumentParser(description="TextLens — local Unicode text inspection")
    cmd.add_argument("--version",action="version",version=__version__)
    sub=cmd.add_subparsers(dest="mode",required=True)
    view=sub.add_parser("inspect",help="Metadata-only inspection")
    group=view.add_mutually_exclusive_group(required=True);group.add_argument("--file",type=Path);group.add_argument("--stdin",action="store_true")
    view.add_argument("--encoding",choices=ENCODINGS,default="utf-8")
    view.add_argument("--json",action="store_true");view.add_argument("--output",type=Path,help="New metadata JSON report")
    clean=sub.add_parser("clean",help="Explicit cleanup to a new UTF-8 file")
    clean.add_argument("input",type=Path);clean.add_argument("output",type=Path)
    clean.add_argument("--encoding",choices=ENCODINGS,default="utf-8")
    clean.add_argument("--normalize",choices=("none","NFC","NFKC"),default="none")
    clean.add_argument("--line-endings",choices=("preserve","lf","crlf"),default="preserve")
    clean.add_argument("--remove-bidi",action="store_true");clean.add_argument("--remove-zero-width",action="store_true")
    clean.add_argument("--remove-controls",action="store_true");clean.add_argument("--normalize-nbsp",action="store_true")
    args=cmd.parse_args(argv)
    try:
        if args.output and args.output.exists():raise FileExistsError("Output exists; choose a different file")
        if args.mode=="inspect":
            text,meta=from_bytes(sys.stdin.buffer.read(MAX_BYTES+1),args.encoding) if args.stdin else load_text(args.file,args.encoding)
            report=analyze(text,meta)
            if args.output:save_report(report,args.output)
            print(json.dumps(report,ensure_ascii=True,indent=2) if args.json else render(report),end="\n" if args.json else "")
        else:
            text,_=load_text(args.input,args.encoding)
            options=Cleanup(args.normalize,args.line_endings,args.remove_bidi,args.remove_zero_width,args.remove_controls,args.normalize_nbsp)
            result=cleanup(text,options);save_cleaned(result,args.output)
            print(f"New UTF-8 file created. Code points: {len(text)} -> {len(result)}; changed: {result!=text}")
        return 0
    except (OSError,ValueError,RuntimeError) as exc:
        # UnicodeDecodeError text may include the invalid source byte(s); never echo those.
        if isinstance(exc,UnicodeError):print("TextLens: invalid input/output encoding",file=sys.stderr)
        else:print(f"TextLens: {exc}",file=sys.stderr)
        return 1
if __name__=="__main__":raise SystemExit(main())
