import argparse
import json
from pathlib import Path
import sys
from . import __version__
from .core import make_qr, validate_url, contact_payload, write_new, terminal_preview


def main(argv=None):
    parser = argparse.ArgumentParser(description="Generate QR codes from explicitly supplied public payloads locally.")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--gui", action="store_true")
    commands = parser.add_subparsers(dest="mode")
    text = commands.add_parser("text", help="public text")
    text.add_argument("payload")
    url = commands.add_parser("url", help="public HTTP/HTTPS URL")
    url.add_argument("payload")
    contact = commands.add_parser("contact", help="public contact (vCard)")
    contact.add_argument("--name", required=True)
    contact.add_argument("--phone", default="")
    contact.add_argument("--email", default="")
    contact.add_argument("--organization", default="")
    contact.add_argument("--website", default="")
    for command in (text, url, contact):
        command.add_argument("--error", choices=["L","M","Q","H"], default="M")
        command.add_argument("--quiet-zone", type=int, default=4)
        command.add_argument("--scale", type=int, default=8)
        command.add_argument("--backend", choices=["auto","qrcode","reportlab","libqrencode"], default="auto")
        command.add_argument("--output", type=Path, help="new .png or .svg file")
        command.add_argument("--preview", action="store_true", help="terminal matrix for visual inspection")
        command.add_argument("--json", action="store_true", help="metadata JSON (not raw payload)")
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
    if not args.mode:
        parser.print_help()
        return 0
    if args.json and args.preview:
        parser.error("--json and --preview cannot be combined")
    try:
        if args.mode == "text":
            payload = args.payload
        elif args.mode == "url":
            payload = validate_url(args.payload)
        else:
            payload = contact_payload(args.name, args.phone, args.email, args.organization, args.website)
        qr = make_qr(payload, args.error, args.quiet_zone, args.scale, args.backend)
        if args.output:
            write_new(qr, args.output)
        if args.json:
            print(json.dumps(qr.metadata(), indent=2))
        else:
            print(f"{qr.backend}: QR version {qr.version} · {qr.modules} modules + {qr.quiet_zone} module quiet zone · ECC {qr.error_correction}")
            print(f"Output size: {qr.size_px} × {qr.size_px} px · UTF-8 payload: {qr.payload_bytes} bytes")
            if args.preview:
                sys.stdout.flush()
                sys.stdout.buffer.write((terminal_preview(qr) + "\n").encode("utf-8"))
            if args.output:
                print("QR image saved to a new file.")
    except ValueError as error:
        parser.exit(2, f"Error: {error}\n")
    except (OSError, UnicodeError):
        parser.exit(2, "Error: could not create the requested new output file.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
