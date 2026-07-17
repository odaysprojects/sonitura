"""Generate packaging/Sonitura.icns — the house monogram as a macOS app icon.

Ivory squircle, iron-gall double ring, a serif S — the same mark as the
landing page's monogram and favicon. Drawn 4x supersampled with Pillow,
downsampled, then packed with iconutil. Build-time only (packaging/build.sh
runs it when the icns is missing); Pillow is not a runtime dependency.
"""
import os
import shutil
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
S = 4096  # supersample; final master is 1024

PAPER = (244, 239, 227, 255)   # --paper
INK = (34, 29, 18, 255)        # --ink
INK_SOFT = (34, 29, 18, 128)
GILT = (165, 129, 59, 235)     # --gilt

img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)

# macOS icon grid: content square inset ~10%, corner radius ~22.5% of its size
inset = int(S * 0.10)
side = S - 2 * inset
radius = int(side * 0.225)
d.rounded_rectangle((inset, inset, S - inset, S - inset), radius=radius,
                    fill=PAPER, outline=INK, width=int(S * 0.0045))

# the gilt top edge of the sheet (clipped to the squircle)
gilt_h = int(S * 0.014)
squircle = Image.new("L", (S, S), 0)
ImageDraw.Draw(squircle).rounded_rectangle(
    (inset, inset, S - inset, S - inset), radius=radius, fill=255)
strip = Image.new("L", (S, S), 0)
ImageDraw.Draw(strip).rectangle((0, inset, S, inset + gilt_h), fill=255)
gilt_mask = Image.composite(strip, Image.new("L", (S, S), 0), squircle)
gilt_layer = Image.new("RGBA", (S, S), GILT)
img.paste(gilt_layer, (0, 0), gilt_mask)

# the double ring
cx = cy = S // 2
r1 = int(side * 0.325)
r2 = int(side * 0.278)
d.ellipse((cx - r1, cy - r1, cx + r1, cy + r1), outline=INK, width=int(S * 0.0075))
d.ellipse((cx - r2, cy - r2, cx + r2, cy + r2), outline=INK_SOFT, width=int(S * 0.0038))

# the S, in a real serif
FONTS = [
    "/System/Library/Fonts/Supplemental/Georgia Bold.ttf",
    "/System/Library/Fonts/Supplemental/Georgia.ttf",
    "/System/Library/Fonts/Supplemental/Times New Roman Bold.ttf",
    "/System/Library/Fonts/Supplemental/Times New Roman.ttf",
]
font = None
for f in FONTS:
    if os.path.exists(f):
        font = ImageFont.truetype(f, int(side * 0.42))
        break
if font is None:
    sys.exit("no serif font found for the monogram")
bbox = d.textbbox((0, 0), "S", font=font)
tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
d.text((cx - tw / 2 - bbox[0], cy - th / 2 - bbox[1]), "S", font=font, fill=INK)

master = img.resize((1024, 1024), Image.LANCZOS)

iconset = os.path.join(HERE, "Sonitura.iconset")
shutil.rmtree(iconset, ignore_errors=True)
os.makedirs(iconset)
master.save(os.path.join(iconset, "icon_512x512@2x.png"))
for px, name in [(16, "icon_16x16.png"), (32, "icon_16x16@2x.png"),
                 (32, "icon_32x32.png"), (64, "icon_32x32@2x.png"),
                 (128, "icon_128x128.png"), (256, "icon_128x128@2x.png"),
                 (256, "icon_256x256.png"), (512, "icon_256x256@2x.png"),
                 (512, "icon_512x512.png")]:
    master.resize((px, px), Image.LANCZOS).save(os.path.join(iconset, name))

icns = os.path.join(HERE, "Sonitura.icns")
subprocess.run(["iconutil", "-c", "icns", iconset, "-o", icns], check=True)
shutil.rmtree(iconset)
print(icns)
