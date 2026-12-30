from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
from . import __version__
from .core import inspect,render,save_new

def main(argv=None):
    parser=argparse.ArgumentParser(description="PDFProof — local PDF structure audit")
    parser.add_argument("--version",action="version",version=__version__)
    parser.add_argument("pdf",type=Path);parser.add_argument("--timeout",type=float,default=30)
    parser.add_argument("--json",action="store_true");parser.add_argument("--output",type=Path)
    args=parser.parse_args(argv)
    try:
        if args.output and args.output.exists():raise FileExistsError("Output exists; choose a different file")
        report=inspect(args.pdf,args.timeout)
        if args.output:save_new(report,args.output)
        print(json.dumps(report,ensure_ascii=False,indent=2) if args.json else render(report),end="\n" if args.json else "")
        return 2 if report["scan_partial"] or any(f["severity"]=="risk" for f in report["findings"]) else 0
    except (OSError,ValueError,RuntimeError) as exc:
        print(f"PDFProof: {exc}",file=sys.stderr);return 1
if __name__=="__main__":raise SystemExit(main())
