import argparse,json,sys
from .core import load,analyze,write_report

def main(argv=None):
    p=argparse.ArgumentParser(description="Review temperature sensor CSV logs offline")
    p.add_argument("--version",action="version",version="ThermalDiary 0.1.0")
    sub=p.add_subparsers(dest="action")
    for mode in ("list","analyze"):
        s=sub.add_parser(mode);s.add_argument("csv");s.add_argument("--date-order",choices=("auto","dmy","mdy"),default="auto")
        if mode=="analyze":
            s.add_argument("--columns",required=True,nargs="+",type=int)
            s.add_argument("--threshold",type=float,default=80);s.add_argument("--max-gap",type=float,default=10)
            s.add_argument("--unit",choices=("C","F"),default="C");s.add_argument("--export")
    a=p.parse_args(argv)
    try:
        if not a.action:
            from .gui import launch
            launch();return 0
        log=load(a.csv,a.date_order)
        if a.action=="list":
            print(json.dumps([{"column":i,"label":name} for i,name in enumerate(log.columns,1)],ensure_ascii=True,indent=2));return 0
        report=analyze(log,a.columns,a.threshold,a.max_gap,a.unit)
        if a.export:write_report(a.export,report)
        print(json.dumps(report,indent=2));return 0
    except (ValueError,OSError) as exc:
        print(f"ThermalDiary: {exc}",file=sys.stderr);return 2
