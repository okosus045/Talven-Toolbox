from __future__ import annotations
import argparse,sys
from .core import Limits,search,export_new,clean_display
def main(argv=None):
    p=argparse.ArgumentParser(description='Offline bounded literal search')
    sub=p.add_subparsers(dest='command',required=True)
    s=sub.add_parser('search');s.add_argument('folder');s.add_argument('query');s.add_argument('-i','--ignore-case',action='store_true');s.add_argument('--snippets',action='store_true',help='show local text excerpts; may reveal private content');s.add_argument('--max-file-kib',type=int,default=1024);s.add_argument('--max-total-mib',type=int,default=32);s.add_argument('--max-rows',type=int,default=500);s.add_argument('--export',help='new JSON file, metadata only')
    g=sub.add_parser('gui');g.add_argument('--lang',choices=('ru','en'),default='en')
    a=p.parse_args(argv)
    if a.command=='gui':
        from .gui import launch
        return launch(a.lang)
    try:
        r=search(a.folder,a.query,a.ignore_case,a.snippets,Limits(a.max_file_kib*1024,a.max_total_mib*1024*1024,a.max_rows))
        for m in r.results:print(f'{m.path}:{m.line}'+(f'  {m.snippet}' if m.snippet is not None else ''))
        print(f'{len(r.results)} matching lines; {r.scanned} text files; {r.bytes_read} bytes; {r.stop}; skipped={r.skip}',file=sys.stderr)
        if a.export:export_new(r,a.export)
        return 0 if r.stop=='complete' else 1
    except KeyboardInterrupt:return 130
    except OSError:print("Unable to read or save selected local path",file=sys.stderr);return 2
    except ValueError as exc:print(clean_display(str(exc)),file=sys.stderr);return 2
if __name__=='__main__':raise SystemExit(main())
