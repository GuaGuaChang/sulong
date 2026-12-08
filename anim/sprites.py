# -*- coding: utf-8 -*-
"""素材加载与锚点:提供各状态精灵图、锚点比例坐标、嘴部补丁配色采样"""
import sys
from pathlib import Path

from PIL import Image as PILImage
from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import QColor, QImage, QPixmap

from core import config as cfgmod

DRAGON_DIR = cfgmod.BUNDLE / "assets" / "dragon"


def _load_qpixmap(path: Path) -> QPixmap:
    img = QImage(str(path))
    if img.isNull():
        raise FileNotFoundError(f"素材缺失: {path}")
    return QPixmap.fromImage(img)


class SpriteBank:
    def __init__(self, anchors_cfg: dict, dragon_dir: Path = None):
        d = dragon_dir or DRAGON_DIR
        self._pm = {
            "nap": _load_qpixmap(d / "nap.png"),          # 趴窝抱枕睡觉
            "eat_full": _load_qpixmap(d / "eat_full.png"),  # 全身张嘴(吃文件)
            "cheer": _load_qpixmap(d / "cheer.png"),      # 惊喜欢呼(hover期待)
            "pat": _load_qpixmap(d / "pat.png"),          # 轻拍肚子(吃饱摸肚)
            "burp": _load_qpixmap(d / "burp.png"),         # 张嘴打嗝
        }
        self._anchors = anchors_cfg
        self._mouth_patch_color = self._sample_mouth_ring(d / "eat_full.png")

    # ---------- 精灵 ----------
    def pixmap(self, name: str) -> QPixmap:
        return self._pm[name]

    def scaled(self, name: str, height: int) -> QPixmap:
        """按高度等比缩放,返回新pixmap(带缓存)"""
        key = (name, height)
        cache = getattr(self, "_cache", None)
        if cache is None:
            cache = self._cache = {}
        if key not in cache:
            src = self._pm[name]
            w = round(src.width() * height / src.height())
            cache[key] = src.scaled(
                w, height, Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation)
        return cache[key]

    # ---------- 锚点 ----------
    def anchor(self, sprite: str, key: str) -> tuple:
        fx, fy = self._anchors[sprite][key]
        return fx, fy

    # ---------- 嘴部补丁配色 ----------
    def mouth_patch_color(self) -> tuple:
        """吃/闭嘴补丁用身体粉色(RGB)"""
        return self._mouth_patch_color

    def _sample_mouth_ring(self, png_path: Path) -> tuple:
        """在嘴锚点外圈采样身体主色(跳过深色嘴洞),供闭嘴补丁上色"""
        im = PILImage.open(png_path).convert("RGBA")
        w, h = im.size
        fx, fy = self._anchors["eat_full"]["mouth"]
        cx, cy = fx * w, fy * h
        rs, ge, bs, n = 0, 0, 0, 0
        for dx in range(int(-0.12 * w), int(0.12 * w), 4):
            for dy in range(int(-0.10 * h), int(0.10 * h), 4):
                x, y = int(cx + dx), int(cy + dy)
                dist = (dx * dx + dy * dy) ** 0.5
                if not (0.07 * w < dist < 0.11 * w):
                    continue
                if not (0 <= x < w and 0 <= y < h):
                    continue
                r, g, b, a = im.getpixel((x, y))
                if a > 200 and max(r, g, b) > 90:
                    rs += r; ge += g; bs += b; n += 1
        if n == 0:
            return (246, 197, 206)  # 素龙身体粉,兜底
        return (rs // n, ge // n, bs // n)
