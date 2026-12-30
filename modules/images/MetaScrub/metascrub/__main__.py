from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
from . import __version__
from .core import audit,render,export_png,save_report

def main(argv=None):
    cmd=argparse.ArgumentParser(description="MetaScrub — local image metadata presence audit")
    cmd.add_argument("--version",action="version",version=__version__)
    cmd.add_argument("image",type=Path);cmd.add_argument("--json",action="store_true")
    cmd.add_argument("--report",type=Path,help="New presence-only JSON report")
    cmd.add_argument("--output-png",type=Path,help="Explicit new metadata-free PNG export")
    cmd.add_argument("--confirm-conversion",action="store_true",help="Confirm format/metadata/color conversion for PNG export")
    args=cmd.parse_args(argv)
    try:
        if args.output_png and not args.confirm_conversion:raise ValueError("PNG export requires --confirm-conversion; review the format/metadata warning")
        for path in (args.report,args.output_png):
            if path and path.exists():raise FileExistsError("Output exists; choose a different file")
        if args.report and args.output_png and args.report.resolve()==args.output_png.resolve():raise ValueError("Report and PNG must be separate files")
        item=audit(args.image)
        if args.output_png:item.report["export"]=export_png(item,args.output_png)
        if args.report:save_report(item.report,args.report)
        print(json.dumps(item.report,ensure_ascii=True,indent=2) if args.json else render(item.report)+(json.dumps(item.report["export"],indent=2)+"\n" if "export" in item.report else ""),end="\n" if args.json else "")
        return 0
    except (OSError,ValueError,RuntimeError) as exc:
        # Pillow exception strings can contain path/decoder values. Do not copy raw metadata.
        print(f"MetaScrub: {exc}" if isinstance(exc,(ValueError,RuntimeError,FileExistsError)) else "MetaScrub: file could not be read or written",file=sys.stderr)
        return 1
if __name__=="__main__":raise SystemExit(main())
