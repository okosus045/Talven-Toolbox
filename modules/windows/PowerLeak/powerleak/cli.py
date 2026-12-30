import argparse
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET
from .core import snapshot,evidence,parse_battery_report,compare,read_snapshot,write_json


def value(v,suffix=""):
    return "unknown" if v is None else (f"{v:.2f}{suffix}" if isinstance(v,(int,float)) else str(v))


def battery_line(doc):
    return f"Battery: {value(doc['percent'],'%')} | AC: {'unknown' if doc['plugged'] is None else ('connected' if doc['plugged'] else 'disconnected')} | health: {value(doc.get('health_percent'),'%')}"


def interval_line(doc):
    return (f"{doc['elapsed_hours']:.2f}h | net drop {value(doc['net_drop_percentage_points'],' pp')} | "
            f"{value(doc['net_drop_pp_per_hour'],' pp/h')}\n"
            f"Energy net drop: {value(doc['net_energy_drop_mwh'],' mWh')}\n"
            "Continuous sleep NOT verified. Cause unknown; endpoints cannot identify a writer or program.")


def main(argv=None):
    p=argparse.ArgumentParser(description="Local battery and sleep diagnostics; read-only.")
    sub=p.add_subparsers(dest="cmd",required=True)
    sub.add_parser("gui")
    a=sub.add_parser("snapshot",help="save battery endpoint observation"); a.add_argument("--output",type=Path)
    b=sub.add_parser("compare",help="compare two endpoint snapshots");b.add_argument("before",type=Path);b.add_argument("after",type=Path);b.add_argument("--output",type=Path)
    c=sub.add_parser("evidence",help="read OS wake and sleep indications");c.add_argument("--output",type=Path)
    d=sub.add_parser("import-report",help="read existing Windows batteryreport XML capacity fields");d.add_argument("xml",type=Path);d.add_argument("--output",type=Path)
    args=p.parse_args(argv)
    try:
        if args.cmd=="gui":
            from .gui import launch
            return launch()
        if args.cmd=="snapshot":
            doc=snapshot();print(battery_line(doc))
            if doc["errors"]:print("Observations: "+"; ".join(doc["errors"]))
        elif args.cmd=="compare":
            doc=compare(read_snapshot(args.before),read_snapshot(args.after));print(interval_line(doc))
        elif args.cmd=="evidence":
            doc=evidence()
            for name,check in doc["checks"].items():
                print(f"\n{name} ({'reported' if check.get('ok') else 'unavailable/error'}):\n{check.get('output') or check.get('error','')}")
            print("\nCause unknown: OS clues only.")
        else:
            doc=parse_battery_report(args.xml)
            print(json.dumps(doc,ensure_ascii=False,indent=2))
        if args.output:write_json(doc,args.output)
        return 0
    except (OSError,ValueError,KeyError,TypeError,ET.ParseError) as exc:
        print("PowerLeak: "+str(exc),file=sys.stderr);return 2
    except KeyboardInterrupt:return 130
