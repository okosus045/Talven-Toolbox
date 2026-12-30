import argparse
from pathlib import Path
import sys
from .core import audit,describe,redacted,write_report,Cancelled

def main(argv=None):
    p=argparse.ArgumentParser(description="Local Markdown/HTML relative-link and anchor audit; no network.")
    sub=p.add_subparsers(dest="cmd",required=True)
    sub.add_parser("gui")
    q=sub.add_parser("check");q.add_argument("folder",type=Path);q.add_argument("--site-root-links",action="store_true")
    q.add_argument("--redacted",action="store_true");q.add_argument("--output",type=Path)
    args=p.parse_args(argv)
    if args.cmd=="gui":
        from .gui import launch
        return launch()
    try:
        report=audit(args.folder,site_root=args.site_root_links)
        if args.redacted:report=redacted(report)
        print(describe(report))
        if args.output:write_report(report,args.output)
        return 1 if any(x["level"]=="error" for x in report["records"]) else 0
    except (OSError,ValueError,Cancelled) as exc:
        print("LinkAudit: "+str(exc),file=sys.stderr);return 2
    except KeyboardInterrupt:return 130
