import argparse
import json
from pathlib import Path
import sys
from . import __version__
from .core import diagnose, copy_corrected, format_report


def main(argv=None):
    parser = argparse.ArgumentParser(description="Diagnose file type and bounded structural evidence without executing it.")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("file", type=Path, nargs="?")
    parser.add_argument("--gui", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--copy", type=Path, metavar="DEST", help="explicitly write an extension-corrected byte-identical copy; never overwrite")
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
        parser.error("choose a file or --gui")
    try:
        result = copy_corrected(args.file, args.copy) if args.copy else diagnose(args.file)
    except (OSError, ValueError) as error:
        parser.exit(2, f"Error: {error}\n")
    print(json.dumps(result.as_dict(), indent=2, ensure_ascii=True) if args.json else format_report(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
