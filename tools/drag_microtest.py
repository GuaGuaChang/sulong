# -*- coding: utf-8 -*-
"""微测:QDragEnterEvent/QDropEvent 构造 + 投递到真实pet窗口是否可行"""
import io
import sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", line_buffering=True)
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", line_buffering=True)
sys.path.insert(0, r"C:\Users\阿澈\.zcode\workspace\draft-25f984b6-ebdb-4048-8f02-c29fb55bfac8\sulong-munch")

from PySide6.QtCore import QMimeData, QPointF, QUrl, Qt, QTimer
from PySide6.QtGui import QDragEnterEvent, QDragLeaveEvent, QDropEvent
from PySide6.QtWidgets import QApplication

app = QApplication([])
from core.pet_window import PetWindow

win = PetWindow(enable_greetings=False)
win.show()

md = QMimeData()
md.setUrls([QUrl.fromLocalFile(r"C:\Windows\win.ini")])


def _md(urls):
    m = QMimeData()
    m.setUrls(urls)
    return m

print("1) QDragEnterEvent 构造...")
try:
    ev = QDragEnterEvent(QPointF(310, 230), Qt.DropAction.CopyAction, md,
                         Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    print("   OK ->", type(ev).__name__)
except Exception as e:
    print("   FAIL ->", repr(e))

print("2) QDropEvent 构造...")
try:
    dv = QDropEvent(QPointF(310, 230), Qt.DropAction.CopyAction, md,
                    Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    print("   OK ->", type(dv).__name__, "position()=", dv.position())
except Exception as e:
    print("   FAIL ->", repr(e))

print("3) QDragLeaveEvent 构造...")
try:
    lv = QDragLeaveEvent()
    print("   OK ->", type(lv).__name__)
except Exception as e:
    print("   FAIL ->", repr(e))

print("4) sendEvent 投递 dragEnter 到 pet...")
try:
    QApplication.sendEvent(win, ev)
    print("   OK, phase =", win.phase)
except Exception as e:
    print("   FAIL ->", repr(e))

print("5) sendEvent 投递 dragLeave ...")
try:
    QApplication.sendEvent(win, lv)
    print("   OK, phase =", win.phase)
except Exception as e:
    print("   FAIL ->", repr(e))

print("6) sendEvent 投递 drop ...")
try:
    QApplication.sendEvent(win, dv)
    print("   OK, phase =", win.phase)
except Exception as e:
    print("   FAIL ->", repr(e))

print("7) 完整链路:enter+drop 真实文件,观察演出与删除 ...")
import tempfile
from pathlib import Path
from core import sounds as _snd
_snd.set_backend(lambda p: None, lambda: None)   # 测试静音
tmp = Path(tempfile.mkdtemp(prefix="sulong_diag_"))
f2 = tmp / "微测饼干.txt"
f2.write_text("x", encoding="utf-8")
u2 = [QUrl.fromLocalFile(str(f2))]
md7 = _md(u2)
print("   7a mime ok")
ev7 = QDragEnterEvent(QPointF(310, 230), Qt.DropAction.CopyAction, md7,
                      Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
print("   7b enter事件构造ok")
QApplication.sendEvent(win, ev7)
print("   7c enter已投递, phase =", win.phase)
dv7 = QDropEvent(QPointF(310, 230), Qt.DropAction.CopyAction, md7,
                 Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
print("   7d drop事件构造ok")
QApplication.sendEvent(win, dv7)
print("   7e drop已投递, phase =", win.phase, " perf =", bool(win.perf))
if win.perf:
    print("   perf keys:", sorted(win.perf.keys()))
    print("   paths:", win.perf.get("paths"))

def later():
    print("   1.2s后 phase =", win.phase, " 文件还在? ", f2.exists())
    print("   perf result =", (win.perf or {}).get("result"))
    app.quit()

QTimer.singleShot(1200, later)
sys.exit(app.exec())
