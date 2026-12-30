import argparse
import json
from pathlib import Path
import sys
from . import __version__
from .core import inventory, format_report


def main(argv=None):
    parser = argparse.ArgumentParser(description="Inventory known cache/build folder candidates without removing anything.")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("root", nargs="?", type=Path, help="existing project/workspace directory")
    parser.add_argument("--max-entries", type=int, default=200_000)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--gui", action="store_true")
    args = parser.parse_args(argv)
    if args.gui:
        try:
            from .gui import run
            import tkinter
            try:
                run(args.root)
            except tkinter.TclError as error:
                raise RuntimeError(str(error)) from error
        except (RuntimeError, ImportError) as error:
            parser.exit(2, f"GUI unavailable: {error}\n")
        return 0
    if args.root is None:
        parser.error("choose a root or --gui")
    try:
        report = inventory(args.root, max_entries=args.max_entries)
    except (OSError, ValueError) as error:
        parser.exit(2, f"Error: {error}\n")
    print(json.dumps(report.as_dict(), ensure_ascii=True, indent=2) if args.json else format_report(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
