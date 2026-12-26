"""Draw the picture on the room's monitor. Usage: python3 screen.py screen.png"""
import random, sys
from PIL import Image, ImageDraw
im = Image.new('RGB', (1480, 860), (206, 214, 222)); d = ImageDraw.Draw(im)
for i in range(860): d.line([(0, i), (1480, i)], fill=(int(70+i*.09), int(104+i*.08), int(140+i*.04)))
d.rounded_rectangle((90, 60, 1010, 860), 14, fill=(255, 255, 255)); d.rectangle((90, 74, 1010, 112), fill=(232, 233, 236))
for i, c in enumerate(((237, 106, 94), (245, 191, 79), (98, 197, 84))): d.ellipse((112+i*28, 84, 128+i*28, 100), fill=c)
d.rectangle((190, 170, 640, 200), fill=(40, 42, 46))
rs = random.Random(2)
for i in range(16):
    yy = 246+i*34
    if i in (5, 11): continue
    d.rectangle((190, yy, 190+(int(rs.uniform(520, 720)) if i not in (4, 10) else 320), yy+9), fill=(120, 123, 130))
d.rounded_rectangle((1060, 150, 1420, 640), 14, fill=(30, 32, 38))
for i in range(13): d.rectangle((1090+(i % 4)*18, 196+i*32, 1090+(i % 4)*18+int(rs.uniform(80, 220)), 204+i*32), fill=rs.choice([(126, 200, 160), (220, 170, 110), (130, 170, 230), (150, 153, 160)]))
im.save(sys.argv[1])
