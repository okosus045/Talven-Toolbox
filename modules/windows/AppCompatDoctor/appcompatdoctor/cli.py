import argparse
from pathlib import Path
import sys
from .core import diagnose,describe,write_report,PEError,Cancelled

def main(argv=None):
    p=argparse.ArgumentParser(description="Static bounded Windows PE architecture/import inspection. No code loading.")
    sub=p.add_subparsers(dest="cmd",required=True)
    sub.add_parser("gui")
    q=sub.add_parser("inspect");q.add_argument("image",type=Path);q.add_argument("--target",type=Path)
    q.add_argument("--output",type=Path)
    args=p.parse_args(argv)
    if args.cmd=="gui":
        from .gui import launch
        return launch()
    try:
        r=diagnose(args.image,args.target);print(describe(r))
        if args.output:write_report(r,args.output)
        return 0 if r["imports_complete"] else 1
    except (OSError,PEError,ValueError,Cancelled) as exc:
        print("AppCompatDoctor: "+str(exc),file=sys.stderr);return 2
    except KeyboardInterrupt:return 130
