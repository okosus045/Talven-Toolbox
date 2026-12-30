from __future__ import annotations
import argparse,threading
from . import __version__
from .core import monitor,validate_monitor
from .labels import snapshot_text


def main(argv=None):
    parser=argparse.ArgumentParser(description='Local read-only Wi-Fi status; no network scans, profiles or configuration changes.')
    parser.add_argument('--samples',type=int,default=1,help='number of status samples 1–240; default 1')
    parser.add_argument('--interval',type=float,default=5,help='seconds after each completed sample 5–3600')
    parser.add_argument('--json',action='store_true',help='redacted JSON history and changes; identifiers never exported')
    parser.add_argument('--show-identifiers',action='store_true',help='show local interface/SSID/BSSID in text only')
    parser.add_argument('--lang',choices=['en','ru'],default='en')
    parser.add_argument('--gui',action='store_true',help='native Tk display')
    parser.add_argument('--version',action='version',version=__version__)
    args=parser.parse_args(argv)
    if args.gui:
        from .gui import launch
        return launch(args.lang)
    if args.json and args.show_identifiers:parser.error('JSON export is always redacted; show identifiers in local text only')
    try:validate_monitor(args.interval,args.samples)
    except ValueError as exc:parser.error(str(exc))
    stop=threading.Event()
    def display(snapshot):
        if not args.json:print(snapshot_text(snapshot,args.lang,args.show_identifiers),flush=True)
    try:history=monitor(args.interval,args.samples,stop,display)
    except KeyboardInterrupt:stop.set();return 130
    if args.json:print(history.to_json())
    return 0 if history.snapshots and all(s.status in ('ok','no_managed_adapters') for s in history.snapshots) else 1

if __name__=='__main__':raise SystemExit(main())
