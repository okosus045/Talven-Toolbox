import argparse
import json
from pathlib import Path
import sys
from . import __version__
from .core import capture, compare, load_snapshot, format_snapshot, format_comparison


def save_snapshot(snapshot, path):
    with Path(path).open("x", encoding="utf-8") as output:
        json.dump(snapshot.as_dict(), output, ensure_ascii=False, indent=2)
        output.write("\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Read-only USB connection evidence and snapshot comparisons.")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--gui", action="store_true")
    subparsers = parser.add_subparsers(dest="action")
    scan = subparsers.add_parser("scan", help="capture present USB metadata")
    scan.add_argument("--json", action="store_true")
    scan.add_argument("--save", type=Path, help="write a new snapshot file, without overwriting")
    diff = subparsers.add_parser("compare", help="compare two saved snapshots")
    diff.add_argument("before", type=Path)
    diff.add_argument("after", type=Path)
    diff.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.gui:
        try:
            from .gui import run
            import tkinter
            try:
                run()
            except tkinter.TclError as error:
                raise RuntimeError(str(error)) from error
        except (RuntimeError, ImportError) as error:
            parser.exit(2, f"GUI unavailable: {error}\n")
        return 0
    try:
        if args.action == "scan":
            snapshot = capture()
            if args.save:
                save_snapshot(snapshot, args.save)
            print(json.dumps(snapshot.as_dict(), ensure_ascii=True, indent=2) if args.json else format_snapshot(snapshot))
            return 0
        if args.action == "compare":
            result = compare(load_snapshot(args.before), load_snapshot(args.after))
            print(json.dumps(result.as_dict(), ensure_ascii=True, indent=2) if args.json else format_comparison(result))
            return 0
    except (OSError, ValueError, UnicodeError) as error:
        parser.exit(2, f"Error: {error}\n")
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
