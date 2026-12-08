# -*- coding: utf-8 -*-
"""全图像素扫描:在桌面截图里找素龙(粉身/玫红背棘/青蓝枕头)的位置"""
import sys, io
from pathlib import Path
import numpy as np
from PIL import Image

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

DESK = Path(r"C:\Users\阿澈\AppData\Local\Temp\sulong_desk3.png")
im = Image.open(DESK).convert("RGB")
a = np.asarray(im).astype(int)
H, W = a.shape[:2]
print("截图尺寸:", W, "x", H)

def bbox_of(mask, label, min_px=400):
    ys, xs = np.where(mask)
    if len(xs) < min_px:
        print(f"  [{label}] 像素 {len(xs)} (<{min_px}) -> 不算")
        return None
    print(f"  [{label}] 像素 {len(xs)}, bbox=({xs.min()},{ys.min()})-({xs.max()},{ys.max()})")
    return (xs.min(), ys.min(), xs.max(), ys.max())

# 素龙身体粉: R 高, G 中高, B 中高
body = bbox_of((a[...,0] > 235) & (a[...,1] > 175) & (a[...,1] < 230)
               & (a[...,2] > 190) & (a[...,2] < 240), "身体粉")
# 背棘深玫红
mane = bbox_of((a[...,0] > 200) & (a[...,0] < 250) & (a[...,1] > 80)
               & (a[...,1] < 145) & (a[...,2] > 110) & (a[...,2] < 170), "背棘玫红")
# 枕头青蓝(浅蓝)
pillow = bbox_of((a[...,2] > 200) & (a[...,2] < 255) & (a[...,1] > 170)
                 & (a[...,0] < 210) & (a[...,2] - a[...,0] > 25), "枕头青蓝")

boxes = [b for b in (body, mane, pillow) if b]
if not boxes:
    print(">>> 整张截图里找不到素龙的任何标志色! (被窗口盖住 or 没渲染)")
else:
    x0 = min(b[0] for b in boxes); y0 = min(b[1] for b in boxes)
    x1 = max(b[2] for b in boxes); y1 = max(b[3] for b in boxes)
    pad = 60
    crop = (max(0, x0-pad), max(0, y0-pad), min(W, x1+pad), min(H, y1+pad))
    print(">>> 素龙所在区域:", crop)
    c = Image.open(DESK).convert("RGB").crop(crop)
    out = Path(r"C:\Users\阿澈\AppData\Local\Temp\sulong_found.png")
    c.save(out)
    print("已裁剪保存:", out, c.size)
