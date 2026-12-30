from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
from . import __version__
from .core import open_image,harvest,render,save_new

def main(argv=None):
    cmd=argparse.ArgumentParser(description="PaletteHarvest — local image palette extraction")
    cmd.add_argument("--version",action="version",version=__version__)
    cmd.add_argument("image",type=Path);cmd.add_argument("--colors",type=int,default=8)
    cmd.add_argument("--alpha-min",type=int,default=1);cmd.add_argument("--json",action="store_true")
    cmd.add_argument("--output",type=Path,help="New palette .json/.svg/.ase file")
    args=cmd.parse_args(argv)
    try:
        if args.output and args.output.exists():raise FileExistsError("Output exists; choose a different file")
        palette=harvest(open_image(args.image),args.colors,args.alpha_min)
        if args.output:save_new(palette,args.output)
        print(json.dumps(palette.obj(),ensure_ascii=True,indent=2) if args.json else render(palette),end="\n" if args.json else "")
        return 0
    except (OSError,ValueError,RuntimeError) as exc:
        print(f"PaletteHarvest: {exc}",file=sys.stderr);return 1
if __name__=="__main__":raise SystemExit(main())
