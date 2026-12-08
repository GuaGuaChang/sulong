# -*- coding: utf-8 -*-
"""离屏渲染验证:pat阶段柔光是否真的绘制出来"""
import io
import sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
sys.path.insert(0, r"C:\Users\阿澈\.zcode\workspace\draft-25f984b6-ebdb-4048-8f02-c29fb55bfac8\sulong-munch")

import numpy as np
from PIL import Image as PILImage
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QPainter, QPixmap, QRadialGradient

from core import config as cfgmod
from core.pet_window import PET_BOX_H, PHASE_PAT, PetWindow

# 不启动整个窗口,只借用SpriteBank的锚点计算逻辑
from PySide6.QtWidgets import QApplication
app = QApplication([])

win = PetWindow(enable_greetings=False)  # 离屏构造(不show)
win._enter_phase(PHASE_PAT, 0.55)
win.phase_t = 0.28          # k接近1

pm = QPixmap(int(620), int(350))
pm.fill(Qt.GlobalColor.transparent)
p = QPainter(pm)
p.setRenderHint(QPainter.RenderHint.Antialiasing)
motion = {"name": "pat", "rot": 0.0, "sx": 1.0, "sy": 1.0, "y": 0.0}

# 完整走 paintEvent 的路径:_paint_scene
win._paint_scene(p)
p.end()

img = pm.toImage()
img.save(r"C:\Users\阿澈\AppData\Local\Temp\glow_test.png")

a = np.asarray(PILImage.open(r"C:\Users\阿澈\AppData\Local\Temp\glow_test.png").convert("RGBA")).astype(int)
m = (a[..., 0] >= 248) & (a[..., 1] >= 210) & (a[..., 3] > 30) & (a[..., 3] < 235)
ys, xs = np.where(m)
print("暖白柔光像素:", len(xs))
if len(xs):
    print("bbox:", (xs.min(), ys.min(), xs.max(), ys.max()))

# 再看pat精灵本体有没有画出来
m2 = (a[..., 3] > 100)
ys2, xs2 = np.where(m2)
print("整体不透明像素:", len(xs2), "bbox:", (xs2.min(), ys2.min(), xs2.max(), ys2.max()) if len(xs2) else None)
