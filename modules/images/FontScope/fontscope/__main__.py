import argparse
import json
from pathlib import Path
import sys
from . import __version__
from .core import scan, format_report, open_regular


def main(argv=None):
    parser = argparse.ArgumentParser(description="Inspect local font metadata, sample coverage and exact-file duplicates.")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("paths", type=Path, nargs="*")
    parser.add_argument("--sample", default="Hello Мир")
    parser.add_argument("--sample-file", type=Path, help="read a UTF-8 sample from an explicitly chosen small text file")
    parser.add_argument("--fonttools", action="store_true", help="optional fontTools variable-axis enrichment")
    parser.add_argument("--max-entries", type=int, default=30_000)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--gui", action="store_true")
    args = parser.parse_args(argv)
    if args.gui:
        try:
            from .gui import run
            import tkinter
            try:
                run(args.paths, args.sample)
            except tkinter.TclError as error:
                raise RuntimeError(str(error)) from error
        except (RuntimeError, ImportError) as error:
            parser.exit(2, f"GUI unavailable: {error}\n")
        return 0
    if not args.paths:
        parser.error("select font files/directories or --gui")
    try:
        sample = args.sample
        if args.sample_file:
            with open_regular(args.sample_file) as stream:
                raw = stream.read(16388)
            if len(raw) >= 16388:
                raise ValueError("Sample file exceeds size limit.")
            sample = raw.decode("utf-8-sig")
        report = scan(args.paths, sample, max_entries=args.max_entries, use_fonttools=args.fonttools)
    except (OSError, ValueError, UnicodeError) as error:
        parser.exit(2, f"Error: {error}\n")
    print(json.dumps(report.as_dict(), ensure_ascii=True, indent=2) if args.json else format_report(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
