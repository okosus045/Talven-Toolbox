import argparse
from pathlib import Path
import sys
from .core import prepare,read_pdf,preview_text,export,PDFError,Cancelled

def main(argv=None):
    p=argparse.ArgumentParser(description="Arrange trusted static local PDF pages by number only.")
    sub=p.add_subparsers(dest="cmd",required=True)
    sub.add_parser("gui")
    q=sub.add_parser("inspect");q.add_argument("pdf",type=Path)
    for mode in ("preview","merge"):
        q=sub.add_parser(mode);q.add_argument("--part",nargs=2,action="append",required=True,metavar=("PDF","PAGES"))
        if mode=="merge":
            q.add_argument("--output",type=Path,required=True);q.add_argument("--apply",action="store_true")
    args=p.parse_args(argv)
    if args.cmd=="gui":
        from .gui import launch
        return launch()
    try:
        if args.cmd=="inspect":
            reader,size=read_pdf(args.pdf);print(f"{len(reader.pages)} pages; {size} bytes. Static structure checks passed.")
            return 0
        plan=prepare(args.part);print(preview_text(plan),flush=True)
        if args.cmd=="merge":
            if not args.apply:
                print("Preview only; pass --apply after reviewing page order.",file=sys.stderr);return 2
            pages=export(plan,args.output);print(f"Verified new PDF with {pages} pages. Inputs untouched.")
        return 0
    except (OSError,ValueError,TypeError,PDFError,Cancelled) as exc:
        # Avoid echoing PDF content. Core parser emits generic structure errors.
        print("PaperArrange: "+str(exc),file=sys.stderr);return 2
    except KeyboardInterrupt:return 130
