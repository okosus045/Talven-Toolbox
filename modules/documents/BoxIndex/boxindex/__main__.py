import argparse,json,sys
from .core import empty, read, save, updated, search, labels

def main(argv=None):
    p=argparse.ArgumentParser(description="Local versioned box inventory")
    sub=p.add_subparsers(dest="cmd")
    sub.add_parser("gui")
    a=sub.add_parser("new");a.add_argument("output")
    a=sub.add_parser("add-box");a.add_argument("input");a.add_argument("output");a.add_argument("box")
    a=sub.add_parser("item");a.add_argument("input");a.add_argument("output");a.add_argument("id");a.add_argument("name");a.add_argument("qty",type=int);a.add_argument("category");a.add_argument("box")
    a=sub.add_parser("search");a.add_argument("input");a.add_argument("query",nargs="?",default="")
    a=sub.add_parser("labels");a.add_argument("input");a.add_argument("output")
    args=p.parse_args(argv)
    try:
        if args.cmd in (None,"gui"):
            from .gui import launch
            launch()
        elif args.cmd=="new":save(args.output,empty())
        elif args.cmd=="add-box":save(args.output,updated(read(args.input),box=args.box))
        elif args.cmd=="item":save(args.output,updated(read(args.input),item={k:getattr(args,k) for k in ("id","name","qty","category","box")}))
        elif args.cmd=="search":print(json.dumps(search(read(args.input),args.query),ensure_ascii=False,indent=2))
        elif args.cmd=="labels":labels(args.output,read(args.input))
    except (ValueError,OSError) as exc:p.error(str(exc))
    return 0
if __name__=="__main__":sys.exit(main())
