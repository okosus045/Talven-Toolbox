from __future__ import annotations
import argparse,threading
from pathlib import Path
from . import __version__
from .backends import BackendUnavailable,get_backend,valid_name,safe_label
from .core import import_csv,monitor,validate_session
from .labels import format_report,status_text


def main(argv=None):
    parser=argparse.ArgumentParser(description='Read-only local interface byte counters; no packets, addresses or process monitoring.')
    parser.add_argument('--version',action='version',version=__version__)
    sub=parser.add_subparsers(dest='command',required=True)
    listing=sub.add_parser('list',help='show local interface labels for selection');listing.add_argument('--backend',choices=['auto','sysfs','windows','psutil'],default='auto')
    live=sub.add_parser('monitor',help='sample one explicitly selected local interface');live.add_argument('interface');live.add_argument('--backend',choices=['auto','sysfs','windows','psutil'],default='auto');live.add_argument('--samples',type=int,default=12);live.add_argument('--interval',type=float,default=5);live.add_argument('--json',action='store_true');live.add_argument('--lang',choices=['en','ru'],default='en')
    manual=sub.add_parser('analyze',help='analyze manual CSV samples offline');manual.add_argument('file',type=Path);manual.add_argument('--counter-bits',type=int,choices=[32,64]);manual.add_argument('--json',action='store_true');manual.add_argument('--lang',choices=['en','ru'],default='en')
    gui=sub.add_parser('gui',help='native Tk display');gui.add_argument('--lang',choices=['en','ru'],default='en')
    args=parser.parse_args(argv)
    try:
        if args.command=='gui':
            from .gui import launch
            return launch(args.lang)
        if args.command=='list':
            backend=get_backend(args.backend)
            for name in backend.interfaces():print(safe_label(name))
            return 0
        if args.command=='analyze':session=import_csv(args.file,args.counter_bits)
        else:
            if not valid_name(args.interface):parser.error('Invalid exact interface name')
            validate_session(args.interval,args.samples);backend=get_backend(args.backend)
            if args.interface not in backend.interfaces():parser.error('Choose an exact interface from list')
            stop=threading.Event()
            def display(sample):
                if not args.json:print(f'{sample.seconds:.3f}s | {status_text(sample.counter.status,args.lang)}',flush=True)
            try:session=monitor(backend,args.interface,args.interval,args.samples,stop,display)
            except KeyboardInterrupt:stop.set();return 130
        print(session.to_json() if args.json else format_report(session,args.lang))
        return 0 if session.samples and all(s.counter.status=='ok' for s in session.samples) else 1
    except (BackendUnavailable,ValueError,OSError) as exc:parser.error(str(exc))

if __name__=='__main__':raise SystemExit(main())
