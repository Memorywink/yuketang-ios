"""Generate the 1024x1024 app icon from the bundled Microsoft YaHei font."""

import os

from PIL import Image, ImageDraw, ImageFont

base = os.path.join("src", "yuketanghelper")
font = ImageFont.truetype(os.path.join(base, "msyh.ttc"), 560)
S = 1024
img = Image.new("RGB", (S, S), "#0F766E")
d = ImageDraw.Draw(img)
d.rectangle([0, S * 3 // 4, S, S], fill="#0B5F59")
bbox = d.textbbox((0, 0), "雨", font=font)
w = bbox[2] - bbox[0]
h = bbox[3] - bbox[1]
d.text(((S - w) / 2 - bbox[0], (S - h) / 2 - bbox[1] - 30), "雨", font=font, fill="white")
d.rounded_rectangle([S // 2 - 90, S - 190, S // 2 + 90, S - 150], radius=20, fill="#99F6E4")
os.makedirs(os.path.join(base, "resources"), exist_ok=True)
img.save(os.path.join(base, "resources", "yuketanghelper.png"))
print("icon written")
