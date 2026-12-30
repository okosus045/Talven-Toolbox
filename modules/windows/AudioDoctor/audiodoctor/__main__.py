from __future__ import annotations

import argparse
from . import __version__
from .core import diagnose
from .labels import local_report,TONE
from .tone import play_test_tone


def main(argv=None):
    parser=argparse.ArgumentParser(description='Read-only audio endpoint diagnosis. No microphone recording or settings changes.')
    parser.add_argument('--gui',action='store_true',help='show native window')
    parser.add_argument('--lang',choices=['en','ru'],default='en')
    parser.add_argument('--json',action='store_true',help='print redacted JSON')
    parser.add_argument('--show-device-names',action='store_true',help='include local device labels (review before sharing)')
    parser.add_argument('--tone',action='store_true',help='play gentle diagnostic tone on default output; no microphone capture')
    parser.add_argument('--version',action='version',version=__version__)
    args=parser.parse_args(argv)
    if args.gui:
        if args.tone or args.json or args.show_device_names:parser.error('GUI cannot be combined with CLI flags')
        from .gui import launch
        return launch(args.lang)
    if args.tone:
        if args.json or args.show_device_names:parser.error('Tone cannot be combined with inventory flags')
        result=play_test_tone();print(TONE[result][args.lang=='ru']);return 0 if result=='playback_command_completed' else 1
    result=diagnose()
    print(result.to_json(redacted=not args.show_device_names) if args.json else local_report(result,args.lang,args.show_device_names))
    return 0 if result.inventory.complete else 1

if __name__=='__main__':raise SystemExit(main())
