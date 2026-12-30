import argparse
import json
import sys
from .core import analyze,read_log
def main():
    parser=argparse.ArgumentParser(description="Review local Minecraft crash reports")
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--gui",action="store_true"); mode.add_argument("--file")
    parser.add_argument("--json",action="store_true")
    args=parser.parse_args()
    if args.gui:
        from .gui import run
        run(); return 0
    try: result=analyze(read_log(args.file))
    except ValueError as exc:
        print(str(exc),file=sys.stderr); return 2
    if args.json: print(json.dumps(result,ensure_ascii=True,indent=2))
    else:
        print(f"{result['findings_count']} markers | {result['line_count']} lines | {result['omitted_findings']} omitted")
        for r in result["findings"]: print(f"Line {r['line']} | {r['category']} | {r['context']}\n  {r['next_step']}")
        print(result["notice"])
    return 0
if __name__=="__main__": raise SystemExit(main())
