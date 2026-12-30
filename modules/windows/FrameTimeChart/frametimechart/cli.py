import argparse,json,sys
from .core import load,analyze,compare,write_report

def main(argv=None):
    p=argparse.ArgumentParser(description="Review local frame-time CSV logs without launching games")
    p.add_argument("--version",action="version",version="FrameTimeChart 0.1.0")
    sub=p.add_subparsers(dest="action")
    ls=sub.add_parser("list");ls.add_argument("csv")
    for mode in ("analyze","compare"):
        s=sub.add_parser(mode);s.add_argument("csv")
        if mode=="compare":s.add_argument("other");s.add_argument("--other-frame",type=int);s.add_argument("--other-time",type=int)
        s.add_argument("--frame",type=int,required=True);s.add_argument("--time",type=int);s.add_argument("--unit",choices=("ms","us","s"),default="ms")
        s.add_argument("--time-unit",choices=("ms","us","s"),default="s");s.add_argument("--spike",type=float,default=50.);s.add_argument("--export")
    a=p.parse_args(argv)
    try:
        if not a.action:
            from .gui import launch
            launch();return 0
        log=load(a.csv)
        if a.action=="list":print(json.dumps([{"column":i,"label":x} for i,x in enumerate(log.columns,1)],indent=2));return 0
        result=analyze(log,a.frame,a.time,a.unit,a.time_unit,a.spike)
        if a.action=="compare":
            b=analyze(load(a.other),a.other_frame if a.other_frame is not None else a.frame,a.other_time if a.other_time is not None else a.time,a.unit,a.time_unit,a.spike)
            result=compare(result,b)
        if a.export:write_report(a.export,result)
        print(json.dumps(result,indent=2,allow_nan=False));return 0
    except (ValueError,OSError) as exc:print(f"FrameTimeChart: {exc}",file=sys.stderr);return 2
