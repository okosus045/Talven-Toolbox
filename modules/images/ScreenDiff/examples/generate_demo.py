#!/usr/bin/env python3
"""Synthetic UI screenshot pair; no real interface capture or personal data."""
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont


def generate(root):
    root=Path(root);root.mkdir(exist_ok=True,parents=True)
    def make(changed):
        im=Image.new('RGB',(960,570),'#18242d');d=ImageDraw.Draw(im)
        try:big=ImageFont.truetype('DejaVuSans.ttf',32);small=ImageFont.truetype('DejaVuSans.ttf',22)
        except OSError:big=ImageFont.load_default(size=30);small=ImageFont.load_default(size=20)
        d.rectangle((0,0,960,78),fill='#243744')
        d.text((25,18),'Example interface',font=big,fill='#eef2f4')
        d.rounded_rectangle((24,105,935,540),radius=14,fill='#26343e')
        d.text((50,132),'Notifications',font=big,fill='#e8f0f3')
        d.text((50,191),'Local alerts',font=small,fill='#cbd7dc')
        d.rounded_rectangle((730,180,838,225),radius=20,fill='#418d72' if changed else '#51616b')
        x=810 if changed else 752;d.ellipse((x-14,187,x+14,215),fill='#f7f9fa')
        d.line((50,252,900,252),fill='#3e515e',width=2)
        d.text((50,276),'Theme',font=small,fill='#cbd7dc')
        d.text((733,276),'Dark',font=small,fill='#cbd7dc')
        d.line((50,329,900,329),fill='#3e515e',width=2)
        d.text((50,358),'Update version',font=small,fill='#cbd7dc')
        d.text((733,358),'1.2.0' if changed else '1.1.0',font=small,fill='#cbd7dc')
        d.rounded_rectangle((50,449,235,510),radius=10,fill='#418d72')
        d.text((72,465),'Save',font=small,fill='#ffffff')
        return im
    make(False).save(root/'before.png');make(True).save(root/'after.png')

if __name__=='__main__':generate(Path(__file__).parent)
