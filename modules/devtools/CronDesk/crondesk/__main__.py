from __future__ import annotations
import argparse,json
from pathlib import Path
from . import __version__
from .core import Cancelled,export_new,find_next,load_zone,parse_cron,parse_start
from .labels import describe,result_text


def main(argv=None):
    parser=argparse.ArgumentParser(description='Offline five-field cron arithmetic; no tasks scheduled or executed.')
    parser.add_argument('--version',action='version',version=__version__)
    sub=parser.add_subparsers(dest='command',required=True)
    explain=sub.add_parser('explain',help='parse and describe exactly five cron fields');explain.add_argument('expression');explain.add_argument('--lang',choices=['en','ru'],default='en');explain.add_argument('--json',action='store_true')
    next_cmd=sub.add_parser('next',help='calculate exact local wall-minute instants');next_cmd.add_argument('expression');next_cmd.add_argument('--tz',required=True,help='explicit IANA timezone, e.g. Europe/Berlin');next_cmd.add_argument('--start',required=True,help='ISO start date/time with offset or local time');next_cmd.add_argument('--fold',type=int,choices=[0,1],help='earlier/later repeated local start time (when ambiguous)');next_cmd.add_argument('--count',type=int,default=10);next_cmd.add_argument('--horizon-days',type=int,default=366);next_cmd.add_argument('--inclusive',action='store_true',help='include start instant if exactly matching');next_cmd.add_argument('--json',action='store_true');next_cmd.add_argument('--output',type=Path,help='write new JSON report only');next_cmd.add_argument('--lang',choices=['en','ru'],default='en')
    gui=sub.add_parser('gui',help='native Tk display');gui.add_argument('--lang',choices=['en','ru'],default='en')
    args=parser.parse_args(argv)
    try:
        if args.command=='gui':
            from .gui import launch
            return launch(args.lang)
        cron=parse_cron(args.expression)
        if args.command=='explain':print(json.dumps(cron.data(),indent=2) if args.json else describe(cron,args.lang));return 0
        zone=load_zone(args.tz);start=parse_start(args.start,zone,args.fold);result=find_next(cron,zone,start,args.count,args.horizon_days,args.inclusive)
        if args.output:export_new(args.output,result)
        else:print(result.to_json() if args.json else result_text(result,args.lang))
        return 0 if not result.search_exhausted else 1
    except (ValueError,OSError) as exc:parser.error(str(exc))
    except (KeyboardInterrupt,Cancelled):return 130

if __name__=='__main__':raise SystemExit(main())
