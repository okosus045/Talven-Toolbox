from __future__ import annotations
import argparse
import sys
import threading
from . import __version__
from .core import monitor,validate_monitor,normalize_names
from .labels import snapshot_text


def main(argv=None):
    parser=argparse.ArgumentParser(description='Read-only local service status snapshots. No service control, remote access or log collection.')
    parser.add_argument('services',nargs='*',help='exact service names only (1–16)')
    parser.add_argument('--samples',type=int,default=1,help='number of status snapshots (1–240; default 1)')
    parser.add_argument('--interval',type=float,default=5,help='seconds between completed snapshots, 5–3600')
    parser.add_argument('--json',action='store_true',help='redacted JSON history (names generic unless --show-names)')
    parser.add_argument('--show-names',action='store_true',help='include service names in JSON; review before sharing')
    parser.add_argument('--lang',choices=['en','ru'],default='en')
    parser.add_argument('--gui',action='store_true',help='native Tk window')
    parser.add_argument('--version',action='version',version=__version__)
    args=parser.parse_args(argv)
    if args.gui:
        from .gui import launch
        return launch(args.lang)
    try:normalize_names(args.services);validate_monitor(args.interval,args.samples)
    except ValueError as exc:parser.error(str(exc))
    stop=threading.Event()
    def display(snapshot):
        if not args.json:print(snapshot_text(snapshot,args.lang),flush=True)
    try:history=monitor(args.services,args.interval,args.samples,stop,display)
    except KeyboardInterrupt:
        stop.set();return 130
    if args.json:print(history.to_json(args.show_names))
    if not history.snapshots:return 1
    return 1 if any(s.status in ('missing','unknown','unavailable','permission_denied') for snapshot in history.snapshots for s in snapshot.services) else 0

if __name__=='__main__':raise SystemExit(main())
