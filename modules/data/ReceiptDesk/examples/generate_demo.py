from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
im=Image.new("RGB",(950,560),"white"); d=ImageDraw.Draw(im)
font=ImageFont.truetype("DejaVuSans.ttf",44)
lines=["SYNTHETIC RECEIPT / DEMO", "2026-01-15", "Fictional item A  10.00 USD", "Fictional item B  14.50 USD", "Subtotal 24.50", "Tax 0.00", "Grand total 24.50 USD", "THANK YOU"]
for i,line in enumerate(lines):d.text((36,30+i*64),line,font=font,fill="black")
im.save(Path(__file__).with_name("synthetic-receipt.png"))
