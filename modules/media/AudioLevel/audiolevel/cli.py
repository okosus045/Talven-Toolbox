import argparse
from pathlib import Path
import sys
from .core import analyze,describe,write_report,AudioError,Cancelled

def main(argv=None):
    p=argparse.ArgumentParser(description="Streaming local integer PCM WAV level stats; no playback or audio export.")
    sub=p.add_subparsers(dest="cmd",required=True)
    sub.add_parser("gui")
    q=sub.add_parser("inspect");q.add_argument("wav",type=Path);q.add_argument("--minimum-bin-seconds",type=float,default=1)
    q.add_argument("--output",type=Path)
    args=p.parse_args(argv)
    if args.cmd=="gui":
        from .gui import launch
        return launch()
    try:
        report=analyze(args.wav,minimum_bin_seconds=args.minimum_bin_seconds)
        print(describe(report))
        if args.output:write_report(report,args.output)
        return 0 if report["complete"] else 1
    except (OSError,ValueError,AudioError,Cancelled) as exc:
        print("AudioLevel: "+str(exc),file=sys.stderr);return 2
    except KeyboardInterrupt:return 130
