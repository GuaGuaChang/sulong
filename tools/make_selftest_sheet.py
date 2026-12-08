# -*- coding: utf-8 -*-
"""把selftest截图拼成一张检查大图"""
import sys, io
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

OUT = Path(r"C:\Users\阿澈\.zcode\workspace\draft-25f984b6-ebdb-4048-8f02-c29fb55bfac8\sulong-munch\assets\report\selftest")
frames = sorted(OUT.glob("[0-9]*.png"))
TH_W = 300
cols = 4
rows = (len(frames) + cols - 1) // cols

def font(sz):
    for p in [r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf"]:
        if Path(p).exists():
            return ImageFont.truetype(p, sz)
    return ImageFont.load_default()

thumbs = []
for f in frames:
    im = Image.open(f).convert("RGBA")
    k = TH_W / im.width
    im = im.resize((TH_W, max(1, int(im.height * k))))
    thumbs.append((f.stem, im))

row_h = max(t[1].height for t in thumbs) + 30
sheet = Image.new("RGB", (cols * (TH_W + 10) + 10, rows * row_h + 10), (24, 24, 30))
d = ImageDraw.Draw(sheet)
f14 = font(14)
for i, (name, im) in enumerate(thumbs):
    r, c = divmod(i, cols)
    x = 10 + c * (TH_W + 10)
    y = 10 + r * row_h
    # 半透明棋盘背景,方便看透明区域
    step = 14
    for yy in range(0, im.height, step):
        for xx in range(0, TH_W, step):
            if (xx // step + yy // step) % 2 == 0:
                d.rectangle([x + xx, y + yy, x + xx + step - 1, y + yy + step - 1],
                            fill=(60, 60, 70))
    sheet.paste(im, (x, y), im)
    d.text((x + 2, y + im.height + 4), name, font=f14, fill=(240, 240, 240))

target = OUT.parent / "selftest_sheet.png"
sheet.save(target)
print("saved:", target, sheet.size)
