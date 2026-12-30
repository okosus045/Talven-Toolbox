from __future__ import annotations
import argparse,json,sys
from .core import load_snapshot,compare,public_snapshot,public_comparison,export_new
from .backends import capture
def main(argv=None):
    p=argparse.ArgumentParser(description='Read-only local route table snapshot')
    sub=p.add_subparsers(dest='command',required=True)
    s=sub.add_parser('snapshot');s.add_argument('--export',help='create a new JSON file');s.add_argument('--include-identifiers',action='store_true',help='include local gateway/destination IP addresses and route interface aliases')
    c=sub.add_parser('compare');c.add_argument('before');c.add_argument('after');c.add_argument('--export');c.add_argument('--include-identifiers',action='store_true',help='unredacted comparison (local use only)')
    g=sub.add_parser('gui');g.add_argument('--lang',choices=('ru','en'),default='en')
    a=p.parse_args(argv)
    if a.command=='gui':
        from .gui import launch
        return launch(a.lang)
    try:
        if a.command=='snapshot':
            snap=capture();doc=public_snapshot(snap,identifiers=a.include_identifiers);code=0 if snap.status=='complete' else 1
        else:
            c=compare(load_snapshot(a.before),load_snapshot(a.after));doc=public_comparison(c,identifiers=a.include_identifiers);code=0 if c.comparable else 1
        if a.export:export_new(doc,a.export)
        else:print(json.dumps(doc,ensure_ascii=False,indent=2))
        return code
    except (ValueError,OSError) as exc:print(str(exc),file=sys.stderr);return 2
    except KeyboardInterrupt:return 130
if __name__=='__main__':raise SystemExit(main())
