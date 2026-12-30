import argparse
import json
import sys
from . import __version__
from .core import parse_hex, assess, suggest, palette_matrix, format_report


def main(argv=None):
    parser = argparse.ArgumentParser(description="Calculate WCAG 2.2 text contrast for opaque sRGB colors.")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--gui", action="store_true")
    commands = parser.add_subparsers(dest="action")
    check = commands.add_parser("check", help="compare two colors and suggest alternatives")
    check.add_argument("foreground")
    check.add_argument("background")
    check.add_argument("--target", type=float, default=4.5)
    check.add_argument("--adjust", choices=("foreground", "background"), default="foreground")
    check.add_argument("--json", action="store_true")
    palette = commands.add_parser("palette", help="compare all pairs in a local palette")
    palette.add_argument("colors", nargs="+")
    palette.add_argument("--target", type=float, default=4.5)
    palette.add_argument("--json", action="store_true")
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
        if args.action == "check":
            fg, bg = parse_hex(args.foreground), parse_hex(args.background)
            assessment = assess(fg, bg)
            options = suggest(fg, bg, target=args.target, adjustable=args.adjust)
            print(json.dumps({"assessment": assessment.as_dict(), "suggestions": options.as_dict()}, indent=2)
                  if args.json else format_report(assessment, options))
            return 0
        if args.action == "palette":
            result = palette_matrix([parse_hex(value) for value in args.colors], args.target)
            if args.json:
                print(json.dumps(result, indent=2))
            else:
                print(f"Rows = foreground; columns = background; target {result['target']:g}:1.")
                print("          " + " ".join(f"{color:>11}" for color in result["colors"]))
                for color, row in zip(result["colors"], result["matrix"]):
                    print(f"{color:>8}  " + " ".join(f"{cell['ratio']:7.3f} {'OK' if cell['passes'] else 'NO':>2}" for cell in row))
            return 0
    except ValueError as error:
        parser.exit(2, f"Error: {error}\n")
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
