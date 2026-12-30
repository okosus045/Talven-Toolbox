#!/usr/bin/env python3
"""Synthetic design swatches and status indicators, not a medical test."""
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont


def generate(path):
    im=Image.new('RGB',(960,520),'#f3f5f6');d=ImageDraw.Draw(im)
    try:title=ImageFont.truetype('DejaVuSans.ttf',35);font=ImageFont.truetype('DejaVuSans.ttf',23)
    except OSError:title=ImageFont.load_default(size=30);font=ImageFont.load_default(size=20)
    d.text((30,18),'Synthetic design palette',font=title,fill='#243847')
    colors=['#e53935','#43a047','#1e88e5','#f9a825','#9c27b0','#00acc1','#f57c00','#4f5963']
    for i,c in enumerate(colors):
        x=30+i*113;d.rounded_rectangle((x,85,x+100,176),radius=8,fill=c);d.text((x,182),c,font=font,fill='#253947')
    d.text((30,237),'Color-only status',font=title,fill='#243847')
    d.ellipse((35,292,83,340),fill='#e53935');d.ellipse((110,292,158,340),fill='#43a047');d.text((185,300),'Same shape, different color',font=font,fill='#253947')
    d.text((30,365),'Redundant indicators',font=title,fill='#243847')
    d.rounded_rectangle((30,426,236,485),radius=9,fill='#e53935');d.line((50,443,75,469),fill='white',width=5);d.line((75,443,50,469),fill='white',width=5);d.text((88,443),'BLOCKED',font=font,fill='white')
    d.rounded_rectangle((260,426,465,485),radius=9,fill='#43a047');d.line((280,452,292,467,313,442),fill='white',width=5);d.text((325,443),'READY',font=font,fill='white')
    im.save(path)

if __name__=='__main__':generate(Path(__file__).parent/'palette.png')
