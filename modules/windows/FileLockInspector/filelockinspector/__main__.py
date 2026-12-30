import argparse
import json
from pathlib import Path
import sys
from . import __version__
from .core import inspect, format_report


def main(argv=None):
    parser = argparse.ArgumentParser(description="Inspect selected-file process-use evidence without changing files or processes.")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("file", type=Path, nargs="?")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--seconds", type=float, default=5.0, help="Linux best-effort time budget")
    parser.add_argument("--max-fds", type=int, default=100_000, help="Linux maximum descriptors inspected")
    parser.add_argument("--gui", action="store_true")
    args = parser.parse_args(argv)
    if args.gui:
        try:
            from .gui import run
            import tkinter
            try:
                run(args.file)
            except tkinter.TclError as error:
                raise RuntimeError(str(error)) from error
        except (RuntimeError, ImportError) as error:
            parser.exit(2, f"GUI unavailable: {error}\n")
        return 0
    if args.file is None:
        parser.error("select an existing local file or --gui")
    try:
        result = inspect(args.file, seconds=args.seconds, max_fds=args.max_fds)
    except (OSError, ValueError) as error:
        parser.exit(2, f"Error: {error}\n")
    print(json.dumps(result.as_dict(), ensure_ascii=True, indent=2) if args.json else format_report(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
