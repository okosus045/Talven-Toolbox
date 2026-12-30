import argparse
import json
from pathlib import Path
import sys
from . import __version__
from .core import audit, format_report


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check names and paths in a delivery folder without changing or reading file contents.")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("root", nargs="?", type=Path)
    parser.add_argument("--prefix-length", type=int, default=12, help="destination prefix UTF-16 units including trailing separator")
    parser.add_argument("--max-entries", type=int, default=100_000)
    parser.add_argument("--max-depth", type=int, default=64)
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
        parser.error("select an existing delivery folder or --gui")
    try:
        report = audit(args.root, prefix_units=args.prefix_length, max_entries=args.max_entries, max_depth=args.max_depth)
    except (OSError, ValueError) as error:
        parser.exit(2, f"Error: {error}\n")
    print(json.dumps(report.as_dict(), ensure_ascii=True, indent=2) if args.json else format_report(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
