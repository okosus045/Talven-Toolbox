from __future__ import annotations
import argparse,json,sys
from pathlib import Path
from . import __version__
from .core import capture,compare,load_snapshot,normalize_host,parse_endpoint,resolve_child,save_snapshot
from .labels import snapshot_text,comparison_text


def main(argv=None):
    argv=sys.argv[1:] if argv is None else argv
    if len(argv)==2 and argv[0]=='--_resolve':
        try:resolve_child(normalize_host(argv[1]));return 0
        except ValueError:return 2
    parser=argparse.ArgumentParser(description='Read-only migration evidence; no SSH login or trust changes.')
    parser.add_argument('--version',action='version',version=__version__)
    sub=parser.add_subparsers(dest='command',required=True)
    cap=sub.add_parser('capture',help='observe explicit public endpoints')
    for kind in ('dns','https','ssh'):
        cap.add_argument('--'+kind,action='append',default=[],metavar='ALIAS=HOST[:PORT]',help='explicit '+kind+' endpoint (repeat as needed)')
    cap.add_argument('--output','-o',type=Path,help='save full private snapshot (new file only)')
    cap.add_argument('--timeout',type=float,default=5,help='DNS/probe stage limit in seconds (1–15)')
    cap.add_argument('--json',action='store_true',help='redacted report to stdout')
    cap.add_argument('--show-private',action='store_true',help='show requested target names, addresses and fingerprints locally')
    cap.add_argument('--lang',choices=['en','ru'],default='en')
    cmp=sub.add_parser('compare',help='compare two local snapshots without network access')
    cmp.add_argument('before',type=Path);cmp.add_argument('after',type=Path)
    cmp.add_argument('--json',action='store_true',help='redacted comparison JSON')
    cmp.add_argument('--show-private',action='store_true',help='show local aliases in text')
    cmp.add_argument('--lang',choices=['en','ru'],default='en')
    gui=sub.add_parser('gui',help='native Tk desktop interface');gui.add_argument('--lang',choices=['en','ru'],default='en')
    args=parser.parse_args(argv)
    try:
        if args.command=='gui':
            from .gui import launch
            return launch(args.lang)
        if args.command=='capture':
            if args.json and args.show_private:parser.error('JSON is redacted; use private snapshot output to save full evidence')
            endpoints=[parse_endpoint(kind,value,f'{kind}-{i+1}') for kind in ('dns','https','ssh') for i,value in enumerate(getattr(args,kind))]
            if args.output and args.output.exists():parser.error('Snapshot output already exists; choose a new file')
            snapshot=capture(endpoints,args.timeout)
            if args.output:save_snapshot(args.output,snapshot)
            print(json.dumps(snapshot.redacted(),indent=2) if args.json else snapshot_text(snapshot,args.lang,args.show_private))
        else:
            if args.json and args.show_private:parser.error('Comparison JSON is redacted')
            comparison=compare(load_snapshot(args.before),load_snapshot(args.after))
            print(comparison.to_json() if args.json else comparison_text(comparison,args.lang,args.show_private))
        return 0
    except (ValueError,OSError) as exc:parser.error(str(exc))

if __name__=='__main__':raise SystemExit(main())
