# -*- coding: utf-8 -*-
"""微测试:P0-1 多显示器支持(offscreen平台,代理屏=主屏几何平移)
验证:按所在屏吸附(left/right/top三边贴合)、贴边释放判定、
滑出触发区、屏幕名持久化、拔屏(找不到名字)回主屏、
所在屏全屏判定对齐(presence.monitor_rect_of跟随窗口所在屏)。
"""
import io
import os
import sys
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QPoint, QPointF, QRect
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication

from core.pet_window import (MARGIN_X, PET_BOX_W, WIN_H, MARGIN_BOTTOM,
                             PetWindow)

app = QApplication.instance() or QApplication(sys.argv)
win = PetWindow(enable_presence=False, enable_dock=True,
                       enable_greetings=False)
win.show()
app.processEvents()
dock = win._dock
fails = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


real_screen = QGuiApplication.primaryScreen()


class ProxyScreen:
    """代理屏:主屏几何平移,模拟副屏(偏移2000,100 尺寸1280x720)"""

    def __init__(self):
        self._avail = QRect(2000, 100, 1280, 720)
        self._name = "PROXY-DISPLAY-1"

    def availableGeometry(self):
        return QRect(self._avail)

    def geometry(self):
        return QRect(self._avail)

    def name(self):
        return self._name

    def devicePixelRatio(self):
        return 1.0


proxy = ProxyScreen()
win.screen = lambda: proxy            # 窗口"位于"代理屏
avail = win._avail_geometry()

# ---- 三边贴合(shown/peek) ----
win.move(QPoint(300, 200))
dock.edge = "right"
dock.state = "shown"
win.move(dock.target_pos("shown"))
box = dock.pet_box_screen()
check("副屏 right shown 贴合", box.right() + 1 == avail.right() + 1)
win.move(dock.target_pos("peek"))
check("副屏 right peek 露条", avail.right() + 1 - dock.pet_box_screen().left()
      == dock.peek_px())

dock.edge = "left"
win.move(dock.target_pos("shown"))
check("副屏 left shown 贴合", dock.pet_box_screen().left() == avail.left())
win.move(dock.target_pos("peek"))
check("副屏 left peek 露条",
      dock.pet_box_screen().right() + 1 - avail.left() == dock.peek_px())

dock.edge = "top"
win.move(dock.target_pos("shown"))
check("副屏 top shown 贴合", dock.pet_box_screen().top() == avail.top())

# ---- 释放吸附判定(副屏右缘) ----
dock.edge = None
dock.state = "free"
win.move(QPoint(avail.right() + 1 - int(MARGIN_X + PET_BOX_W) - 20, 400))
dock.after_drag()
check("副屏 释放近右缘 -> 吸附right", dock.edge == "right"
      and dock.state == "shown")
check("副屏 吸附home=贴边位置", dock.home_pos == dock.target_pos("shown"))

# 远离边缘 -> 自由
win.move(QPoint(avail.center().x() - 300, 400))
dock.after_drag()
check("副屏 远离边缘 -> 自由", dock.edge is None and dock.state == "free")

# ---- 滑出触发区(副屏右缘) ----
dock.edge = "right"
win.move(dock.target_pos("shown"))
box = dock.pet_box_screen()
mid_y = (box.top() + box.bottom()) // 2
check("副屏 贴边6px -> 触发滑出",
      dock.reveal_hit(QPointF(avail.right() - 2, mid_y)))
check("副屏 纵向远处 -> 不触发",
      not dock.reveal_hit(QPointF(avail.right() - 2, avail.top() + 2)))

# ---- 屏幕名持久化 + 拔屏回主屏 ----
win._dock.home_pos = QPoint(2100, 300)
win._save_position()
check("保存了所在屏名字", win.cfg.get("screen") == proxy.name())
check("屏幕名是代理屏而非主屏",
      win.cfg.get("screen") != real_screen.name())

win._place_window()
check("拔屏后(名字找不到)回主屏右下",
      win.x() + win.width() <= real_screen.availableGeometry().right() + 1
      and win.y() + win.height() <= real_screen.availableGeometry().bottom() + 1)

# offscreen主屏名是空串,名字匹配循环用注入的假屏覆盖
from PySide6.QtGui import QGuiApplication


class _FakeScreen:
    def name(self):
        return "FAKE-PRIMARY"


_orig_screens = QGuiApplication.screens
QGuiApplication.screens = staticmethod(lambda: [_FakeScreen()])
check("按名字能找到匹配的屏", win._screen_by_name("FAKE-PRIMARY") is not None)
check("匹配到的是带该名字的屏", win._screen_by_name("FAKE-PRIMARY").name()
      == "FAKE-PRIMARY")
QGuiApplication.screens = _orig_screens
check("找不到的名字返回None(回主屏逻辑)", win._screen_by_name("NOPE") is None)

# ---- 在场检测跟随所在屏 ----
# (offscreen的winId不是真HWND,真机对齐已由presence_microtest覆盖;
#  这里验证API在回退路径下的健壮性:MonitorFromWindow(NULL)->主屏)
from core import presence as pres
check("presence显示器矩形回退可用", pres.monitor_rect_of(0) is not None)

# 恢复
win.screen = lambda: real_screen
dock.edge = None
dock.state = "free"
win._place_window()

print()
print("[multiscreen_microtest] %s"
      % ("ALL PASS" if not fails else f"{len(fails)} FAIL"))
sys.exit(0 if not fails else 1)
