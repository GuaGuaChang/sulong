# -*- coding: utf-8 -*-
"""用DPI感知的Qt截取完整物理桌面(3840x2160),再裁出素龙物理矩形"""
import sys, io
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

from PySide6.QtWidgets import QApplication

OUT = Path(r"C:\Users\阿澈\AppData\Local\Temp")

app = QApplication([])
scr = app.primaryScreen()
print("Qt看到的主屏 logical:", scr.geometry().width(), "x", scr.geometry().height(),
      " DPR:", scr.devicePixelRatio())
pm = scr.grabWindow(0)
print("grabWindow 尺寸:", pm.width(), "x", pm.height())   # 应为物理像素
full = OUT / "sulong_desk_full.png"
pm.save(str(full))

# 素龙窗口物理矩形 = 虚拟化rect(1915,1033)-(2535,1383) x 1.5
x0, y0, x1, y1 = 2700, 1350, 3840, 2160
crop = pm.copy(x0, y0, x1 - x0, y1 - y0)
crop_path = OUT / "sulong_br_corner.jpg"
crop.save(str(crop_path), "JPG", 92)
print("右下角裁剪:", crop_path, crop.width(), "x", crop.height())
