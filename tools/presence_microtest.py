# -*- coding: utf-8 -*-
"""微测试:core/presence.py 三信号(全屏/虚拟桌面/自身cloak)在真机上是否可用
预期:无全屏程序时应显示 fullscreen=None,不在其它桌面时 other_desktop 不为 True
"""
import sys
import io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent))

from PySide6.QtWidgets import QApplication, QWidget

from core import presence

app = QApplication(sys.argv)
w = QWidget()
w.resize(200, 150)
w.show()
app.processEvents()
hwnd = int(w.winId())

rect = presence.monitor_rect_of(hwnd)
print("显示器矩形:", rect)
print("全屏窗口 hwnd:", presence.fullscreen_hwnd(hwnd))
print("不在当前虚拟桌面:", presence.on_other_desktop(hwnd))
print("自身被cloak:", presence.self_cloaked(hwnd))
print("should_hide:", presence.should_hide(hwnd))
w.hide()
print("[microtest] done")
