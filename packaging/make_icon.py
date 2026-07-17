"""Generate packaging/Glance.icns — the pulsing-pointer brand as a macOS app icon.

Dark rounded squircle, the blue pointer dot with its pulse rings, one amber
speech tick. Drawn 4x supersampled with Pillow, downsampled, then packed with
sips + iconutil. Build-time only (packaging/build.sh runs it when the icns is
missing); Pillow is not a runtime dependency.
"""
import os
import shutil
import subprocess
import sys

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
S = 4096  # supersample; final master is 1024

BG = (14, 16, 20, 255)
EDGE = (46, 51, 60, 255)
BLUE = (59, 130, 246)
HALO = (219, 234, 254)
AMBER = (242, 163, 60)

img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)

# macOS icon grid: content square inset ~10%, corner radius ~22.5% of its size
inset = int(S * 0.10)
side = S - 2 * inset
radius = int(side * 0.225)
d.rounded_rectangle((inset, inset, S - inset, S - inset), radius=radius,
                    fill=BG, outline=EDGE, width=int(S * 0.006))

# faint pixel-grid texture, echoing the landing page background
step = side // 14
dot_r = int(S * 0.0022)
for gx in range(inset + step, S - inset, step):
    for gy in range(inset + step, S - inset, step):
        d.ellipse((gx - dot_r, gy - dot_r, gx + dot_r, gy + dot_r),
                  fill=(233, 228, 216, 14))

cx = cy = S // 2


def ring(r, color, width):
    d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=color, width=width)


# the pointer: core dot + halo edge + two pulse rings
ring(int(S * 0.30), BLUE + (46,), int(S * 0.016))
ring(int(S * 0.215), BLUE + (120,), int(S * 0.022))
core = int(S * 0.118)
d.ellipse((cx - core, cy - core, cx + core, cy + core),
          fill=BLUE + (255,), outline=HALO + (230,), width=int(S * 0.010))
# amber "listening" tick at the top-right of the outer ring
tr = int(S * 0.036)
tx = cx + int(S * 0.30 * 0.7071)
ty = cy - int(S * 0.30 * 0.7071)
d.ellipse((tx - tr, ty - tr, tx + tr, ty + tr), fill=AMBER + (255,),
          outline=BG, width=int(S * 0.008))

master = img.resize((1024, 1024), Image.LANCZOS)
master_path = os.path.join(HERE, "icon_1024.png")
master.save(master_path)

iconset = os.path.join(HERE, "Glance.iconset")
shutil.rmtree(iconset, ignore_errors=True)
os.makedirs(iconset)
for size in (16, 32, 128, 256, 512):
    for scale in (1, 2):
        px = size * scale
        name = "icon_%dx%d%s.png" % (size, size, "@2x" if scale == 2 else "")
        master.resize((px, px), Image.LANCZOS).save(os.path.join(iconset, name))

icns = os.path.join(HERE, "Glance.icns")
subprocess.run(["iconutil", "-c", "icns", iconset, "-o", icns], check=True)
shutil.rmtree(iconset)
os.remove(master_path)
print("wrote", icns)
sys.exit(0)
