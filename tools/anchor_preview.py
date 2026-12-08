# -*- coding: utf-8 -*-
"""在素材上标注锚点,生成校准预览图"""
import sys, io
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "assets" / "dragon"
R = ROOT / "assets" / "report"

# 锚点(以图像宽高比例为单位, eat_full 原图706x966)
ANCHORS = {
    "eat_full": {"mouth": (0.721, 0.489), "belly": (0.523, 0.75), "head": (0.541, 0.095)},
}

def load_font(sz):
    for p in [r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\msyh.ttc",
              r"C:\Windows\Fonts\simhei.ttf"]:
        if Path(p).exists():
            return ImageFont.truetype(p, sz)
    return ImageFont.load_default()

sheet_imgs = []
for name, marks in ANCHORS.items():
    im = Image.open(D / f"{name}.png").convert("RGBA")
    im.thumbnail((560, 760))
    ov = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    f = load_font(26)
    colors = {"mouth": (255, 60, 60, 255), "belly": (60, 90, 255, 255), "head": (255, 170, 0, 255)}
    labels = {"mouth": "嘴", "belly": "肚", "head": "头顶"}
    for k, (fx, fy) in marks.items():
        x, y = fx * im.width, fy * im.height
        c = colors[k]
        d.ellipse([x - 9, y - 9, x + 9, y + 9], outline=c, width=4)
        d.line([x - 22, y, x + 22, y], fill=c, width=3)
        d.line([x, y - 22, x, y + 22], fill=c, width=3)
        d.text((x + 16, y - 16), labels[k], font=f, fill=c,
               stroke_width=2, stroke_fill=(255, 255, 255, 255))
    comp = Image.alpha_composite(im, ov)
    bg = Image.new("RGB", comp.size, (250, 250, 250))
    bg.paste(comp, (0, 0), comp)
    sheet_imgs.append(bg)

W = sum(i.width for i in sheet_imgs) + 40 * (len(sheet_imgs) + 1)
H = max(i.height for i in sheet_imgs) + 80
sheet = Image.new("RGB", (W, H), (255, 255, 255))
d = ImageDraw.Draw(sheet)
d.text((20, 14), "eat_full anchor calibration: red=mouth, blue=belly, orange=head top",
       font=load_font(22), fill=(20, 20, 20))
x = 40
for i in sheet_imgs:
    sheet.paste(i, (x, 60))
    x += i.width + 40
out = R / "anchor_calibration.png"
sheet.save(out)
print("saved:", out, sheet.size)
