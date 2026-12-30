from pathlib import Path
from PIL import Image,ImageDraw
out=Path(__file__).with_name("synthetic_photos");out.mkdir(exist_ok=True)
for i,(date,offset) in enumerate([("2024:05:03 10:11:12","+03:00"),("2024:05:16 17:20:00",None),("2025:01:04 12:00:00","+00:00"),(None,None)]):
    im=Image.new("RGB",(300,200),["#4a7485","#835a7b","#c1a665","#408473"][i]);d=ImageDraw.Draw(im);d.rectangle((20+i*20,20,190,130),fill="#dbe9ed");d.ellipse((100,80,170,150),fill="#283a47")
    exif=Image.Exif()
    if date:exif[36867]=date
    if offset:exif[36881]=offset
    im.save(out/f"synthetic-{i+1}.jpg",exif=exif)
