# -*- coding: utf-8 -*-
"""处理补充素材(webp): pat=轻拍肚子, burp=打嗝, cheer=惊喜欢呼(张嘴)
webp贴纸通常自带透明通道;没有的话按边缘颜色洪泛抠图+反混合"""
import sys, io
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

RAW = Path(r"C:\Users\阿澈\Desktop\罗曼城")
ROOT = Path(__file__).resolve().parent.parent
DRAGON = ROOT / "assets" / "dragon"

ROLE = {
    "可爱粉色恐龙轻拍肚子-1.webp": "pat",
    "粉色恐龙打嗝贴纸-2.webp": "burp",
    "粉色恐龙惊喜欢呼-3.webp": "cheer",
}

STRUCT8 = np.ones((3, 3), int)


def _crop_alpha(alpha: np.ndarray, img: Image.Image) -> Image.Image:
    ys, xs = np.where(alpha > 0.5)
    if len(xs) == 0:
        return img
    H, W = alpha.shape
    pad = 8
    box = (max(0, xs.min() - pad), max(0, ys.min() - pad),
           min(W, xs.max() + pad + 1), min(H, ys.max() + pad + 1))
    return img.crop(box)


def process(p: Path, out_name: str):
    im = Image.open(p).convert("RGBA")
    arr = np.asarray(im).astype(np.float32)
    H, W = arr.shape[:2]
    a = arr[..., 3]
    trans = float((a < 16).mean())
    print(f"{p.name}: {W}x{H} 透明像素={trans:.1%}")

    if trans > 0.05:
        # 自带透明:只裁剪
        out_im = _crop_alpha(a, im)
        out_im.save(DRAGON / f"{out_name}.png")
        print(f"  -> 自带alpha, 裁剪后 {out_im.size} 已保存 {out_name}.png")
        return

    # 不透明:采样边缘色洪泛抠图
    border_px = np.concatenate([arr[0, :, :], arr[-1, :, :],
                                arr[:, 0, :], arr[:, -1, :]])
    bg = np.median(border_px, axis=0)          # RGBA中位色
    print(f"  边缘背景色≈RGB({bg[0]:.0f},{bg[1]:.0f},{bg[2]:.0f})")
    diff = np.abs(arr[..., :3] - bg[:3]).max(axis=2)
    near = diff < 42
    lbl, _ = ndimage.label(near, structure=STRUCT8)
    bl = np.unique(np.concatenate([lbl[0, :], lbl[-1, :],
                                   lbl[:, 0], lbl[:, -1]]))
    bl = bl[bl != 0]
    bgmask = np.isin(lbl, bl)
    print(f"  背景洪泛 {bgmask.sum()}px ({bgmask.mean():.1%})")

    alpha = np.where(bgmask, 0.0, 1.0).astype(np.float32)
    alpha_s = ndimage.gaussian_filter(alpha, sigma=0.8)
    rgb = arr[..., :3].copy()
    edge = (alpha_s > 0.05) & (alpha_s < 0.995)
    a_safe = np.clip(alpha_s, 0.05, 1.0)[..., None]
    unbl = np.clip((arr[..., :3] - bg[:3] * (1 - a_safe)) / a_safe, 0, 255)
    rgb[edge] = unbl[edge]

    out_arr = np.dstack([rgb, alpha_s * 255]).astype(np.uint8)
    img = Image.fromarray(out_arr, "RGBA")
    img = _crop_alpha(alpha_s, img)
    img.save(DRAGON / f"{out_name}.png")
    print(f"  -> 抠图完成 {img.size} 已保存 {out_name}.png")


for fname, role in ROLE.items():
    src = RAW / fname
    if not src.exists():
        print(f"!! 缺文件: {src}")
        continue
    print("=" * 56)
    process(src, role)
