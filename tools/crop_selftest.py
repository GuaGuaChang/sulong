# -*- coding: utf-8 -*-
"""裁剪放大selftest关键区域:Zzz/气泡文字/爱心/雾气"""
import sys, io
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

ST = Path(r"C:\Users\阿澈\.zcode\workspace\draft-25f984b6-ebdb-4048-8f02-c29fb55bfac8\sulong-munch\assets\report\selftest")
OUT = ST.parent

# (文件名, 逻辑裁剪框(x0,y0,x1,y1), 说明)  精灵盒x:170-450 中心x=310,底y=320
# 实际截图带DPI缩放(如150%->930x525),按首帧宽度自动换算
LOGICAL_WIN_W = 620
CROPS = [
    ("01_nap",      (300, 120, 520, 320), "nap head + Zzz"),
    ("02_hover_wake", (240, 60, 560, 210), "hover bubble"),
    ("06_pat",      (220, 170, 500, 345), "pat belly + hearts"),
    ("07_burp_mist", (240, 130, 520, 300), "burp mist + stars"),
    ("04_chew_mid", (230, 130, 470, 320), "chew mouth patch"),
]

def font(sz):
    for p in [r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf"]:
        if Path(p).exists():
            return ImageFont.truetype(p, sz)
    return ImageFont.load_default()

SCALE = 2.2
tiles = []
for name, box, desc in CROPS:
    im = Image.open(ST / f"{name}.png").convert("RGBA")
    k_dpi = im.width / LOGICAL_WIN_W
    phys = tuple(int(v * k_dpi) for v in box)
    crop = im.crop(phys)
    crop = crop.resize((int(crop.width * SCALE), int(crop.height * SCALE)),
                       Image.LANCZOS)
    tile_w = crop.width
    tile_h = crop.height + 34
    tile = Image.new("RGB", (tile_w, tile_h), (255, 255, 255))
    d = ImageDraw.Draw(tile)
    d.text((6, 6), f"{name}: {desc} (dpi={k_dpi:.2f})", font=font(16), fill=(10, 10, 10))
    bg = Image.new("RGB", crop.size, (245, 245, 250))
    bg.paste(crop, (0, 0), crop)
    tile.paste(bg, (0, 30))
    tiles.append(tile)

W = max(t.width for t in tiles) + 20
H = sum(t.height for t in tiles) + 20
sheet = Image.new("RGB", (W, H), (255, 255, 255))
y = 10
for t in tiles:
    sheet.paste(t, (10, y))
    y += t.height
sheet.save(OUT / "selftest_crops.png")
print("saved:", OUT / "selftest_crops.png", sheet.size)
