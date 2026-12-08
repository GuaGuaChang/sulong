# -*- coding: utf-8 -*-
"""微测试2:用素龙同款窗口样式(TOOL+TOPMOST+NOACTIVATE)验证三信号"""
import ctypes
import io
import sys
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QWidget

from core import presence

app = QApplication(sys.argv)
w = QWidget()
w.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
w.setAttribute(Qt.WA_TranslucentBackground)
w.setAttribute(Qt.WA_ShowWithoutActivating)
w.show()
app.processEvents()
hwnd = int(w.winId())
GWL_EXSTYLE = -20
user32 = ctypes.windll.user32
style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | 0x08000000)  # NOACTIVATE
app.processEvents()

print("on_other_desktop:", presence.on_other_desktop(hwnd))
print("self_cloaked:", presence.self_cloaked(hwnd))
print("should_hide:", presence.should_hide(hwnd))
w.hide()
print("[microtest2] done")
