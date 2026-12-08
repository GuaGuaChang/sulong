# -*- coding: utf-8 -*-
"""从 nap 精灵图生成应用图标 assets/app.ico(多尺寸)"""
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
src = ROOT / "assets" / "dragon" / "nap.png"
out = ROOT / "assets" / "app.ico"

img = Image.open(src).convert("RGBA")
img.save(out, format="ICO",
         sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
print(f"[make_ico] {out} ({out.stat().st_size} bytes)")
