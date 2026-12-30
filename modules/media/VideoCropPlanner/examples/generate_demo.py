from pathlib import Path
from PIL import Image,ImageDraw
im=Image.new("RGB",(1200,675),"#213649");d=ImageDraw.Draw(im)
d.rectangle((0,450,1200,675),fill="#398474");d.polygon([(0,450),(320,140),(640,450)],fill="#597d90");d.polygon([(400,450),(760,80),(1200,450)],fill="#7598a8");d.ellipse((970,80,1100,210),fill="#f3c164");d.rectangle((100,360,240,510),fill="#d0a474");d.polygon([(75,360),(170,280),(265,360)],fill="#784e53");d.rectangle((150,420,190,510),fill="#2b3441")
im.save(Path(__file__).with_name("synthetic-landscape.png"))
