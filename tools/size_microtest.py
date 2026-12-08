# -*- coding: utf-8 -*-
"""微测试:P0-4 宠物尺寸调节(offscreen平台)
三档(75%/100%/125%)下:几何等比、窗口尺寸、锚点比例不变、
吸附目标贴合、peek条宽缩放、切换后精灵盒中心保持、投喂演出链路正常。
"""
import io
import os
import sys
import tempfile
import time
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QMimeData, QPoint, QPointF, QUrl, Qt
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import QApplication

from core.pet_window import (PET_BOX_W, PET_BOX_H, MARGIN_X,
                             MARGIN_BOTTOM, PetWindow, PHASE_HOVER, PHASE_NAP)

from core import sounds as _snd
_snd.set_backend(lambda p: None, lambda: None)   # 测试静音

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


avail = win._avail_geometry()
FAKE = {"pos": QPointF(-999, -999)}
dock.cursor_pos = lambda: QPointF(FAKE["pos"])


def step(seconds):
    t0 = time.time()
    while time.time() - t0 < seconds:
        app.processEvents()
        time.sleep(0.01)


SIZES = [("小75%", 142, 142 / 190), ("中100%", 190, 1.0), ("大125%", 238, 238 / 190)]

rel_ref = None
for label, h, k in SIZES:
    win.apply_size(h)
    app.processEvents()
    check(f"[{label}] scale系数", abs(win._scale - k) < 1e-6)
    check(f"[{label}] 精灵盒等比", abs(win.box_w - PET_BOX_W * k) < 0.51
          and abs(win.box_h - PET_BOX_H * k) < 0.51)
    check(f"[{label}] 窗口尺寸等比", abs(win.width() - (PET_BOX_W + 2 * MARGIN_X) * k) <= 2
          and abs(win.height() - (PET_BOX_H + 160) * k) <= 2)
    check(f"[{label}] pet_box已缩放", abs(win._pet_box().width() - win.box_w) < 0.51)

    # 右缘吸附贴合(shown)
    win.move(QPoint(300, 200))
    dock.edge = "right"
    dock.state = "shown"
    shown = dock.target_pos("shown")
    win.move(shown)
    box = dock.pet_box_screen()
    check(f"[{label}] shown右缘贴合", box.right() + 1 == avail.right() + 1)
    peek = dock.target_pos("peek")
    win.move(peek)
    box2 = dock.pet_box_screen()
    check(f"[{label}] peek条宽{dock.peek_px()}px",
          avail.right() + 1 - box2.left() == dock.peek_px()
          and dock.peek_px() == max(8, int(14 * k)))
    # 锚点比例不随尺寸变化(嘴部锚点相对精灵盒高度比例跨档一致)
    motion = {"name": "eat_full", "rot": 0.0, "sx": 1.0, "sy": 1.0, "y": 0.0}
    mouth = win._anchor_now("mouth", motion)
    rel = (mouth.y() - win._pet_box().bottom()) / win.box_h
    if rel_ref is None:
        rel_ref = rel
    check(f"[{label}] 嘴部锚点比例恒定", abs(rel - rel_ref) < 1e-6)

# 切换尺寸保持精灵盒中心(屏幕坐标;先清除上一段的停靠残留)
dock.edge = None
dock.state = "free"
win.apply_size(190)
win.move(QPoint(400, 200))
app.processEvents()
c0 = dock.pet_box_screen().center()
win.apply_size(238)
app.processEvents()
c1 = dock.pet_box_screen().center()
check("切档精灵盒中心保持", abs(c0.x() - c1.x()) <= 2 and abs(c0.y() - c1.y()) <= 2)
check("切档后hit缓存清空", len(win._hit_images) == 0)

# 大尺寸下完整投喂链路(dragEnter -> drop -> 演出 -> nap)
tmp = Path(tempfile.mkdtemp(prefix="sulong_size_"))
feed = tmp / "大只龙.txt"
feed.write_text("size test", encoding="utf-8")
md = QMimeData()
md.setUrls([QUrl.fromLocalFile(str(feed))])
enter_ev = QDragEnterEvent(QPointF(300, 100), Qt.DropAction.CopyAction, md,
                           Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
app.sendEvent(win, enter_ev)
check("[大125%] 拖入醒来", win.phase == PHASE_HOVER)
step(0.2)
drop_ev = QDropEvent(QPointF(300, 100), Qt.DropAction.CopyAction, md,
                     Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
app.sendEvent(win, drop_ev)
t0 = time.time()
while time.time() - t0 < 8.0 and win.phase != PHASE_NAP:
    app.processEvents()
    time.sleep(0.01)
check("[大125%] 演出完回趴窝", win.phase == PHASE_NAP)
check("[大125%] 文件进回收站", not feed.exists())
try:
    tmp.rmdir()
except OSError:
    pass

# 恢复默认档,持久化字段核对
win.apply_size(190)
check("config持久化pet_height", win.cfg["pet_height"] == 190)

if dock._anim is not None:
    dock.stop_animation()
del dock.cursor_pos

print()
print("[size_microtest] %s" % ("ALL PASS" if not fails else f"{len(fails)} FAIL"))
sys.exit(0 if not fails else 1)
