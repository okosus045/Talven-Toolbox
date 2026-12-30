import argparse
import json
from pathlib import Path
import sys
from . import __version__
from .core import load, format_report, write_toc, MAX_FILES


def main(argv=None):
    parser = argparse.ArgumentParser(description="Inspect local Markdown heading hierarchy without opening links or editing documents.")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("files", nargs="*", type=Path)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--include-headings", action="store_true", help="explicitly include heading text and anchors in the report")
    parser.add_argument("--toc-output", type=Path, help="explicitly create a new Markdown TOC for one input file")
    parser.add_argument("--gui", action="store_true")
    args = parser.parse_args(argv)
    if args.gui:
        try:
            from .gui import run
            import tkinter
            try:
                run(args.files)
            except tkinter.TclError as error:
                raise RuntimeError(str(error)) from error
        except (RuntimeError, ImportError) as error:
            parser.exit(2, f"GUI unavailable: {error}\n")
        return 0
    if not 1 <= len(args.files) <= MAX_FILES:
        parser.error(f"select 1–{MAX_FILES} Markdown files or --gui")
    if args.toc_output and len(args.files) != 1:
        parser.error("--toc-output requires exactly one input file")
    try:
        outlines = [load(path) for path in args.files]
        if args.toc_output:
            write_toc(outlines[0], args.toc_output)
        if args.json:
            result = [outline.report(args.include_headings) for outline in outlines]
            print(json.dumps(result[0] if len(result) == 1 else result, ensure_ascii=True, indent=2))
        else:
            print("\n\n".join(format_report(outline, args.include_headings) for outline in outlines))
    except (OSError, ValueError, UnicodeError) as error:
        parser.exit(2, f"Error: {error}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
