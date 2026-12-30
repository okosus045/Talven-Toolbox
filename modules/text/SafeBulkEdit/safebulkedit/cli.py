import argparse,json,sys
from .core import preview,counts,local_diff,export
def main(argv=None):
    p=argparse.ArgumentParser(description="Preview literal replacements in explicit local UTF-8 files")
    p.add_argument("--version",action="version",version="SafeBulkEdit 0.1.0")
    sub=p.add_subparsers(dest="action")
    for mode in ("preview","export"):
        s=sub.add_parser(mode);s.add_argument("files",nargs="+");s.add_argument("--find",required=True);s.add_argument("--replace",required=True)
        if mode=="preview":s.add_argument("--diff",type=int,help="Explicit local source-text diff, by file number")
        else:s.add_argument("--directory",required=True);s.add_argument("--confirm-export",required=True,action="store_true")
    a=p.parse_args(argv)
    try:
        if not a.action:
            from .gui import launch
            launch();return 0
        edits=preview(a.files,a.find,a.replace)
        if a.action=="export":r=export(edits,a.directory)
        else:
            r=counts(edits)
            if a.diff is not None:
                if not 1<=a.diff<=len(edits):raise ValueError("Invalid diff file number")
                r["local_diff"]=local_diff(edits[a.diff-1])
        print(json.dumps(r,indent=2));return 0
    except (ValueError,OSError) as exc:print(f"SafeBulkEdit: {exc}",file=sys.stderr);return 2
