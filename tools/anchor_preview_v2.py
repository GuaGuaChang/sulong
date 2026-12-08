# -*- coding: utf-8 -*-
"""生成全部精灵的锚点校准图(pat/burp/cheer + 原有nap/eat_full)"""
import sys, io
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "assets" / "dragon"
R = ROOT / "assets" / "report"

ANCHORS = {
    "eat_full": {"mouth": (0.721, 0.489), "belly": (0.523, 0.75), "head": (0.53, 0.055)},
    "nap": {"face": (0.75, 0.45)},
    "pat": {"head": (401 / 755, 95 / 991), "pat_point": (356 / 755, 700 / 991)},
    "burp": {"head": (126 / 723 + 0.09, 40 / 913), "mouth": (396 / 723 + 0.05, 435 / 913)},
    "cheer": {"head": (203 / 751, 10 / 898), "mouth": (403 / 751, 430 / 898)},
}
COLORS = {"mouth": (255, 60, 60), "pat_point": (60, 90, 255),
          "belly": (60, 90, 255), "head": (255, 170, 0), "face": (255, 170, 0)}
LABELS = {"mouth": "嘴", "pat_point": "拍肚", "belly": "肚",
          "head": "头顶", "face": "脸"}


def font(sz):
    for p in [r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\msyh.ttc"]:
        if Path(p).exists():
            return ImageFont.truetype(p, sz)
    return ImageFont.load_default()


tiles = []
for name, marks in ANCHORS.items():
    im = Image.open(D / f"{name}.png").convert("RGBA")
    im.thumbnail((520, 520))
    ov = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    f = font(24)
    for k, (fx, fy) in marks.items():
        x, y = fx * im.width, fy * im.height
        c = COLORS.get(k, (255, 0, 0)) + (255,)
        d.ellipse([x - 8, y - 8, x + 8, y + 8], outline=c, width=4)
        d.line([x - 20, y, x + 20, y], fill=c, width=3)
        d.line([x, y - 20, x, y + 20], fill=c, width=3)
        d.text((x + 14, y - 14), LABELS.get(k, k), font=f, fill=c,
               stroke_width=2, stroke_fill=(255, 255, 255, 255))
    comp = Image.alpha_composite(im, ov)
    bg = Image.new("RGB", comp.size, (250, 250, 250))
    bg.paste(comp, (0, 0), comp)
    tiles.append((name, bg))

cols = 3
cw = max(t[1].width for t in tiles) + 24
ch = max(t[1].height for t in tiles) + 56
rows = (len(tiles) + cols - 1) // cols
sheet = Image.new("RGB", (cols * cw + 20, rows * ch + 20), (255, 255, 255))
d = ImageDraw.Draw(sheet)
f22 = font(22)
for i, (name, im) in enumerate(tiles):
    r, c = divmod(i, cols)
    x = 10 + c * cw
    y = 10 + r * ch
    d.text((x + 4, y + 2), name, font=f22, fill=(20, 20, 20))
    sheet.paste(im, (x, y + 30))
out = R / "anchor_calibration_v2.png"
sheet.save(out)
print("saved:", out, sheet.size)
