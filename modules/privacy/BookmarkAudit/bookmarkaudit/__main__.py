from __future__ import annotations
import argparse,json,sys
from .core import audit_file,export_new,terminal_text
def main(argv=None):
    p=argparse.ArgumentParser(description='Offline Netscape bookmark export audit')
    sub=p.add_subparsers(dest='command',required=True)
    s=sub.add_parser('audit');s.add_argument('file');s.add_argument('--reveal',action='store_true',help='show private bookmark titles, folders and URLs locally');s.add_argument('--export',help='new redacted aggregate JSON file; never includes titles or URLs')
    g=sub.add_parser('gui');g.add_argument('--lang',choices=('ru','en'),default='en')
    a=p.parse_args(argv)
    if a.command=='gui':
        from .gui import launch
        return launch(a.lang)
    try:
        r=audit_file(a.file);print(json.dumps(r.report(),ensure_ascii=False,indent=2))
        if a.reveal:
            counts=r.duplicate_counts
            for b in r.bookmarks:
                print(f'{terminal_text(b.title)}\t{terminal_text(" / ".join(b.folders))}\t{terminal_text(b.url)}\tduplicates={counts[b.duplicate_key] if b.duplicate_key else 0}\t{",".join(b.hints)}')
        if a.export:export_new(r,a.export)
        return 0 if r.status=='complete' else 1
    except OSError:print("Unable to read or save selected local path",file=sys.stderr);return 2
    except ValueError as exc:print(terminal_text(str(exc)),file=sys.stderr);return 2
    except KeyboardInterrupt:return 130
if __name__=='__main__':raise SystemExit(main())
