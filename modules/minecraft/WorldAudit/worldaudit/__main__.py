from __future__ import annotations
import argparse
from pathlib import Path
from . import __version__
from .core import audit_world,Cancelled
from .labels import format_report


def main(argv=None):
    parser=argparse.ArgumentParser(description='Read-only bounded Minecraft Java Anvil world structure audit. No repairs.')
    parser.add_argument('world',nargs='?',type=Path,help='one local world folder (close Minecraft first)')
    parser.add_argument('--max-regions',type=int,default=512,help='region files to inspect, 1–10000 (default 512)')
    parser.add_argument('--json',action='store_true',help='print report with relative paths only')
    parser.add_argument('--lang',choices=['en','ru'],default='en')
    parser.add_argument('--gui',action='store_true',help='native Tk window')
    parser.add_argument('--version',action='version',version=__version__)
    args=parser.parse_args(argv)
    if args.gui:
        from .gui import launch
        return launch(args.lang)
    if not args.world:parser.error('Select a world folder or --gui')
    try:report=audit_world(args.world,args.max_regions)
    except ValueError as exc:parser.error(str(exc))
    except (KeyboardInterrupt,Cancelled):return 2
    print(report.to_json() if args.json else format_report(report,args.lang))
    if not report.complete:return 2
    return 1 if report.severity_counts.get('error',0) else 0

if __name__=='__main__':raise SystemExit(main())
