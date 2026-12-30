import argparse
import json
import sys
from .core import inspect,read_certificate

def main():
    parser=argparse.ArgumentParser(description="Review one local X.509 certificate")
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--gui",action="store_true"); mode.add_argument("--file")
    parser.add_argument("--date",help="YYYY-MM-DD at midnight UTC")
    parser.add_argument("--reveal",action="store_true",help="Explicitly show subject, issuer and SANs (may be sensitive)")
    parser.add_argument("--json",action="store_true")
    args=parser.parse_args()
    if args.gui:
        from .gui import run
        run(); return 0
    try: result=inspect(read_certificate(args.file),args.date,args.reveal)
    except ValueError as exc:
        print(str(exc),file=sys.stderr); return 2
    if args.json: print(json.dumps(result,ensure_ascii=True,indent=2))
    else:
        for k,v in result.items():
            if k=="local_reveal": print("Explicit local reveal:",json.dumps(v,ensure_ascii=True,indent=2))
            else: print(f"{k}: {v}")
    return 0
if __name__=="__main__": raise SystemExit(main())
