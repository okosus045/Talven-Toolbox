import argparse
import json
from pathlib import Path
import sys
from . import __version__
from .core import preview, convert, read_local, write_new, suggest, MAX_BYTES


def main(argv=None):
    parser = argparse.ArgumentParser(description="Preview or convert explicit EN/RU wrong-layout text locally.")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--gui", action="store_true")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--text", help="explicit input text")
    source.add_argument("--file", type=Path, help="read a UTF-8 text file")
    source.add_argument("--stdin", action="store_true", help="explicitly read UTF-8 stdin")
    parser.add_argument("--direction", choices=("both", "en-ru", "ru-en"), default="both")
    parser.add_argument("--suggest", action="store_true", help="show an uncertain limited-vocabulary hint")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--output", type=Path, help="explicitly save converted text to a new UTF-8 file; choose one direction")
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
    if args.text is None and args.file is None and not args.stdin:
        parser.error("choose --text, --file, --stdin or --gui")
    if args.output and (args.direction == "both" or args.json):
        parser.error("--output requires one direction and cannot be combined with --json")
    try:
        if args.text is not None:
            text = args.text
        elif args.file is not None:
            text = read_local(args.file)
        else:
            raw = sys.stdin.buffer.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise ValueError("Input exceeds the 1 MiB byte limit.")
            text = raw.decode("utf-8-sig")
        if args.direction == "both":
            result = preview(text, args.suggest)
            if args.json:
                print(json.dumps(result.as_dict(), ensure_ascii=True, indent=2))
            else:
                rendered = "EN → RU\n" + result.en_ru + "\n\nRU → EN\n" + result.ru_en + "\n"
                if result.hint:
                    rendered += "\n" + result.hint.message + "\n"
                sys.stdout.buffer.write(rendered.encode("utf-8"))
        else:
            converted = convert(text, args.direction)
            hint = suggest(text) if args.suggest else None
            if args.output:
                write_new(args.output, converted)
                print("Converted UTF-8 text saved to a new file.")
                if hint:
                    sys.stderr.buffer.write((hint.message + "\n").encode("utf-8"))
            elif args.json:
                from dataclasses import asdict
                print(json.dumps({"direction": args.direction, "result": converted, "hint": asdict(hint) if hint else None},
                                 ensure_ascii=True, indent=2))
            else:
                # Single-direction mode is a byte-friendly UTF-8 stream: no extra newline.
                sys.stdout.buffer.write(converted.encode("utf-8"))
                if hint:
                    sys.stderr.buffer.write((hint.message + "\n").encode("utf-8"))
    except (OSError, ValueError, UnicodeError) as error:
        parser.exit(2, f"Error: {error}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
