import argparse
import json
import sys
from .core import inspect,pretty,read_document,save_new

def main():
    p=argparse.ArgumentParser(description="Review one local XML file")
    group=p.add_mutually_exclusive_group(required=True)
    group.add_argument("--gui",action="store_true"); group.add_argument("--file")
    p.add_argument("--pretty-copy",help="New XML file; formatting may change significant whitespace")
    p.add_argument("--accept-whitespace-changes",action="store_true")
    args=p.parse_args()
    if args.gui:
        from .gui import run
        run();return 0
    try:
        data=read_document(args.file); result=inspect(data)
        if args.pretty_copy:
            if not args.accept_whitespace_changes: raise ValueError("Pretty formatting may alter significant whitespace; use --accept-whitespace-changes")
            save_new(args.pretty_copy,pretty(data))
        print(json.dumps(result.report,ensure_ascii=True,indent=2))
    except ValueError as exc:
        print(str(exc),file=sys.stderr);return 2
    return 0
if __name__=="__main__": raise SystemExit(main())
