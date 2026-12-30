import argparse
import json
from pathlib import Path
import sys
from . import __version__
from .core import compare_files, format_report, ConfigError

def main(argv=None):
    parser = argparse.ArgumentParser(description="Compare selected local JSON/TOML/INI configs without exposing recognized secrets.")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("old", type=Path, nargs="?")
    parser.add_argument("new", type=Path, nargs="?")
    parser.add_argument("--old-format", choices=("json", "toml", "ini"))
    parser.add_argument("--new-format", choices=("json", "toml", "ini"))
    parser.add_argument("--max-changes", type=int, default=10_000)
    parser.add_argument("--paths-only", action="store_true", help="mask every value preview for additional privacy")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--gui", action="store_true")
    args = parser.parse_args(argv)
    if args.gui:
        try:
            from .gui import run
            import tkinter
            try:
                run(args.old, args.new)
            except tkinter.TclError as error:
                raise RuntimeError(str(error)) from error
        except (RuntimeError, ImportError) as error:
            parser.exit(2, f"GUI unavailable: {error}\n")
        return 0
    if not args.old or not args.new:
        parser.error("select two configuration files or --gui")
    try:
        report = compare_files(args.old, args.new, args.old_format, args.new_format,
                               max_changes=args.max_changes, paths_only=args.paths_only)
    except ConfigError as error:
        parser.exit(2, f"Error: {error}\n")
    print(json.dumps(report.as_dict(), ensure_ascii=True, indent=2) if args.json else format_report(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
