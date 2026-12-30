#!/usr/bin/env python3
"""Synthetic photo-like geometric scenes. No real photos or external assets."""
from pathlib import Path
from PIL import Image,ImageDraw


def generate(root):
    root=Path(root);root.mkdir(exist_ok=True,parents=True)
    styles=[((800,480),'#9bc7db','#bc945c','#41785f'),((420,660),'#d0aabb','#aa665b','#654d75'),((620,620),'#a6c2b0','#d3ac69','#507b82'),((900,460),'#809dbf','#edcf96','#64768a'),((480,720),'#b2d8d1','#b18565','#335c60'),((720,520),'#b9c9e8','#c07d54','#655d8b')]
    for i,(size,sky,sun,land) in enumerate(styles,1):
        w,h=size;im=Image.new('RGB',size,sky);d=ImageDraw.Draw(im)
        d.ellipse((w*.63,h*.11,w*.82,h*.11+w*.19),fill=sun)
        d.polygon([(0,h*.72),(w*.23,h*.19),(w*.55,h*.78),(w*.79,h*.36),(w,h*.64),(w,h),(0,h)],fill=land)
        d.polygon([(0,h*.88),(w*.5,h*.65),(w,h*.9),(w,h),(0,h)],fill='#243847')
        im.save(root/f'photo-{i:02}.png')

if __name__=='__main__':generate(Path(__file__).parent/'photos')
