# -*- coding: utf-8 -*-
"""检查原始素材:尺寸/模式/透明通道/黑底分布/主体边界框"""
import sys, io
from pathlib import Path
from PIL import Image

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

RAW = Path(r"C:\Users\阿澈\Desktop\罗曼城")
OUT = Path(__file__).resolve().parent.parent / "assets" / "report"
OUT.mkdir(parents=True, exist_ok=True)

for p in sorted(RAW.glob("*.png")):
    im = Image.open(p)
    im.load()
    print("=" * 60)
    print("文件:", p.name)
    print("  尺寸:", im.size, "模式:", im.mode)

    rgba = im.convert("RGBA")
    a = rgba.getchannel("A")
    hist = a.histogram()
    total = im.size[0] * im.size[1]
    trans = sum(hist[:16]) / total      # 近全透明像素占比
    opaque = sum(hist[240:]) / total    # 近不透明占比
    print(f"  alpha: 全透明={trans:.1%}  不透明={opaque:.1%}")

    if trans < 0.05:
        # 无透明通道 -> 黑底是压进画面的,检查黑色分布
        g = rgba.convert("L")
        gh = g.histogram()
        dark = sum(gh[:24]) / total
        print(f"  近黑像素占比={dark:.1%}  -> 黑底需要抠掉")

    # 主体边界框(按alpha或按非黑)
    if trans > 0.05:
        bbox = a.point(lambda v: 255 if v > 32 else 0).getbbox()
    else:
        from PIL import ImageOps
        inv = ImageOps.invert(rgba.convert("RGB").convert("L"))
        bbox = inv.point(lambda v: 255 if v > 24 else 0).getbbox()
    print("  主体bbox:", bbox)
    if bbox:
        w, h = im.size
        print(f"    占比: 宽={bbox[2]-bbox[0]}/{w} 高={bbox[3]-bbox[1]}/{h}")
        print(f"    主体像素高: {bbox[3]-bbox[1]}px")
    # 存一份缩小预览方便后续比对
    prev = rgba.copy()
    prev.thumbnail((420, 840))
    prev.save(OUT / (p.stem[:22] + "_check.png"))
print("=" * 60)
print("检查完成, 预览图已存到:", OUT)
