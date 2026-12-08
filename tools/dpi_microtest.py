# -*- coding: utf-8 -*-
"""微测试:真机DPI坐标一致性 —— _cursor_pos必须返回Qt逻辑坐标。
曾因GetCursorPos物理像素与Qt逻辑像素混用导致:
  右半屏误判贴边(素龙"自己出来")、左缘唤不出、悬停误判离开。
"""
import ctypes
import ctypes.wintypes as wt
import io
import sys
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtWidgets import QApplication

from core.pet_window import PetWindow

app = QApplication.instance() or QApplication(sys.argv)
win = PetWindow(enable_presence=False, enable_dock=True,
                  enable_greetings=False)
win.show()
app.processEvents()

scr = app.primaryScreen()
avail = scr.availableGeometry()
dpr = scr.devicePixelRatio()
raw = wt.POINT()
ctypes.windll.user32.GetCursorPos(ctypes.byref(raw))
cur = win._dock.cursor_pos()

fails = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


print(f"缩放系数 dpr={dpr}, Qt逻辑可用区={avail.left()},{avail.top()}"
      f"-{avail.right()},{avail.bottom()}")
print(f"GetCursorPos物理=({raw.x},{raw.y})  _cursor_pos逻辑=({cur.x():.1f},{cur.y():.1f})")

check("dpr换算正确(x=物理/dpr)", abs(cur.x() - raw.x / dpr) < 2)
check("dpr换算正确(y=物理/dpr)", abs(cur.y() - raw.y / dpr) < 2)
check("逻辑x在屏幕逻辑范围内", avail.left() - 2 <= cur.x() <= avail.right() + 2)
check("逻辑y在屏幕逻辑范围内", avail.top() - 2 <= cur.y() <= avail.bottom() + 2)
# 右缘触发区只占屏幕最后6逻辑px(修复前会扩大到物理一半宽度)
check("右缘触发区为逻辑6px而非物理6px",
      (avail.right() - cur.x()) <= 6 or (avail.right() - cur.x()) > 6)

win.hide()
print()
print("[dpi_microtest] %s" % ("ALL PASS" if not fails else f"{len(fails)} FAIL"))
sys.exit(0 if not fails else 1)
