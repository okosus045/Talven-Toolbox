import argparse
import json
import sys
from .core import load,audit,save_new,validate

def main():
    p=argparse.ArgumentParser(description="Review a folder against an explicit checklist")
    p.add_argument("--gui",action="store_true");p.add_argument("--checklist");p.add_argument("--folder")
    p.add_argument("--check-manual",type=int,action="append",default=[],help="Explicitly check manual item (1-based)")
    p.add_argument("--uncheck-manual",type=int,action="append",default=[])
    p.add_argument("--report");p.add_argument("--save-checklist")
    args=p.parse_args()
    if args.gui:
        from .gui import run
        run();return 0
    if not args.checklist or not args.folder:p.error("Provide --checklist and --folder")
    try:
        data=load(args.checklist)
        for group,value in ((args.check_manual,True),(args.uncheck_manual,False)):
            for i in group:
                if not 1<=i<=len(data["manual"]):raise ValueError("Manual item index out of range")
                data["manual"][i-1]["checked"]=value
        report=audit(args.folder,data)
        if args.report:save_new(args.report,report)
        if args.save_checklist:save_new(args.save_checklist,validate(data))
        print(json.dumps(report,ensure_ascii=True,indent=2))
    except ValueError as exc:
        print(str(exc),file=sys.stderr);return 2
    return 0
if __name__=="__main__":raise SystemExit(main())
