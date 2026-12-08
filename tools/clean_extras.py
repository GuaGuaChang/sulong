# -*- coding: utf-8 -*-
"""清理新素材:只保留最大连通域(小龙本体),删除贴纸自带的效果件
(放射线/气泡/"嗝!"云朵等)。顺带重新裁剪。"""
import sys, io
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
DRAGON = ROOT / "assets" / "dragon"
STRUCT8 = np.ones((3, 3), int)


def keep_main_component(name: str):
    p = DRAGON / f"{name}.png"
    im = Image.open(p).convert("RGBA")
    arr = np.asarray(im)
    a = arr[..., 3] > 127
    lbl, n = ndimage.label(a, structure=STRUCT8)
    sizes = ndimage.sum(a, lbl, range(1, n + 1))
    main = int(np.argmax(sizes)) + 1
    keep = lbl == main
    # 软alpha:只在保留区内;边缘的半透明也按主域的膨胀包络保留
    env = ndimage.binary_dilation(keep, structure=STRUCT8, iterations=3)
    alpha = arr[..., 3].copy()
    alpha[~env] = 0
    out = np.dstack([arr[..., :3], alpha]).astype(np.uint8)
    img = Image.fromarray(out, "RGBA")
    # 重新裁剪到内容bbox
    ys, xs = np.where(alpha > 127)
    pad = 8
    H, W = alpha.shape
    box = (max(0, xs.min() - pad), max(0, ys.min() - pad),
           min(W, xs.max() + pad + 1), min(H, ys.max() + pad + 1))
    img = img.crop(box)
    img.save(p)
    print(f"{name}: 保留主连通域#{main}(面积{int(sizes[main-1])}), "
          f"删除{n-1}个效果件, 裁剪后{img.size} -> {p.name}")


for name in ["pat", "burp", "cheer"]:
    keep_main_component(name)
