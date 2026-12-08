# -*- coding: utf-8 -*-
"""连通域分析:看清每张新素材里的独立部件(本体/气泡/效果线),
先生成带编号的部件预览图,人工确认后再决定删除哪些"""
import sys, io
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
DRAGON = ROOT / "assets" / "dragon"
REPORT = ROOT / "assets" / "report"

STRUCT8 = np.ones((3, 3), int)

def font(sz):
    for p in [r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\msyh.ttc",
              r"C:\Windows\Fonts\simhei.ttf"]:
        if Path(p).exists():
            return ImageFont.truetype(p, sz)
    return ImageFont.load_default()

tiles = []
for name in ["pat", "burp", "cheer"]:
    im = Image.open(DRAGON / f"{name}.png").convert("RGBA")
    arr = np.asarray(im)
    a = arr[..., 3] > 127
    lbl, n = ndimage.label(a, structure=STRUCT8)
    print("=" * 56)
    print(f"{name}.png {im.size} 连通域 {n} 个:")
    comps = []
    for i in range(1, n + 1):
        ys, xs = np.where(lbl == i)
        area = len(ys)
        bbox = (xs.min(), ys.min(), xs.max(), ys.max())
        comps.append((i, area, bbox, (xs.mean(), ys.mean())))
        print(f"  #{i}: area={area} bbox={bbox} centroid=({xs.mean():.0f},{ys.mean():.0f})")

    # 部件染色预览:每个连通域染不同色相,标号
    hsv = np.zeros((lbl.shape[0], lbl.shape[1], 3), np.uint8)
    import colorsys
    for i, (cid, area, bbox, cen) in enumerate(comps):
        r, g, b = [int(c * 255) for c in
                   colorsys.hsv_to_rgb((i * 47 % 360) / 360, 0.55, 1.0)]
        m = lbl == cid
        hsv[m] = (r, g, b)
    prev = Image.fromarray(hsv, "RGB")
    d = ImageDraw.Draw(prev)
    f = font(30)
    for cid, area, bbox, cen in comps:
        d.text((bbox[0] + 2, max(0, bbox[1] - 34)), f"#{cid}",
               font=f, fill=(255, 255, 255),
               stroke_width=2, stroke_fill=(0, 0, 0))
    prev.thumbnail((640, 640))
    tile = Image.new("RGB", (prev.width, prev.height + 40), (255, 255, 255))
    td = ImageDraw.Draw(tile)
    td.text((8, 6), f"{name}  components={n}", font=font(22), fill=(10, 10, 10))
    tile.paste(prev, (0, 36))
    tiles.append(tile)

W = max(t.width for t in tiles)
H = sum(t.height for t in tiles) + 20
sheet = Image.new("RGB", (W + 20, H), (255, 255, 255))
y = 10
for t in tiles:
    sheet.paste(t, (10, y))
    y += t.height
out = REPORT / "extras_components.png"
sheet.save(out)
print("预览:", out, sheet.size)
